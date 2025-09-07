from django.db import models
from django.conf import settings

class DomainPrice(models.Model):
    extension = models.CharField(max_length=20, unique=True)  # যেমন: .com, .net
    price = models.PositiveIntegerField()

    def __str__(self):
        return f"{self.extension} - {self.price}৳"


class UserDomain(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    domain = models.CharField(max_length=255, unique=True)
    registered_at = models.DateTimeField(auto_now_add=True)


class DomainOrder(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    domain = models.CharField(max_length=255)
    organization = models.CharField(max_length=255)
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=20)
    country = models.CharField(max_length=100)
    phone = models.CharField(max_length=30)
    order_id = models.CharField(max_length=20, unique=True, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_on = models.DateField(null=True, blank=True) # New field for expiry date
    status = models.CharField(max_length=20, default="pending")

    def __str__(self):
        return f"Order {self.order_id} - {self.domain} ({self.status}) by {self.user.username}"


class DNSRecord(models.Model):
    order = models.ForeignKey(DomainOrder, related_name="dns_records", on_delete=models.CASCADE)
    name = models.CharField(max_length=100, blank=True)
    type = models.CharField(max_length=10)
    value = models.CharField(max_length=255)
    ttl = models.PositiveIntegerField(default=60)
    priority = models.PositiveIntegerField(null=True, blank=True)
    comment = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.type}) - {self.value} (Order: {self.order.order_id})"
