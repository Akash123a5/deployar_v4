from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
import whois
from accounts.models import UserProfile
from .models import DomainPrice, UserDomain, DomainOrder, DNSRecord
import json
import random
import string
from django.contrib import messages

# Add DNS record via AJAX
@login_required
@require_POST
def add_dns_record(request, order_id):
    order = get_object_or_404(DomainOrder, id=order_id, user=request.user)
    name = request.POST.get("name", "")
    type_ = request.POST.get("type", "")
    value = request.POST.get("value", "")
    ttl = request.POST.get("ttl", 3600)
    priority = request.POST.get("priority", "")
    comment = request.POST.get("comment", "")
    priority = int(priority) if priority else None
    if name and type_ and value:
        DNSRecord.objects.create(
            order=order,
            name=name,
            type=type_,
            value=value,
            ttl=ttl,
            priority=priority,
            comment=comment
        )
        return JsonResponse({"success": True, "message": "DNS record added successfully."})
    else:
        return JsonResponse({"success": False, "error": "Please fill all required fields."})

def is_domain_available(domain):
    try:
        w = whois.whois(domain)
        # যদি w.domain_name ফাঁকা বা None হয়, তাহলে ডোমেইন ফ্রি
        if not w.domain_name:
            return True
        return False
    except Exception:
        # whois error মানে ডোমেইন ফ্রি (অনেক সময় exception দেয়)
        return True

def domain_management(request): # Temporarily removed @login_required for debugging
    domain_prices = DomainPrice.objects.all()
    my_domains = []
    if request.user.is_authenticated:
        my_domains = DomainOrder.objects.filter(user=request.user).order_by('-created_at')
    context = {
        "domain_prices": domain_prices,
        "my_domains": my_domains,
    }
    return render(request, 'domains.html', context)

@login_required
def my_domains(request):
    my_domains = UserDomain.objects.filter(user=request.user)
    return render(request, 'my_domains.html', {"my_domains": my_domains})

@csrf_exempt
def check_domain(request):
    import json
    if request.method == "POST":
        data = json.loads(request.body)
        domain = data.get("domain", "").strip().lower()
        # Extension বের করো (যেমন .com)
        ext = '.' + domain.split('.')[-1] if '.' in domain else ''
        # Extension ডাটাবেজে আছে কিনা চেক করো
        if not DomainPrice.objects.filter(extension=ext).exists():
            return JsonResponse({"available": False, "error": f"This extension ({ext}) is not available for registration."})
        # গ্লোবাল চেক
        available = is_domain_available(domain)
        return JsonResponse({"available": available})
    return JsonResponse({"available": False})

@csrf_exempt
def get_domain_price(request):
    if request.method == "POST":
        data = json.loads(request.body)
        extension = data.get("extension", "").strip().lower()
        try:
            domain_price = DomainPrice.objects.get(extension=extension)
            return JsonResponse({"success": True, "price": domain_price.price})
        except DomainPrice.DoesNotExist:
            return JsonResponse({"success": False, "error": "Price not found for this extension."})
    return JsonResponse({"success": False, "error": "Invalid request."})


def generate_order_id():
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=10))

@login_required
@csrf_exempt
def buy_domain(request):
    if request.method == "POST":
        data = json.loads(request.body)
        domain = data.get("domain")
        organization = data.get("organization")
        address = data.get("address")
        city = data.get("city")
        state = data.get("state")
        postal_code = data.get("postal_code")
        country = data.get("country")
        phone = data.get("phone")
        user = request.user

        ext = '.' + domain.split('.')[-1] if '.' in domain else ''
        try:
            price = DomainPrice.objects.get(extension=ext).price
        except DomainPrice.DoesNotExist:
            return JsonResponse({"success": False, "error": "Extension not allowed."})

        if user.balance < price:
            return JsonResponse({"success": False, "error": "Insufficient balance. Please add fund."})

        if UserDomain.objects.filter(domain=domain).exists():
            return JsonResponse({"success": False, "error": "Domain already registered."})

        # অর্ডার আইডি জেনারেট
        order_id = generate_order_id()

        user.balance -= price
        user.save()
        
        from datetime import date, timedelta
        expires_on = date.today() + timedelta(days=365) # Default 1 year expiry

        UserDomain.objects.create(user=user, domain=domain)
        DomainOrder.objects.create(
            user=user,
            domain=domain,
            organization=organization,
            address=address,
            city=city,
            state=state,
            postal_code=postal_code,
            country=country,
            phone=phone,
            status="completed",
            expires_on=expires_on, # Add the new expires_on field
            order_id=order_id
        )
        # success পেজে পাঠাও (AJAX হলে order_id রিটার্ন করো)
        return JsonResponse({"success": True, "order_id": order_id})
    return JsonResponse({"success": False, "error": "Invalid request."})

@login_required
def order_success(request, order_id):
    return render(request, 'order_success.html', {"order_id": order_id})


@login_required
def my_domains(request):
    orders = DomainOrder.objects.filter(user=request.user).order_by('-created_at')
    return render(request, 'my_domains.html', {'orders': orders})


@login_required
def manage_domain(request, order_id):
    order = get_object_or_404(DomainOrder, id=order_id, user=request.user)
    dns_records = DNSRecord.objects.filter(order=order) # Fetch DNS records for the domain

    if request.method == "POST" and order.status == "completed":
        name = request.POST.get("name", "")
        type_ = request.POST.get("type", "")
        value = request.POST.get("value", "")
        ttl = request.POST.get("ttl", 60)
        priority = request.POST.get("priority", "")
        comment = request.POST.get("comment", "")
        # Priority ফাঁকা থাকলে None
        priority = int(priority) if priority else None
        if name and type_ and value:
            DNSRecord.objects.create(
                order=order,
                name=name,
                type=type_,
                value=value,
                ttl=ttl,
                priority=priority,
                comment=comment
            )
            messages.success(request, "DNS record added successfully.")
        else:
            messages.error(request, "Please fill all required fields.")
        # রিডাইরেক্ট করো ম্যানেজ পেজে
            return redirect('manage_domain', order_id=order.id)
    return render(request, 'manage_domain.html', {'order': order, 'dns_records': dns_records})

@login_required
@csrf_exempt
def edit_dns_record(request, order_id, record_id):
    order = get_object_or_404(DomainOrder, id=order_id, user=request.user)
    record = get_object_or_404(DNSRecord, id=record_id, order=order)

    if request.method == "POST" and order.status == "completed":
        record.name = request.POST.get("name", "")
        record.type = request.POST.get("type", "")
        record.value = request.POST.get("value", "")
        record.ttl = request.POST.get("ttl", 60)
        priority = request.POST.get("priority", "")
        record.priority = int(priority) if priority else None
        record.comment = request.POST.get("comment", "")
        record.save()
        return JsonResponse({"success": True, "message": "DNS record updated successfully."})
    else:
        return JsonResponse({"success": False, "error": "Invalid request or domain not active."})


@login_required
def delete_dns_record(request, order_id, record_id):
    order = get_object_or_404(DomainOrder, id=order_id, user=request.user)
    record = get_object_or_404(DNSRecord, id=record_id, order=order)
    if order.status == "completed":
        record.delete()
        return JsonResponse({"success": True, "message": "DNS record deleted successfully."})
    else:
        return JsonResponse({"success": False, "error": "Domain not active."})


@login_required
@csrf_exempt
def renew_domain(request):
    if request.method == "POST":
        data = json.loads(request.body)
        order_id = data.get("order_id")
        years = data.get("years")
        price = data.get("price")
        user = request.user

        try:
            order = DomainOrder.objects.get(id=order_id, user=user)
        except DomainOrder.DoesNotExist:
            return JsonResponse({"success": False, "error": "Domain order not found."})

        if user.balance < price:
            return JsonResponse({"success": False, "error": "Insufficient balance. Please add fund."})

        user.balance -= price
        user.save()

        from datetime import date, timedelta
        if order.expires_on:
            new_expiry_date = order.expires_on + timedelta(days=365 * years)
        else:
            new_expiry_date = date.today() + timedelta(days=365 * years)
        
        order.expires_on = new_expiry_date
        order.status = "active" # Ensure status is active after renewal
        order.save()

        messages.success(request, f"{order.domain} has been renewed for {years} year(s).")
        return JsonResponse({"success": True})
    return JsonResponse({"success": False, "error": "Invalid request."})
