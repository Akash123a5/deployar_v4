from django.contrib import admin
from .models import DomainPrice, UserDomain, DomainOrder, DNSRecord



class DNSRecordAdmin(admin.ModelAdmin):
    list_display = ('order', 'name', 'type', 'value', 'ttl', 'priority', 'comment', 'created_at')
    search_fields = ('order__domain', 'name', 'type')
    list_filter = ('type', 'created_at')
admin.site.register(DNSRecord, DNSRecordAdmin)



class DomainOrderAdmin(admin.ModelAdmin):
    list_display = ('order_id', 'user', 'domain','status', 'created_at')
    search_fields = ('order_id', 'user__username', 'domain__domain_name')
    list_filter = ('status', 'created_at')
admin.site.register(DomainOrder, DomainOrderAdmin)



class DomainAdmin(admin.ModelAdmin):
    list_display = ('extension', 'price')
    search_fields = ('extension',)
admin.site.register(DomainPrice, DomainAdmin)

class RegisteredDomainAdmin(admin.ModelAdmin):
    list_display = ('domain', 'user', 'registered_at')
    search_fields = ('domain__domain_name', 'user__username')
    list_filter = ('registered_at',)

admin.site.register(UserDomain, RegisteredDomainAdmin)
