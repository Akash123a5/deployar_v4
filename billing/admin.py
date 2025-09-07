from django.contrib import admin
from .models import Plan, UserPlan, PaymentGateway,  PlanPrice


class PlanPriceInline(admin.TabularInline):
    model = PlanPrice
    extra = 1 # Number of empty forms to display

class PlanAdmin(admin.ModelAdmin):
    list_display = ('name', 'project_limit', 'is_active')
    search_fields = ('name',)
    inlines = [PlanPriceInline]

class UserPlanAdmin(admin.ModelAdmin):
    list_display = ('user', 'plan', 'plan_price', 'start_date', 'end_date', 'is_active')
    search_fields = ('user__username', 'plan__name', 'plan_price__duration_months')
    list_filter = ('plan', 'plan_price__duration_months')
    ordering = ('-end_date',)
   

admin.site.register(Plan, PlanAdmin)
admin.site.register(UserPlan, UserPlanAdmin)
admin.site.register(PlanPrice)










