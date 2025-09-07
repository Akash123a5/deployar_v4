from django.contrib.sitemaps import Sitemap
from django.shortcuts import reverse

class StaticViewSitemap(Sitemap):
    changefreq = "daily"
    priority = 0.8

    def items(self):
        return [
            'home', 'dashboard', 'login', 'register', 'forgot_password',
            'verify_otp', 'verify_otp_register', 'resend_otp_register', 
            'reset_password', 'user_profile', 'update_profile', 'change_password', 
            'user_referrals', 'withdraw_referral_balance', 'site_settings', 'logout', 
            'projects', 'create_project', 'check_subdomain','registered_domains', 
            'my_domains', 'check_domain', 'buy_domain', 'support_tickets', 'support_ticket_create', 
            'forum', 'blog_list', 'blog_create', 'docs_list'
        ]

    def location(self, item):
        return reverse(item)
