from django.db import models
from core.models import SiteSetting
from accounts.models import User

class Domain(models.Model):
    name = models.CharField(max_length=255, unique=True) 
    domain = models.CharField(max_length=255, unique=True)  # Full domain name, e.g. "example.com"
    cloudflare_email = models.EmailField()
    cloudflare_token = models.CharField(max_length=255)
    cloudflare_zone_id = models.CharField(max_length=64)

    def __str__(self):
        return self.name
    


PYTHON_VERSION_CHOICES = [
    ('3.13', 'Python 3.13'),
    ('3.12', 'Python 3.12'),
    ('3.11', 'Python 3.11'),
    ('3.10', 'Python 3.10'),
]

PROJECT_TYPE_CHOICES = [
    ('django', 'Django'),
    ('flask', 'Flask'),
    ('fastapi', 'FastAPI'),
    ('python', 'Raw Python'),
]


class Project(models.Model):
    user = models.ForeignKey('accounts.User', on_delete=models.CASCADE, related_name='projects')
    name = models.CharField(max_length=255)
    domain = models.ForeignKey(Domain, on_delete=models.CASCADE, related_name='projects', null=True, blank=True)
    subdomain = models.CharField(max_length=100)  # যেমন: 'shop' -> shop.example.com
    site_setting = models.ForeignKey(SiteSetting, on_delete=models.CASCADE, related_name='projects', null=True, blank=True)  # নাম পরিবর্তন
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    port = models.IntegerField(null=True, blank=True)
    static_path = models.CharField(max_length=255, null=True, blank=True)
    venv_path = models.CharField(max_length=255, null=True, blank=True)
    project_type = models.CharField(max_length=20, choices=PROJECT_TYPE_CHOICES, default='django')
    project_root = models.CharField(max_length=255, null=True, blank=True)
    status = models.CharField(max_length=20, choices=[('active', 'Active'), ('inactive', 'Inactive')],
    default='active')  # future use
    project_created_status = models.CharField(max_length=20, choices=[('pending', 'Pending'), ('ready', 'Ready'), ('error', 'Error')], default='pending')
    entrypoint = models.CharField(max_length=100, default='main.py')  # যেমন: main.py, myproject.asgi:application
    python_version = models.CharField(max_length=10, choices=PYTHON_VERSION_CHOICES, default='3.12')

    class Meta:
        unique_together = ('domain', 'subdomain')

    def __str__(self):
        return self.name
    
    


class CustomDomain(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='custom_domains')
    project = models.ForeignKey('Project', on_delete=models.CASCADE, related_name='custom_domains')
    domain = models.CharField(max_length=255, unique=True)
    is_connected = models.BooleanField(default=False)
    last_checked = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.domain
    

class Deployment(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="deployments")
    version = models.CharField(max_length=50, default="File Upload")
    status = models.CharField(max_length=20, default="Success")
    created_at = models.DateTimeField(auto_now_add=True)

    



class ProjectLog(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="deploy_logs")
    log = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Log {self.id} for {self.project.name}"
