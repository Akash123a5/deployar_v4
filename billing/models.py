import json # Added for features_json property
import uuid
from django.db import models
from django.urls import reverse
from accounts.models import User
from django.utils import timezone
from config import settings
from decimal import Decimal



class Plan(models.Model):
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, help_text="Short description of the plan")
    features = models.TextField()
    project_limit = models.PositiveIntegerField(default=1)
    database_limit = models.PositiveIntegerField(default=1)
    disk_quota = models.PositiveIntegerField(default=512, help_text="Disk quota in MB")
    ram_limit = models.PositiveIntegerField(default=256, help_text="RAM limit per project in MB")
    cpu_limit = models.PositiveIntegerField(default=1, help_text="CPU limit per project (core or seconds)")
    is_active = models.BooleanField(default=True)
    is_popular = models.BooleanField(default=False, help_text="Mark as popular plan for display")
    base_price = models.DecimalField(max_digits=10, decimal_places=2, default=0.00) # Add base_price

    def __str__(self):
        return f"{self.name} (Project Limit: {self.project_limit})"
    
    @property
    def features_list(self):
        return [f.strip() for f in self.features.split('\n') if f.strip()]

    @property
    def features_json(self):
        return json.dumps(self.features_list)

    def get_price_for_duration(self, duration_months):
        """
        Returns the PlanPrice object for a given duration.
        If not found, returns a PlanPrice-like object with base_price.
        """
        price_obj = self.prices.filter(duration_months=duration_months).first()
        if price_obj:
            return price_obj
        
        # Fallback to a dummy object if no specific PlanPrice is found
        # This ensures that price_per_month and total_price calculations don't break
        class DummyPlanPrice:
            price = self.base_price
            discount_percentage = Decimal('0.00')
            duration_months = duration_months

            @property
            def final_price(self):
                return self.price * (1 - self.discount_percentage / 100)
            
            def get_duration_months_display(self):
                return f"{self.duration_months} Month(s)"

        return DummyPlanPrice()

class PlanPrice(models.Model):
    PLAN_DURATIONS = [
        (1, '1 Month'),
        (3, '3 Months'),
        (6, '6 Months'),
        (12, '1 Year'),
        (24, '2 Years'),
    ]
    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name='prices')
    duration_months = models.PositiveIntegerField(choices=PLAN_DURATIONS)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    discount_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)

    class Meta:
        unique_together = ('plan', 'duration_months')
        ordering = ['duration_months']

    def __str__(self):
        return f"{self.plan.name} - {self.get_duration_months_display()} - ${self.price} ({self.discount_percentage}% off)"

    @property
    def final_price(self):
        return self.price * (1 - self.discount_percentage / 100)

class UserPlan(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='user_plans')
    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name='user_plans')
    plan_price = models.ForeignKey('PlanPrice', on_delete=models.SET_NULL, null=True, blank=True, related_name='user_plans')
    start_date = models.DateTimeField(auto_now_add=True)
    end_date = models.DateTimeField()
    last_renew_email_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ['-end_date']  # শেষ হওয়ার তারিখ অনুসারে সাজানো

    def __str__(self):
        return f"{self.user.username} - {self.plan.name} ({self.start_date.date()} ➞ {self.end_date.date()})"

    @property
    def is_active(self):
        return self.end_date >= timezone.now()
    
    @property
    def days_left(self):
        if self.end_date:
            time_difference = self.end_date - timezone.now()
            return max(0, time_difference.days)
        return 0

    @property
    def total_days(self):
        if self.start_date and self.end_date:
            time_difference = self.end_date - self.start_date
            return max(0, time_difference.days)
        return 0

    @property
    def progress_percent(self):
        total = self.total_days
        if total > 0:
            return ((total - self.days_left) / total) * 100
        return 0

    @staticmethod
    def get_active_plans(user):
       from django.utils import timezone
       return UserPlan.objects.filter(user=user, end_date__gte=timezone.now()).order_by('-end_date')

    @staticmethod
    def has_purchased_free_plan(user):
        # Check if the user has any 'Free' plan, active or expired
        return UserPlan.objects.filter(user=user, plan__name='Free').exists()


class Transaction(models.Model):
    TRANSACTION_TYPES = [
        ('deposit', 'Deposit'),
        ('plan_purchase', 'Plan Purchase'),
        ('referral_bonus', 'Referral Bonus'),
        ('withdrawal', 'Withdrawal'),
        ('refund', 'Refund'),
        ('transfer_sent', 'Transfer Sent'),
        ('transfer_received', 'Transfer Received'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='transactions')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    transaction_type = models.CharField(max_length=20, choices=TRANSACTION_TYPES)
    description = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    transaction_id = models.CharField(max_length=100, unique=True, blank=True, null=True)
    track_id = models.CharField(max_length=100, unique=True, blank=True, null=True)
    is_successful = models.BooleanField(default=False)


    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.get_transaction_type_display()} - {self.amount}"
    

class PaymentGateway(models.Model):
    name = models.CharField(max_length=50, unique=True)
    is_active = models.BooleanField(default=True)
    display_name = models.CharField(max_length=100, blank=True)
    # চাইলে logo/image field, config field ইত্যাদি যোগ করতে পারো

    def __str__(self):
        return self.display_name or self.name
