from django.db import models
from django.contrib.auth.models import User

class Product(models.Model):
    product_id = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)

class Role(models.Model):
    name = models.CharField(max_length=50)
    tenant = models.ForeignKey('Tenant', on_delete=models.CASCADE)
    
    class Meta:
        unique_together = ['name', 'tenant']

class Feature(models.Model):
    name = models.CharField(max_length=50)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    
    class Meta:
        unique_together = ['name', 'product']

class Permission(models.Model):
    PERMISSION_TYPES = [
        ('read', 'Read'),
        ('write', 'Write'),
        ('delete', 'Delete'),
        ('admin', 'Admin'),
    ]
    
    role = models.ForeignKey(Role, on_delete=models.CASCADE)
    feature = models.ForeignKey(Feature, on_delete=models.CASCADE)
    permission_type = models.CharField(max_length=10, choices=PERMISSION_TYPES)
    
    class Meta:
        unique_together = ['role', 'feature', 'permission_type']

class UserRole(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    role = models.ForeignKey(Role, on_delete=models.CASCADE)
    tenant = models.ForeignKey('Tenant', on_delete=models.CASCADE)
    
    class Meta:
        unique_together = ['user', 'role', 'tenant']