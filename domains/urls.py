from django.urls import path
from . import views

urlpatterns = [
    path('domains/', views.domain_management, name='domain_management'),
    path('domains/my/', views.my_domains, name='my_domains'),
    path('check_domain/', views.check_domain, name='check_domain'),
    path('get_domain_price/', views.get_domain_price, name='get_domain_price'), # New URL
    path('buy-domain/', views.buy_domain, name='buy_domain'),
    path('order-success/<str:order_id>/', views.order_success, name='order_success'),
    path('my-domains/', views.my_domains, name='my_domains'),
    path('manage-domain/<int:order_id>/', views.manage_domain, name='manage_domain'),
    path('manage-domain/<int:order_id>/delete-dns/<int:record_id>/', views.delete_dns_record, name='delete_dns_record'),
    path('manage-domain/<int:order_id>/edit_record/<int:record_id>/', views.edit_dns_record, name='edit_dns_record'), # New URL
    path('manage-domain/<int:order_id>/edit-dns/<int:record_id>/', views.edit_dns_record, name='edit_dns_record_ajax'),
    path('renew_domain/', views.renew_domain, name='renew_domain'), # New URL
    path('manage-domain/<int:order_id>/add-dns/', views.add_dns_record, name='add_dns_record'),
]
