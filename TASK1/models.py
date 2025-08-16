from django.db import models
from django.contrib.auth.models import User
import uuid
from datetime import datetime, timedelta
from django.utils import timezone

class Tenant(models.Model):
    name = models.CharField(max_length=100)
    subdomain = models.CharField(max_length=50, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

class Invitation(models.Model):
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('ACCEPTED', 'Accepted'),
        ('CANCELLED', 'Cancelled'),
        ('EXPIRED', 'Expired'),
    ]
    
    name = models.CharField(max_length=100)
    email = models.EmailField()
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='PENDING')
    token = models.CharField(max_length=100, unique=True, default=uuid.uuid4)
    expiration_date = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    # Bonus metadata
    inviter_ip = models.GenericIPAddressField(null=True, blank=True)
    note = models.TextField(null=True, blank=True)
    
    def save(self, *args, **kwargs):
        if not self.expiration_date:
            self.expiration_date = timezone.now() + timedelta(days=7)
        if not self.token:
            self.token = str(uuid.uuid4())
        super().save(*args, **kwargs)
    
    def is_expired(self):
        return timezone.now() > self.expiration_date
    
    class Meta:
        unique_together = ['email', 'tenant']