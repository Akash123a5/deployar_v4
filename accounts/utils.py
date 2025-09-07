from django.core.mail import EmailMessage, get_connection
from django.template.loader import render_to_string
from django.utils import timezone
from core.models import SiteSetting

def send_otp_email(email, otp_code, purpose="reset"):
    site_setting = SiteSetting.objects.first()
    if not site_setting:
        raise Exception("Site email settings not configured.")

    # Content আলাদা করার জন্য
    if purpose == "register":
        email_title = "Email Verification Code"
        email_message = "Please use the following OTP to verify your email address:"
        subject = "Verify your email"
    elif purpose == "reset":
        email_title = "Password Reset Code"
        email_message = "Use the following OTP to reset your password:"
        subject = "Reset your password"
    else:
        email_title = "Verification Code"
        email_message = "Your OTP code:"
        subject = "Your OTP Code"

    html_content = render_to_string("email/email_otp.html", {
    "company_name": site_setting.site_name,
    "company_logo_url": site_setting.site_logo.url if site_setting.site_logo else None,
    "company_address": site_setting.site_url,  # চাইলে আলাদা address ফিল্ড বানাতে পারো
    "email_title": email_title,
    "email_message": email_message,
    "otp_code": otp_code,
    "otp_expiry_minutes": 10,
    "subject": subject,
    "year": timezone.now().year,
})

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
        to=[email],
        connection=connection,
    )
    email_msg.content_subtype = "html"
    email_msg.send()