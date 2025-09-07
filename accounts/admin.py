from django.contrib import admin
from .models import User, UserProfile, Referral,Withdrawal, EmailOTP
from django.contrib.auth.models import Group

admin.site.unregister(Group)


@admin.register(Withdrawal)
class WithdrawalAdmin(admin.ModelAdmin):
    list_display = ['user', 'amount', 'status']
    list_filter = ['status']  # এখানে লিস্ট বা টিউপল ব্যবহার করুন

    # def has_add_permission(self, request):
    #     return False

@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'ref_code', 'referrer')
    search_fields = ('user__email', 'user__username', 'ref_code')
    list_filter = ('referrer',)
    ordering = ('user__date_joined',)

@admin.register(Referral)
class ReferralAdmin(admin.ModelAdmin):
    list_display = ('referrer', 'referred', 'created_at')
    search_fields = ('referrer__email', 'referred__email')
    list_filter = ('created_at',)
    ordering = ('-created_at',)

@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ('email', 'username', 'balance', 'referral_balance', 'is_active', 'is_staff', 'date_joined')
    search_fields = ('email', 'username')
    list_filter = ('is_active', 'is_staff')
    ordering = ('-date_joined',)


    

@admin.register(EmailOTP)
class EmailOTPAdmin(admin.ModelAdmin):
    list_display = ('email', 'otp_code', 'purpose', 'created_at')
    search_fields = ('email', 'otp_code', 'purpose')
    ordering = ('-created_at',)

    def has_add_permission(self, _request):
        return False
