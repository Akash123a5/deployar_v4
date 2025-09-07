from django.shortcuts import render,redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from .models import UserProfile, Referral, Withdrawal, EmailOTP
from billing.models import UserPlan, Plan, Transaction
from hosting.models import Project
from core.models import SiteSetting
import random
from datetime import timedelta
from decimal import Decimal
from django.utils import timezone
from django.contrib.auth import get_user_model
from .utils import send_otp_email
from django.http import JsonResponse
import requests # Import requests for reCAPTCHA verification
from django.views.decorators.http import require_POST # Import require_POST
User = get_user_model()

RECAPTCHA_VERIFY_URL = "https://www.google.com/recaptcha/api/siteverify"

def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    site_setting = SiteSetting.objects.first()
    context = {"site_setting": site_setting}
    if request.method == "POST":
        email = request.POST.get("email")
        password = request.POST.get("password")
        recaptcha_response = request.POST.get('g-recaptcha-response')

        if site_setting and site_setting.google_recaptcha_secret_key:
            data = {
                'secret': site_setting.google_recaptcha_secret_key,
                'response': recaptcha_response
            }
            r = requests.post(RECAPTCHA_VERIFY_URL, data=data)
            result = r.json()

            if not result.get('success'):
                messages.error(request, "reCAPTCHA verification failed. Please try again.")
                return render(request, "login.html", context)

        user = authenticate(request, email=email, password=password)
        if user:
            if not user.is_active:
                messages.error(request, "Your account is not verified. Please verify your email.")
                return redirect("login")
            login(request, user)
            return redirect("dashboard")
        else:
            messages.error(request, "Invalid email or password")
    return render(request, "login.html", context)


def get_balance(request):
    if request.user.is_authenticated:
        return JsonResponse({"balance": request.user.balance})
    else:
        # Return a default balance for unauthenticated users to allow modal to open for debugging
        return JsonResponse({"balance": 0.00})


def register(request):
    
    if request.user.is_authenticated:
        return redirect("dashboard")
    site_setting = SiteSetting.objects.first()
    ref_code_from_url = request.GET.get('ref') # Extract ref from URL
    context = {"site_setting": site_setting, "ref_code_from_url": ref_code_from_url}
    
    if request.method == "POST":
        email = request.POST.get("email")
        full_name = request.POST.get("full_name")
        password = request.POST.get("password")
        confirm_password = request.POST.get("confirm_password")
        ref_code = request.POST.get("ref_code")
        recaptcha_response = request.POST.get('g-recaptcha-response')

        # Get user's IP address
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip_address = x_forwarded_for.split(',')[0]
        else:
            ip_address = request.META.get('REMOTE_ADDR')

        # Validation
        if password != confirm_password:
            messages.error(request, "Passwords do not match")
            return render(request, "register.html", context)
        elif len(password) < 8:
            messages.error(request, "Password must be at least 8 characters long")
            return render(request, "register.html", context)
        elif len(email) > 30:
            messages.error(request, "Email must be at most 30 characters long")
            return render(request, "register.html", context)
        elif User.objects.filter(email=email).exists():
            messages.error(request, "Email already exists")
            return render(request, "register.html", context)
        elif User.objects.filter(ip_address=ip_address).exists():
            messages.error(request, "You already have an account. Please login. If you think this is a mistake, please contact support.")
            return render(request, "register.html", context)
        elif site_setting and site_setting.google_recaptcha_secret_key:
            data = {
                'secret': site_setting.google_recaptcha_secret_key,
                'response': recaptcha_response
            }
            r = requests.post(RECAPTCHA_VERIFY_URL, data=data)
            result = r.json()

            if not result.get('success'):
                messages.error(request, "reCAPTCHA verification failed. Please try again.")
                return render(request, "register.html", context)
        
        # If all validations pass, proceed with user creation
        user = User.objects.create_user(
            email=email,
            full_name=full_name,
            password=password,
            ip_address=ip_address,
            is_active=False  # অ্যাকাউন্ট ইনঅ্যাক্টিভ
        )

        # রেফারেল কোড প্রসেসিং (যদি থাকে)
        if ref_code:
            try:
                referrer_profile = UserProfile.objects.get(ref_code=ref_code)
                user.profile.referrer = referrer_profile.user
                user.profile.save()
                Referral.objects.create(referrer=referrer_profile.user, referred=user)
                messages.success(request, f"You were referred by {referrer_profile.user.username}")
            except UserProfile.DoesNotExist:
                messages.warning(request, "Referral code is invalid")

        # OTP পাঠাও (rate limit চেক)
        last_otp = EmailOTP.objects.filter(email=email, purpose="register").order_by('-created_at').first()
        if last_otp and (timezone.now() - last_otp.created_at).total_seconds() < 120:
            messages.warning(request, "You can request OTP again after 2 minutes.")
            return redirect("verify_otp_register")
        otp_code = f"{random.randint(100000, 999999)}"
        expires_at = timezone.now() + timedelta(minutes=5)
        EmailOTP.objects.create(
            user=user, email=email, otp_code=otp_code, purpose="register", expires_at=expires_at
        )
        send_otp_email(email, otp_code, purpose="register")
        request.session['register_email'] = email
        messages.success(request, "OTP sent to your email. Please verify to activate your account.")
        return redirect("verify_otp_register")
    
    return render(request, "register.html", context)


def verify_otp_register(request):
    email = request.session.get('register_email')
    if not email:
        return redirect("register")
    if request.method == "POST":
        otp = request.POST.get("otp")
        try:
            otp_obj = EmailOTP.objects.filter(
                email=email, otp_code=otp, purpose="register", is_used=False, expires_at__gte=timezone.now()
            ).latest('created_at')
        except EmailOTP.DoesNotExist:
            messages.error(request, "Invalid or expired OTP.")
            return render(request, "verify_otp_register.html", {"email": email})
        otp_obj.is_used = True
        otp_obj.save()
        user = User.objects.get(email=email)
        user.is_active = True
        user.save()
        # Clear session
        request.session.pop('register_email', None)
        login(request, user)
        messages.success(request, "Account verified successfully!")
        return redirect("dashboard")
    return render(request, "verify_otp_register.html", {"email": email})


def resend_otp_register(request):
    email = request.session.get('register_email')
    if not email:
        return redirect("register")
    user = User.objects.filter(email=email).first()
    if not user:
        messages.error(request, "User not found.")
        return redirect("register")
    # Rate limit: 2 মিনিটে একবার
    last_otp = EmailOTP.objects.filter(email=email, purpose="register").order_by('-created_at').first()
    if last_otp and (timezone.now() - last_otp.created_at).total_seconds() < 120:
        messages.warning(request, "You can request OTP again after 2 minutes.")
        return redirect("verify_otp_register")
    otp_code = f"{random.randint(100000, 999999)}"
    expires_at = timezone.now() + timedelta(minutes=5)
    EmailOTP.objects.create(
        user=user, email=email, otp_code=otp_code, purpose="register", expires_at=expires_at
    )
    send_otp_email(email, otp_code, purpose="register")
    messages.success(request, "OTP sent to your email. Please check your inbox.")
    return redirect("verify_otp_register")

def forgot_password(request):
    if request.method == "POST":
        email = request.POST.get("email")
        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            messages.error(request, "No user found with this email.")
            return render(request, "forgot_password.html")
        otp_code = f"{random.randint(100000, 999999)}"
        expires_at = timezone.now() + timedelta(minutes=10)
        EmailOTP.objects.create(
            user=user, email=email, otp_code=otp_code, purpose="reset", expires_at=expires_at
        )
        send_otp_email(email, otp_code, purpose="reset")
        request.session['reset_email'] = email
        messages.success(request, "OTP sent to your email.")
        return redirect("verify_otp")
    return render(request, "forgot_password.html")

def verify_otp(request):
    email = request.session.get('reset_email')
    if not email:
        return redirect("forgot_password")
    if request.method == "POST":
        otp = request.POST.get("otp")
        try:
            otp_obj = EmailOTP.objects.filter(
                email=email, otp_code=otp, purpose="reset", is_used=False, expires_at__gte=timezone.now()
            ).latest('created_at')
        except EmailOTP.DoesNotExist:
            messages.error(request, "Invalid or expired OTP.")
            return render(request, "verify_otp.html", {"email": email})
        otp_obj.is_used = True
        otp_obj.save()
        request.session['otp_verified'] = True
        messages.success(request, "OTP verified. Please set your new password.")
        return redirect("reset_password")
    return render(request, "verify_otp.html", {"email": email})

def reset_password(request):
    email = request.session.get('reset_email')
    otp_verified = request.session.get('otp_verified')
    if not (email and otp_verified):
        return redirect("forgot_password")
    if request.method == "POST":
        password1 = request.POST.get("password1")
        password2 = request.POST.get("password2")
        if password1 != password2:
            messages.error(request, "Passwords do not match.")
            return render(request, "reset_password.html")
        try:
            user = User.objects.get(email=email)
            user.set_password(password1)
            user.save()
            # Clear session
            request.session.pop('reset_email', None)
            request.session.pop('otp_verified', None)
            messages.success(request, "Password reset successful. Please login.")
            return redirect("login")
        except User.DoesNotExist:
            messages.error(request, "User not found.")
    return render(request, "reset_password.html")


@login_required
def dashboard(request):
    user = request.user
    projects = Project.objects.filter(user=user)
    total_projects = projects.count()
    latest_projects = projects.order_by('-created_at')[:5]
    
    # Get active plan for the user
    user_plan = UserPlan.get_active_plans(user).first() # Use get_active_plans and get the first one
    main_user_plan = user_plan
    
    # Get recent transactions
    recent_transactions = Transaction.objects.filter(user=user).order_by('-created_at')[:5]

    context = {
        "user": user,
        "latest_projects": latest_projects,
        "total_balance": user.balance,
        "referral_balance": user.referral_balance,
        "active_core": main_user_plan.plan.cpu_limit if main_user_plan else 0,
        "active_plan": main_user_plan.plan.name if main_user_plan else "Free",
        "recent_transactions": recent_transactions,
    }
    return render(request, "dashboard.html", context)

def user_profile(request):
    if not request.user.is_authenticated:
        return redirect("login")
    
    user = request.user
    profile = user.profile

    context = {
        'user': user,
        'profile': profile,
    }
    
    return render(request, "profile.html", context)


def edit_profile(request):
    if not request.user.is_authenticated:
        return redirect("login")
    
    user = request.user
    profile = user.profile

    if request.method == "POST":
        full_name = request.POST.get("full_name")
        email = request.POST.get("email")

        # Validation
        if len(email) > 30:
            messages.error(request, "Email must be at most 30 characters long")
        else:
            user.full_name = full_name
            user.email = email
            user.save()
            messages.success(request, "Profile updated successfully!")
            return redirect("user_profile")
    
    context = {
        'user': user,
        'profile': profile,
    }
    
    return render(request, "profile.html", context)


def change_password(request):
    if not request.user.is_authenticated:
        return redirect("login")
    
    user = request.user

    if request.method == "POST":
        old_password = request.POST.get("old_password")
        new_password = request.POST.get("new_password")
        confirm_password = request.POST.get("confirm_password")

        # Validation
        if not user.check_password(old_password):
            messages.error(request, "Old password is incorrect")
        elif new_password != confirm_password:
            messages.error(request, "New passwords do not match")
        elif len(new_password) < 8:
            messages.error(request, "Password must be at least 8 characters long")
        else:
            user.set_password(new_password)
            user.save()
            messages.success(request, "Password changed successfully!")
            return redirect("login")
    
    return render(request, "profile.html", {'user': user})



@login_required
def refer(request):
    user = request.user
    profile, created = UserProfile.objects.get_or_create(user=user)
    ref_code = profile.ref_code
    referred_count = Referral.objects.filter(referrer=user).count()
    referred_users = Referral.objects.filter(referrer=user).select_related('referred')
    referral_balance = user.referral_balance
    site_setting = SiteSetting.objects.first()
    commission_percent = site_setting.referral_commission_percent if site_setting else 10
    # Calculate total earnings from all referred users' actual paid plan price
    total_earnings = Decimal('0.00')
    for referral in referred_users:
        # Find the referred user's latest paid plan
        user_plan = UserPlan.objects.filter(user=referral.referred).order_by('-start_date').first()
        if user_plan and user_plan.plan_price:
            paid_amount = user_plan.plan_price.price
            earning = (Decimal(commission_percent) / Decimal('100')) * paid_amount
            total_earnings += earning
            # Attach earning to referral for template
            referral.earning = earning
        else:
            referral.earning = Decimal('0.00')
    return render(request, "refer.html", {
        "ref_code": ref_code,
        "referred_count": referred_count,
        "referred_users": referred_users,
        "referral_balance": referral_balance,
        "total_earnings": total_earnings,
    })


@login_required
def account_settings(request):
    if request.method == "POST":
        username = request.POST.get("username")
        email = request.POST.get("email")
        phone = request.POST.get("phone")
        first_name = request.POST.get("first_name")
        last_name = request.POST.get("last_name")

        # Phone unique check
        if User.objects.filter(phone=phone).exclude(id=request.user.id).exists():
            messages.error(request, "This phone number is already used by another account.")
            return redirect('account_settings')

        # Update user profile
        user = request.user
        user.username = username
        user.email = email
        user.phone = phone
        user.first_name = first_name
        user.last_name = last_name
        user.save()

        messages.success(request, "Account settings updated successfully!")
        return redirect('account_settings')

    return render(request, "profile.html", {
        "user": request.user,
    })


@login_required
def withdraw_referral_balance(request):
    user = request.user
    profile, created = UserProfile.objects.get_or_create(user=user)
    ref_code = profile.ref_code

    site_setting = SiteSetting.objects.first()
    min_limit = site_setting.min_withdrawal_amount if site_setting else Decimal('100')
    if request.method == "POST":
        amount = request.POST.get("amount")
        method = request.POST.get("method")
        account_number = request.POST.get("account_number")
        try:
            amount = Decimal(amount)
        except:
            messages.error(request, "Invalid amount.")
            return redirect('withdraw_referral_balance')
        if amount < min_limit:
            messages.error(request, f"Minimum withdrawal amount is {min_limit}.")
            return redirect('withdraw_referral_balance')
        if amount > user.referral_balance:
            messages.error(request, "Insufficient referral balance.")
            return redirect('withdraw_referral_balance')
        if not method or not account_number:
            messages.error(request, "Please provide all withdrawal details.")
            return redirect('withdraw_referral_balance')
        user.referral_balance -= amount
        user.save()
        Withdrawal.objects.create(
            user=user,
            amount=amount,
            method=method,
            account_number=account_number,
            status='pending'
        )
        messages.success(request, f"Withdrawal request for {amount} submitted and pending approval!")
        return redirect('user_referrals')
    withdrawals = Withdrawal.objects.filter(user=user).order_by('-requested_at')
    return render(request, "refer.html", {
        "referral_balance": user.referral_balance,
        "withdrawals": withdrawals,
        "min_limit": min_limit,
        "ref_code": ref_code,
    })

@login_required
@require_POST
def transfer_referral_balance(request):
    user = request.user
    if request.method == "POST":
        amount = request.POST.get("amount")
        try:
            amount = Decimal(amount)
        except:
            messages.error(request, "Invalid amount.")
            return redirect('user_referrals')
        
        if amount <= 0:
            messages.error(request, "Amount must be greater than zero.")
            return redirect('user_referrals')

        if amount > user.referral_balance:
            messages.error(request, "Insufficient referral balance.")
            return redirect('user_referrals')
        
        user.referral_balance -= amount
        user.balance += amount
        user.save()
        messages.success(request, f"${amount} transferred from referral balance to main balance successfully!")
        return redirect('user_referrals')
    return redirect('user_referrals')


@login_required
@require_POST
def transfer_balance(request):
    sender = request.user
    recipient_email = request.POST.get("recipient_email")
    amount_str = request.POST.get("amount")

    try:
        amount = Decimal(amount_str)
    except:
        messages.error(request, "Invalid amount.")
        return redirect('my_wallet') # Assuming 'my_wallet' is the page where transfer is initiated

    if amount <= 0:
        messages.error(request, "Transfer amount must be greater than zero.")
        return redirect('my_wallet')

    if sender.balance < amount:
        messages.error(request, "Insufficient balance for transfer.")
        return redirect('my_wallet')

    if not recipient_email:
        messages.error(request, "Recipient email is required.")
        return redirect('my_wallet')
    
    if recipient_email == sender.email:
        messages.error(request, "Cannot transfer balance to yourself.")
        return redirect('my_wallet')

    try:
        recipient = User.objects.get(email=recipient_email)
    except User.DoesNotExist:
        messages.error(request, "Recipient user not found.")
        return redirect('my_wallet')

    # Perform the transfer
    sender.balance -= amount
    recipient.balance += amount
    sender.save()
    recipient.save()

    # Create transaction records
    Transaction.objects.create(
        user=sender,
        amount=amount,
        transaction_type='transfer_sent',
        description=f"Transferred ${amount} to {recipient.email}",
        is_successful=True
    )
    Transaction.objects.create(
        user=recipient,
        amount=amount,
        transaction_type='transfer_received',
        description=f"Received ${amount} from {sender.email}",
        is_successful=True
    )

    messages.success(request, f"Successfully transferred ${amount} to {recipient.email}!")
    return redirect('my_wallet')


def logout_view(request):
    if request.user.is_authenticated:
        logout(request)
        messages.success(request, "Logged out successfully!")
    return redirect("login")
