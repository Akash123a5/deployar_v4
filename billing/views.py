import secrets
import uuid # Added for generating unique track_ids
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, render,redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from decimal import Decimal
from .models import Plan, UserPlan, PaymentGateway, PlanPrice,Transaction
from core.models import SiteSetting
from accounts.models import UserProfile, Referral
import requests
import re
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from django.urls import reverse
from datetime import timedelta
from django.views.decorators.http import require_POST

from billing.utils import send_plan_buy_email, send_funds_added_email
from django.contrib.auth import get_user_model
User = get_user_model()


# Create your views here.


import json
@login_required
def plan_page_view(request):
    all_plans_queryset = Plan.objects.filter(is_active=True).prefetch_related('prices').order_by('id')
    active_user_plans = UserPlan.get_active_plans(request.user) # Get all active plans
    
    all_plans_data = []
    for plan in all_plans_queryset:
        initial_price_obj = plan.get_price_for_duration(1) # Default to 1 month for initial display

        is_active_for_user = False
        days_left = 0
        # Check if this specific plan is among the user's active plans
        current_user_plan = active_user_plans.filter(plan=plan).first()
        if current_user_plan:
            is_active_for_user = True
            days_left = current_user_plan.days_left

        all_plans_data.append({
            'id': plan.id,
            'name': plan.name,
            'description': plan.description,
            'features_list': plan.features_list,
            'features_json': plan.features_json, # Use the new property
            'price': initial_price_obj.price, # Base price for JS calculations
            'price_per_month': initial_price_obj.final_price, # Price after discount for 1 month
            'total_price': initial_price_obj.final_price, # Total price for 1 month
            'duration': initial_price_obj.duration_months,
            'popular': plan.is_popular,
            'is_active_for_user': is_active_for_user,
            'days_left': days_left,
        })

    user_plans_data = []
    for user_plan in active_user_plans.select_related('plan', 'plan_price'): # Iterate over all active plans
        user_plans_data.append({
            'plan': user_plan.plan,
            'start_date': user_plan.start_date,
            'expiry_date': user_plan.end_date,
            'days_left': user_plan.days_left,
            'total_days': user_plan.total_days,
            'progress_percent': user_plan.progress_percent,
        })

    context = {
        'all_plans': all_plans_data,
        'user_plans': user_plans_data,
    }
    return render(request, 'plans.html', context)

# Remove plans_api as its functionality is now integrated into plan_page_view
# def plans_api(request):
#     ...
#     return JsonResponse({
#         'plans': plans_data,
#         'userPlans': user_plans_data,
#     })

@login_required
@require_POST
def buy_plan(request):
    plan_id = request.POST.get("plan_id")
    duration = request.POST.get("duration")

    plan = get_object_or_404(Plan, id=plan_id)
    plan_price = get_object_or_404(PlanPrice, plan=plan, duration_months=duration)
    
    # Check for "Free" plan restriction
    if plan.name == 'Free':
        if UserPlan.has_purchased_free_plan(request.user):
            messages.error(request, "You can only purchase the Free plan once.")
            return redirect('plans')

    if request.user.balance < plan_price.final_price:
        messages.error(request, "Your balance is too low. Please add funds first.")
        return redirect('my_wallet')

    # Deduct balance
    request.user.balance -= plan_price.final_price
    request.user.save()
    
    start_date = timezone.now()
    end_date = start_date + timezone.timedelta(days=plan_price.duration_months * 30) # Assuming 30 days per month
    UserPlan.objects.create(user=request.user, plan=plan, plan_price=plan_price, start_date=start_date, end_date=end_date)

    # Referral commission logic (only on new purchase, not upgrade)
    # For simplicity, commission is given on any new purchase.
    profile = request.user.profile
    if profile.referrer:
        site_setting = SiteSetting.objects.first()
        commission_percent = site_setting.referral_commission_percent if site_setting else 10
        commission = plan_price.final_price * (Decimal(commission_percent) / Decimal('100'))
        referrer = profile.referrer
        referrer.referral_balance += commission
        referrer.save()
        messages.success(request, f"Your referrer {referrer.username} has received a commission of {commission}!")
    
    # Send email
    send_plan_buy_email(
        user=request.user,
        plan_name=f"{plan.name} ({plan_price.get_duration_months_display()})",
        billing_cycle=plan_price.get_duration_months_display(),
        renewal_date=end_date.strftime("%B %d, %Y"),
        manage_url=request.build_absolute_uri(reverse('plans'))
    )
    messages.success(request, f"Successfully purchased {plan.name} plan for {plan_price.get_duration_months_display()}!")
    return redirect('plans')


# ----------------- Fund  -----------------

import hashlib # Added for HMAC validation
import hmac # Added for HMAC validation

# ----------------- Fund  -----------------

def create_oxapay_payment_link(amount, user, internal_track_id, success_url, cancel_url, callback_url):
    site_setting = SiteSetting.objects.first()
    api_key = site_setting.oxapay_api_key if site_setting else None
    sandbox_mode = site_setting.oxapay_sandbox_mode if site_setting else True # Default to True for safety

    if not api_key:
        print("OxaPay API Key is not configured in Site Settings.")
        return None, None

    url = "https://api.oxapay.com/v1/payment/invoice"
    payload = {
        "amount": str(amount),
        "currency": "USD",
        "lifetime": 60,
        "fee_paid_by_payer": 1,
        "to_currency": "USDT",
        "callback_url": callback_url,
        "return_url": success_url,
        "cancel_url": cancel_url,
        "order_id": internal_track_id, # Our internal track_id is OxaPay's order_id
        "description": f"Add Funds for {user.username} (Track ID: {internal_track_id})",
        "sandbox": sandbox_mode
    }
    headers = {
        "merchant_api_key": api_key,
        "Content-Type": "application/json"
    }

    response = requests.post(url, json=payload, headers=headers)
    print("OxaPay Create Payment Link Response:", response.status_code, response.text) # For debugging
    try:
        result = response.json()
    except Exception as e:
        print(f"Oxapay JSON decode error: {e}, Response content: {response.text}")
        return None, None

    if result.get("data") and result["data"].get("payment_url"):
        oxapay_track_id = result["data"].get("track_id") # OxaPay's internal track_id
        return result["data"]["payment_url"], oxapay_track_id
    else:
        print(f"OxaPay error: {result.get('message', 'Unknown error')}, Details: {result.get('error', {})}")
        return None, None


@login_required
def add_fund(request):
    user = request.user
    if request.method == "POST":
        amount_usd = request.POST.get("amount")

        try:
            amount_usd = Decimal(amount_usd)
        except:
            amount_usd = Decimal("0")

        if not amount_usd or amount_usd <= 0:
            messages.error(request, "Please enter a valid dollar amount.")
            return redirect('my_wallet') # Redirect to wallet page

        # Generate a unique internal track_id for this transaction
        internal_track_id = uuid.uuid4().hex

        # Define callback and return URLs
        callback_url = request.build_absolute_uri(reverse('oxapay_webhook'))
        success_url = request.build_absolute_uri(reverse('oxapay_payment_return', args=['success', internal_track_id]))
        cancel_url = request.build_absolute_uri(reverse('oxapay_payment_return', args=['cancel', internal_track_id]))

        # Create Oxapay payment link
        oxapay_url, oxapay_track_id = create_oxapay_payment_link(amount_usd, user, internal_track_id, success_url, cancel_url, callback_url)

        if oxapay_url:
            # Create a pending transaction record after successful payment link generation
            transaction = Transaction.objects.create(
                user=user,
                amount=amount_usd,
                transaction_type='deposit',
                description=f"Pending OxaPay deposit for ${amount_usd}",
                track_id=internal_track_id, # Our internal track_id
                transaction_id=oxapay_track_id, # OxaPay's track_id
                is_successful=False
            )
            return JsonResponse({'success': True, 'redirect_url': oxapay_url})
        else:
            # If payment link creation fails, we don't create a transaction record
            return JsonResponse({'success': False, 'error': 'Could not create OxaPay payment link.'})

    return JsonResponse({'success': False, 'error': 'Invalid request method.'})


@csrf_exempt
@require_POST
def oxapay_webhook(request):
    # HMAC Signature Validation
    hmac_header = request.headers.get('HMAC')
    raw_post_data = request.body # Get raw POST data

    site_setting = SiteSetting.objects.first()
    api_secret_key = site_setting.oxapay_api_key if site_setting else None
    
    if not api_secret_key:
        print("OxaPay Webhook Error: API Key not configured in Site Settings.")
        return JsonResponse({'status': 'error', 'message': 'API Key not configured'}, status=500)

    calculated_hmac = hmac.new(api_secret_key.encode('utf-8'), raw_post_data, hashlib.sha512).hexdigest()

    if not hmac_header or calculated_hmac != hmac_header:
        print(f"OxaPay Webhook Error: Invalid HMAC signature. Received: {hmac_header}, Calculated: {calculated_hmac}")
        return JsonResponse({'status': 'error', 'message': 'Invalid HMAC signature'}, status=403)

    try:
        payload = json.loads(raw_post_data)
        print("OxaPay Webhook Received (Validated):", payload) # For debugging
    except json.JSONDecodeError:
        print("OxaPay Webhook Error: Invalid JSON payload.")
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON'}, status=400)

    internal_track_id = payload.get('order_id') # This is our internal track_id
    oxapay_track_id = payload.get('track_id') # This is OxaPay's internal track_id
    status = payload.get('status') # 'Paying', 'Paid', 'Failed', 'Expired'
    amount_paid = Decimal(str(payload.get('amount', '0'))) # Use 'amount' from webhook for consistency
    currency_paid = payload.get('currency')
    
    if not internal_track_id:
        print("OxaPay Webhook Error: Missing order_id in payload.")
        return JsonResponse({'status': 'error', 'message': 'Missing order_id'}, status=400)

    try:
        transaction = Transaction.objects.get(track_id=internal_track_id)
    except Transaction.DoesNotExist:
        print(f"OxaPay Webhook Error: Transaction not found for internal_track_id: {internal_track_id}")
        return JsonResponse({'status': 'error', 'message': 'Transaction not found'}, status=404)

    # Update OxaPay's track_id if it's not already set or different
    if not transaction.transaction_id and oxapay_track_id:
        transaction.transaction_id = oxapay_track_id
        transaction.save()

    if status == 'Paid' and not transaction.is_successful:
        # Verify amount if necessary (OxaPay should handle this, but good for double-check)
        if amount_paid >= transaction.amount: # Ensure paid amount is at least the requested amount
            user = transaction.user
            user.balance += transaction.amount # Add the original requested amount
            user.save()

            transaction.is_successful = True
            transaction.description = f"OxaPay deposit successful. Amount: ${transaction.amount}."
            transaction.save()

            send_funds_added_email(
                user=user,
                amount=f"${transaction.amount}",
                txn_id=transaction.transaction_id,
                payment_method="OxaPay",
                date=timezone.now().strftime("%B %d, %Y, %I:%M %p"),
                updated_balance=f"${user.balance}"
            )
            # messages.success(user, f"${transaction.amount} successfully added to your balance!") # Webhook doesn't show messages to user
            return JsonResponse({'status': 'ok', 'message': 'Payment processed successfully'})
        else:
            transaction.description = f"OxaPay deposit underpaid. Expected: ${transaction.amount}, Paid: ${amount_paid}."
            transaction.save()
            print(f"OxaPay Webhook Warning: Payment underpaid for track_id {internal_track_id}. Expected: {transaction.amount}, Paid: {amount_paid}.")
            return JsonResponse({'status': 'error', 'message': 'Payment underpaid'}, status=400)
    elif status == 'Failed' or status == 'Expired':
        if not transaction.is_successful: # Only update if not already successful
            transaction.description = f"OxaPay deposit {status}."
            transaction.save()
        print(f"OxaPay Webhook Info: Payment {status} for track_id {internal_track_id}.")
        return JsonResponse({'status': 'ok', 'message': f'Payment {status}'}) # Acknowledge to OxaPay
    elif status == 'Paying':
        # Payment is in progress, awaiting confirmation. No action needed for balance.
        print(f"OxaPay Webhook Info: Payment 'Paying' status for track_id {internal_track_id}.")
        return JsonResponse({'status': 'ok', 'message': 'Payment paying status received'})
    
    print(f"OxaPay Webhook Info: No action needed for status '{status}' or already processed for track_id {internal_track_id}.")
    return JsonResponse({'status': 'ok', 'message': 'No action needed or already processed'}) # For other statuses or already successful


@login_required
def oxapay_payment_return(request, status, track_id):
    # This view is for user redirection after payment attempt
    # The actual balance update is handled by the webhook
    try:
        transaction = Transaction.objects.get(track_id=track_id)
    except Transaction.DoesNotExist:
        messages.error(request, "Invalid payment reference.")
        return redirect('my_wallet')

    if status == 'success':
        # Check if the webhook has already marked it successful
        if transaction.is_successful:
            messages.success(request, f"${transaction.amount} successfully added to your balance!")
        else:
            # Payment might still be pending webhook processing
            messages.info(request, "Your payment is being processed. Please check your wallet shortly.")
    elif status == 'cancel':
        messages.warning(request, "Payment cancelled.")
    else:
        messages.error(request, "An unexpected payment status occurred.")
    
    return redirect('my_wallet')
    
    
@require_POST
@login_required
def renew_plan(request):
    plan_id = request.POST.get("plan_id")
    # For renewal, we assume the user wants to renew their *current* plan with its *current* duration.
    # The frontend should provide the duration they want to renew for, typically the same as their current plan.
    # Or, if they click "Renew Now" on an expired plan, it should renew for a default duration (e.g., 1 month)
    # For simplicity, let's assume the frontend sends the duration they want to renew for.
    duration = request.POST.get("duration") # This duration is for the renewal period

    plan = get_object_or_404(Plan, id=plan_id)
    plan_price = get_object_or_404(PlanPrice, plan=plan, duration_months=duration)
    
    user_plan = UserPlan.objects.filter(user=request.user, plan=plan).order_by('-end_date').first()

    if not user_plan:
        messages.error(request, "You do not have an active or expired plan to renew.")
        return redirect('plans')
    
    if request.user.balance < plan_price.final_price:
        messages.error(request, "Your balance is too low. Please add funds first.")
        return redirect('my_wallet')
    
    # Deduct balance
    request.user.balance -= plan_price.final_price
    request.user.save()
    
    # Extend the end_date. If the plan is already expired, it will extend from now.
    # If it's active, it extends from the current end_date.
    if user_plan.end_date < timezone.now():
        user_plan.start_date = timezone.now()
        user_plan.end_date = timezone.now() + timezone.timedelta(days=plan_price.duration_months * 30)
    else:
        user_plan.end_date += timezone.timedelta(days=plan_price.duration_months * 30)
    
    user_plan.plan_price = plan_price # Update plan_price if they chose a different duration for renewal
    user_plan.save()
    
    # Send email
    send_plan_buy_email(
        user=request.user,
        plan_name=f"{plan.name} ({plan_price.get_duration_months_display()})",
        billing_cycle=plan_price.get_duration_months_display(),
        renewal_date=user_plan.end_date.strftime("%B %d, %Y"),
        manage_url=request.build_absolute_uri(reverse('plans'))
    )
    
    messages.success(request, f"Successfully renewed {plan.name} plan for {plan_price.get_duration_months_display()}!")
    return redirect('plans')

@require_POST
@login_required
def upgrade_plan(request):
    plan_id = request.POST.get("plan_id")
    new_duration = request.POST.get("new_duration") # This is the new duration for the *same* plan

    plan = get_object_or_404(Plan, id=plan_id)
    plan_price = get_object_or_404(PlanPrice, plan=plan, duration_months=new_duration)
    
    user_active_plan = UserPlan.objects.filter(user=request.user, plan=plan, end_date__gte=timezone.now()).first()

    if not user_active_plan:
        messages.error(request, "You do not have an active plan to upgrade.")
        return redirect('plans')
    
    if request.user.balance < plan_price.final_price:
        messages.error(request, "Your balance is too low. Please add funds first.")
        return redirect('my_wallet')
    
    # Deduct balance
    request.user.balance -= plan_price.final_price
    request.user.save()
    
    # Update existing plan
    user_active_plan.plan_price = plan_price
    user_active_plan.end_date = user_active_plan.end_date + timezone.timedelta(days=plan_price.duration_months * 30)
    user_active_plan.save()
    
    # Send email
    send_plan_buy_email(
        user=request.user,
        plan_name=f"{plan.name} ({plan_price.get_duration_months_display()})",
        billing_cycle=plan_price.get_duration_months_display(),
        renewal_date=user_active_plan.end_date.strftime("%B %d, %Y"),
        manage_url=request.build_absolute_uri(reverse('plans'))
    )
    
    messages.success(request, f"Successfully upgraded {plan.name} plan to {plan_price.get_duration_months_display()}!")
    return redirect('plans')

@login_required
def get_upgrade_options(request):
    plan_id = request.GET.get('plan_id')
    if not plan_id:
        return JsonResponse({'success': False, 'error': 'Plan ID is required.'})

    plan = get_object_or_404(Plan, id=plan_id)
    user_plan = UserPlan.objects.filter(user=request.user, plan=plan, end_date__gte=timezone.now()).first()

    if not user_plan:
        return JsonResponse({'success': False, 'error': 'You do not have an active plan for this type.'})

    current_duration = user_plan.plan_price.duration_months if user_plan.plan_price else 0
    
    # Prepare all price options for the plan
    all_price_options = []
    for price_option in plan.prices.all():
        all_price_options.append({
            'duration': price_option.duration_months,
            'discount': float(price_option.discount_percentage / 100),
            'price': float(price_option.final_price),
        })

    # Filter upgrade options (longer durations)
    upgrade_options = [
        option for option in all_price_options 
        if option['duration'] > current_duration
    ]
    
    return JsonResponse({
        'success': True,
        'user_plan': {
            'plan_id': user_plan.plan.id,
            'plan_name': user_plan.plan.name,
            'current_duration': current_duration,
            'days_left': user_plan.days_left,
        },
        'plan_details': {
            'id': plan.id,
            'name': plan.name,
            'base_price': float(plan.base_price), # Base price for calculations
            'prices': all_price_options, # Include all price options for frontend logic
        },
        'upgrade_options': upgrade_options,
    })


def payment_success(request, token):
    messages.success(request, "Funds successfully added to your balance!")
    return redirect('dashboard')

@login_required
def add_funds_cancel(request):
    # Cancel করলে ড্যাশবোর্ডে warning message দেখাবে
    messages.warning(request, "Fund adding cancelled.")
    return redirect('dashboard')

def payment_cancel(request, token):
    # শুধু ড্যাশবোর্ডে পাঠাও, কিছু আপডেট করো না
    messages.warning(request, "Fund adding cancelled.")
    return redirect('dashboard')




@login_required
def my_wallet(request):
    user = request.user
    transactions = Transaction.objects.filter(user=user).order_by('-created_at')
    transactions_list = list(transactions.values('created_at', 'description', 'amount', 'transaction_type', 'is_successful'))
    
    # Convert datetime and Decimal objects to string for JSON serialization
    for tx in transactions_list:
        tx['created_at'] = tx['created_at'].isoformat()
        tx['amount'] = str(tx['amount']) # Convert Decimal to string

    context = {
        'user': user,
        'transactions': transactions, # Keep for Django template rendering if needed
        'transactions_json': json.dumps(transactions_list), # For JavaScript
    }
    return render(request, 'my_wallet.html', context)
