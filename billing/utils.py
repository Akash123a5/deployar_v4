from django.core.mail import EmailMessage, get_connection
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from accounts.models import User
from core.models import SiteSetting

def get_site_setting():
    return SiteSetting.objects.first()

def send_dynamic_email(to_email, subject, template_name, context):
    site_setting = get_site_setting()
    if not site_setting:
        raise Exception("Site settings not configured.")

    # Add site info to context
    context.update({
        "company_name": site_setting.site_name,
        "company_logo_url": site_setting.site_logo.url if site_setting.site_logo else None,
        "company_address": site_setting.site_url,
        "year": timezone.now().year,
    })

    html_content = render_to_string(template_name, context)

    connection = get_connection(
        host=site_setting.email_host,
        port=site_setting.email_port,
        username=site_setting.email_host_user,
        password=site_setting.email_host_password,
        use_tls=site_setting.email_use_tls,
        use_ssl=site_setting.email_use_ssl,
        fail_silently=False,
    )

    email_msg = EmailMessage(
        subject=subject,
        body=html_content,
        from_email=site_setting.default_from_email or site_setting.email_host_user,
        to=[to_email],
        connection=connection,
    )
    email_msg.content_subtype = "html"
    email_msg.send()


def send_funds_added_email(user, amount, txn_id, payment_method, date, updated_balance):
    site_setting = get_site_setting()
    if not site_setting:
        raise Exception("Site settings not configured for wallet URL.")

    subject = "Funds Added Successfully"
    context = {
        "user_name": user.full_name or user.email,
        "amount": amount,
        "transaction_id": txn_id,
        "payment_method": payment_method,
        "date": date,
        "updated_balance": updated_balance,
        "wallet_url": site_setting.site_url + reverse('my_wallet'),
    }
    send_dynamic_email(
        to_email=user.email,
        subject=subject,
        template_name="email/add_funds.html",
        context=context,
    )


def send_plan_buy_email(user, plan_name, billing_cycle, renewal_date, manage_url):
    site_setting = get_site_setting()
    if not site_setting:
        raise Exception("Site settings not configured for manage URL.")

    subject = "Subscription Activated"
    context = {
        "user_name": user.full_name or user.email,
        "plan_name": plan_name,
        "billing_cycle": billing_cycle,
        "renewal_date": renewal_date,
        "manage_url": manage_url,
    }
    send_dynamic_email(
        to_email=user.email,
        subject=subject,
        template_name="email/buy_plan.html",
        context=context,
    )
