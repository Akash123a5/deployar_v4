from django.shortcuts import get_object_or_404, render
from django.contrib.auth import get_user_model
from hosting.models import Project
from billing.models import Plan,PlanPrice
from .models import SiteSetting
from .models import Menu, Page, SupportPost, SupportReply
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect
import json
 

# Create your views here.

def home(request):
    User = get_user_model()
    plans = Plan.objects.filter(is_active=True).prefetch_related('prices').order_by('id')
    total_users = User.objects.filter(is_active=True).count()
    total_projects = Project.objects.filter(status="active").count()
    site_setting = SiteSetting.objects.first()
    
    # Fetch menus and pages
    menus = Menu.objects.select_related('page').order_by('order')
    pages = Page.objects.filter(is_active=True)
    
    # Social links from SiteSetting
    social_links = []
    if site_setting:
        if site_setting.twitter_url:
            social_links.append({"url": site_setting.twitter_url, "icon_class": "fab fa-twitter"})
        if site_setting.facebook_url:
            social_links.append({"url": site_setting.facebook_url, "icon_class": "fab fa-facebook-f"})
        if site_setting.linkedin_url:
            social_links.append({"url": site_setting.linkedin_url, "icon_class": "fab fa-linkedin-in"})
        if site_setting.github_url:
            social_links.append({"url": site_setting.github_url, "icon_class": "fab fa-github"})

    # Prepare plans data for JavaScript
    plans_data_for_js = []
    for plan in plans:
        plan_prices = {}
        for price_obj in plan.prices.all():
            plan_prices[price_obj.duration_months] = {
                'price': float(price_obj.price),
                'final_price': float(price_obj.final_price),
                'discount_percentage': float(price_obj.discount_percentage),
                'duration_display': price_obj.get_duration_months_display(),
            }
        plans_data_for_js.append({
            'id': plan.id,
            'name': plan.name,
            'base_price': float(plan.base_price),
            'is_popular': plan.is_popular,
            'features_list': plan.features_list,
            'prices': plan_prices,
        })

    context = {
        "total_users": total_users,
        "total_projects": total_projects,
        "plans": plans, # Keep for Django template rendering
        "plans_data_for_js": plans_data_for_js, # Pass as Python list for template iteration and JS
        "site_name": site_setting.site_name if site_setting else "DEPLOYAR",
        "site_address": site_setting.site_description if site_setting else "",
        "site_phone": site_setting.support_phone if site_setting else "",
        "site_email": site_setting.support_email if site_setting else "",
        "menus": menus,
        "pages": pages,
        "social_links": social_links,
        "hero_video_url": site_setting.hero_video_url if site_setting else "",
        "user": request.user, # Pass the user object to the template
    }

    # Prepare plan durations with pre-calculated multipliers and discounts
    # Assuming the first plan can be used to get generic duration pricing info
    # as discounts are typically tied to duration, not specific plans for the dropdown.
    # If discounts vary per plan for the same duration, this logic needs adjustment.
    dynamic_plan_durations = []
    if plans.exists():
        first_plan = plans.first()
        for duration_value, duration_display in PlanPrice.PLAN_DURATIONS:
            price_obj = first_plan.get_price_for_duration(duration_value)
            multiplier = float(price_obj.final_price / price_obj.price) if price_obj.price else 1.0
            discount_percentage = float(price_obj.discount_percentage)
            dynamic_plan_durations.append({
                'value': duration_value,
                'display': duration_display,
                'multiplier': multiplier,
                'discount': discount_percentage,
            })
    context["plan_durations"] = dynamic_plan_durations
    
    return render(request, "index.html", context)


def some_view(request):
    site_setting = SiteSetting.objects.first()
    menus = Menu.objects.select_related('page').order_by('order')
    pages = Page.objects.filter(is_active=True)
    social_links = [
        {"url": "https://twitter.com/yourbrand", "icon_class": "bi bi-twitter-x"},
        {"url": "https://facebook.com/yourbrand", "icon_class": "bi bi-facebook"},
        # ...etc
    ]
    context = {
        "site_name": site_setting.site_name,
        "site_address": site_setting.site_description,
        "site_phone": site_setting.support_phone if hasattr(site_setting, "support_phone") else "",
        "site_email": site_setting.support_email,
        "menus": menus,
        "pages": pages,
        "social_links": social_links,
    }
    return render(request, "index.html", context)


def page_detail(request, slug):
    page = get_object_or_404(Page, slug=slug, is_active=True)
    return render(request, "page_detail.html", {"page": page})





def forum(request):
    posts = SupportPost.objects.all().order_by('-created_at')
    return render(request, "forum.html", {"posts": posts})

@login_required
def post_create(request):
    if request.method == "POST":
        subject = request.POST.get("subject")
        message = request.POST.get("message")
        if subject and message:
            SupportPost.objects.create(user=request.user, subject=subject, message=message)
            return redirect('forum')
    return render(request, "post_form.html")

def post_detail(request, pk):
    post = get_object_or_404(SupportPost, pk=pk)
    replies = post.replies.all().order_by('created_at')
    return render(request, "post_detail.html", {"post": post, "replies": replies})

@login_required
def reply_create(request, pk):
    post = get_object_or_404(SupportPost, pk=pk)
    if request.method == "POST":
        message = request.POST.get("message")
        if message:
            SupportReply.objects.create(post=post, user=request.user, message=message)
    return redirect('post_detail', pk=pk)
