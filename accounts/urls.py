from django.urls import path
from . import views

urlpatterns = [
    path('dashboard/', views.dashboard, name='dashboard'),
    path('account/login/', views.login_view, name='login'),
    path('account/register/', views.register, name='register'),
    path('forgot-password/', views.forgot_password, name='forgot_password'),
    path('verify-otp/', views.verify_otp, name='verify_otp'),
    path('verify-otp-register/', views.verify_otp_register, name='verify_otp_register'),
    path('resend-otp-register/', views.resend_otp_register, name='resend_otp_register'),
    path('reset-password/', views.reset_password, name='reset_password'),
    path('user/profile/', views.user_profile, name='user_profile'),
    path('user/profile/edit/', views.edit_profile, name='update_profile'),
    path('user/profile/change_password/', views.change_password, name='change_password'),
    path('user/referrals/', views.refer, name='user_referrals'),
    path('user/referrals/withdraw/', views.withdraw_referral_balance, name='withdraw_referral_balance'),
    path('user/referrals/transfer/', views.transfer_referral_balance, name='transfer_referral_balance'),
    path('user/settings/', views.account_settings, name='site_settings'),
    path('user/balance/transfer/', views.transfer_balance, name='transfer_balance'),
    path('user/logout/', views.logout_view, name='logout'),
    path('get_balance/', views.get_balance, name='get_balance'), # New URL
]
