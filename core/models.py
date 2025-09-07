from django.db import models

class SiteSetting(models.Model):
    referral_commission_percent = models.PositiveIntegerField(default=10, help_text="Referral commission percent (admin can change)")
    min_withdrawal_amount = models.DecimalField(max_digits=12, decimal_places=2, default=100, help_text="Minimum withdrawal amount (admin can change)")
    ip_address = models.GenericIPAddressField(default='204.12.199.9', help_text="IP address for the site (admin can change)")
    site_name = models.CharField(max_length=100, default='My Site', help_text="Name of the site (admin can change)")
    site_logo = models.ImageField(upload_to='site_logos/', blank=True, null=True, help_text="Logo of the site (admin can change)")
    site_description = models.TextField(blank=True, null=True, help_text="Description of the site (admin can change)")
    site_keywords = models.CharField(max_length=255, blank=True, null=True, help_text="Keywords for the site (admin can change)")
    site_favicon = models.ImageField(upload_to='site_favicons/', blank=True, null=True, help_text="Favicon of the site (admin can change)")
    site_url = models.URLField(default='https://example.com', help_text="URL of the site (admin can change)")
    oxapay_api_key = models.CharField(max_length=255, blank=True, null=True)
    oxapay_sandbox_mode = models.BooleanField(default=True, help_text="Enable sandbox mode for OxaPay (admin can change)")
    email_host = models.CharField(max_length=255, blank=True, null=True)
    email_port = models.PositiveIntegerField(blank=True, null=True)
    email_host_user = models.CharField(max_length=255, blank=True, null=True)
    email_host_password = models.CharField(max_length=255, blank=True, null=True)
    email_use_tls = models.BooleanField(default=True)
    email_use_ssl = models.BooleanField(default=False)
    default_from_email = models.CharField(max_length=255, blank=True, null=True)
    support_email = models.EmailField(max_length=255, blank=True, null=True)
    support_phone = models.CharField(max_length=30, blank=True, null=True, help_text="Support phone number")
    admin_email = models.EmailField(max_length=255, blank=True, null=True)
    facebook_url = models.URLField(blank=True, null=True)
    twitter_url = models.URLField(blank=True, null=True)
    linkedin_url = models.URLField(blank=True, null=True)
    github_url = models.URLField(blank=True, null=True)
    google_recaptcha_secret_key = models.CharField(max_length=255, blank=True, null=True)
    google_recaptcha_site_key = models.CharField(max_length=255, blank=True, null=True)
    hero_video_url = models.URLField(blank=True, null=True, help_text="Hero section YouTube video URL")


    def __str__(self):
        return "Site Settings"




from django.conf import settings

class Page(models.Model):
    title = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    content = models.TextField()
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse('page_detail', args=[self.slug])

class Menu(models.Model):
    title = models.CharField(max_length=100)
    page = models.ForeignKey(Page, on_delete=models.CASCADE, related_name='menus', blank=True, null=True)
    url = models.URLField(blank=True, null=True, help_text="If set, this URL will be used instead of a page.")
    order = models.PositiveIntegerField(default=0)

    def __str__(self):
        return self.title

    def get_url(self):
        if self.url:
            return self.url
        elif self.page:
            return self.page.get_absolute_url()
        return "#"
    


from django.db import models
from django.conf import settings

class SupportPost(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='support_posts')
    subject = models.CharField(max_length=200)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.subject

class SupportReply(models.Model):
    post = models.ForeignKey(SupportPost, on_delete=models.CASCADE, related_name='replies')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='support_replies')
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Reply by {self.user} at {self.created_at:%Y-%m-%d %H:%M}"