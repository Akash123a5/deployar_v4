from django.db import models
from accounts.models import User
from core.models import SiteSetting
from hosting.models import Project

class ProjectDatabase(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='databases')
    db_name = models.CharField(max_length=64)
    db_user = models.CharField(max_length=64)
    db_pass = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.db_name} ({self.db_user})"