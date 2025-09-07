from django.urls import path
from . import views

urlpatterns = [
    path('user/wallet/', views.my_wallet, name='my_wallet'),
    path('user/plans/', views.plan_page_view, name='plans'),
    path('user/buy-plan/', views.buy_plan, name='buy_plan'),
    path('user/add_fund/', views.add_fund, name='add_fund'),
    path('add-fund/cancel/', views.add_funds_cancel, name='add_funds_cancel'),
    path('renew-plan/', views.renew_plan, name='renew_plan'),
    path('upgrade-plan/', views.upgrade_plan, name='upgrade_plan'),
    path('get-upgrade-options/', views.get_upgrade_options, name='get_upgrade_options'),

    path('success/<uuid:token>/', views.payment_success, name='payment_success'),


    path('oxapay/webhook/', views.oxapay_webhook, name='oxapay_webhook'),
    path('oxapay/return/<str:status>/<str:track_id>/', views.oxapay_payment_return, name='oxapay_payment_return'),
]
