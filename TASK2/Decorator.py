from functools import wraps
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from .models import Permission, Feature, Product, UserRole
import requests
from django.conf import settings

class PermissionService:
    """Service to check permissions locally or via centralized API"""
    
    @staticmethod
    def get_user_tenant(request):
        """Extract tenant from request (subdomain, header, etc.)"""
        # Method 1: From subdomain
        host = request.get_host()
        if '.' in host:
            subdomain = host.split('.')[0]
            try:
                from .models import Tenant
                return Tenant.objects.get(subdomain=subdomain)
            except Tenant.DoesNotExist:
                pass
        
        # Method 2: From header
        tenant_id = request.META.get('HTTP_X_TENANT_ID')
        if tenant_id:
            try:
                from .models import Tenant
                return Tenant.objects.get(id=tenant_id)
            except Tenant.DoesNotExist:
                pass
        
        # Method 3: From user's default tenant
        if hasattr(request.user, 'default_tenant'):
            return request.user.default_tenant
        
        return None
    
    @staticmethod
    def check_permission_local(user, tenant, product_id, feature_name, permission_type):
        """Check permission using local database"""
        try:
            # Get product and feature
            product = Product.objects.get(product_id=product_id)
            feature = Feature.objects.get(name=feature_name, product=product)
            
            # Get user roles for this tenant
            user_roles = UserRole.objects.filter(user=user, tenant=tenant)
            
            # Check if any role has the required permission
            for user_role in user_roles:
                if Permission.objects.filter(
                    role=user_role.role,
                    feature=feature,
                    permission_type=permission_type
                ).exists():
                    return True
            
            return False
        except (Product.DoesNotExist, Feature.DoesNotExist):
            return False
    
    @staticmethod
    def check_permission_api(user, tenant, product_id, feature_name, permission_type):
        """Check permission using centralized Auth API"""
        try:
            auth_api_url = getattr(settings, 'AUTH_API_URL', None)
            if not auth_api_url:
                # Fallback to local check
                return PermissionService.check_permission_local(
                    user, tenant, product_id, feature_name, permission_type
                )
            
            payload = {
                'user_id': user.id,
                'tenant_id': tenant.id if tenant else None,
                'product_id': product_id,
                'feature': feature_name,
                'permission': permission_type
            }
            
            response = requests.post(
                f"{auth_api_url}/check-permission/",
                json=payload,
                timeout=5,
                headers={
                    'Authorization': f'Bearer {getattr(settings, "AUTH_API_TOKEN", "")}',
                    'Content-Type': 'application/json'
                }
            )
            
            if response.status_code == 200:
                return response.json().get('allowed', False)
            
            # If API fails, fallback to local check
            return PermissionService.check_permission_local(
                user, tenant, product_id, feature_name, permission_type
            )
            
        except (requests.RequestException, requests.Timeout):
            # Fallback to local check on API failure
            return PermissionService.check_permission_local(
                user, tenant, product_id, feature_name, permission_type
            )

def check_permission(product_id, feature, permission, use_api=False):
    """
    Decorator to check user permissions for a specific product feature.
    
    Args:
        product_id (str): Product identifier
        feature (str): Feature name
        permission (str): Permission type ('read', 'write', 'delete', 'admin')
        use_api (bool): Whether to use centralized API or local database
    
    Usage:
        @check_permission(product_id="dashboard", feature="analytics", permission="read")
        def my_view(request):
            # Your view logic here
    """
    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapper(request, *args, **kwargs):
            # Get user and tenant
            user = request.user
            tenant = PermissionService.get_user_tenant(request)
            
            if not tenant:
                return JsonResponse(
                    {'error': 'Tenant not found'}, 
                    status=400
                )
            
            # Check permission
            if use_api:
                has_permission = PermissionService.check_permission_api(
                    user, tenant, product_id, feature, permission
                )
            else:
                has_permission = PermissionService.check_permission_local(
                    user, tenant, product_id, feature, permission
                )
            
            if not has_permission:
                return JsonResponse(
                    {
                        'error': 'Permission denied',
                        'required': {
                            'product': product_id,
                            'feature': feature,
                            'permission': permission
                        }
                    }, 
                    status=403
                )
            
            # Add permission info to request for later use
            request.permission_context = {
                'product_id': product_id,
                'feature': feature,
                'permission': permission,
                'tenant': tenant
            }
            
            return view_func(request, *args, **kwargs)
        
        return wrapper
    return decorator

# Advanced decorator with multiple permissions
def check_permissions(*permission_configs, require_all=True):
    """
    Decorator to check multiple permissions.
    
    Args:
        *permission_configs: Tuples of (product_id, feature, permission)
        require_all (bool): If True, all permissions required. If False, any permission is enough.
    
    Usage:
        @check_permissions(
            ("dashboard", "analytics", "read"),
            ("dashboard", "reports", "write"),
            require_all=False
        )
    """
    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapper(request, *args, **kwargs):
            user = request.user
            tenant = PermissionService.get_user_tenant(request)
            
            if not tenant:
                return JsonResponse({'error': 'Tenant not found'}, status=400)
            
            permission_results = []
            
            for product_id, feature, permission in permission_configs:
                has_permission = PermissionService.check_permission_local(
                    user, tenant, product_id, feature, permission
                )
                permission_results.append(has_permission)
            
            # Check if requirements are met
            if require_all:
                access_granted = all(permission_results)
            else:
                access_granted = any(permission_results)
            
            if not access_granted:
                return JsonResponse(
                    {
                        'error': 'Permission denied',
                        'required_permissions': [
                            {'product': p, 'feature': f, 'permission': perm}
                            for p, f, perm in permission_configs
                        ]
                    },
                    status=403
                )
            
            return view_func(request, *args, **kwargs)
        
        return wrapper
    return decorator