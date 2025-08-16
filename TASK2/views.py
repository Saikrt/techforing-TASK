from django.http import JsonResponse
from .decorators import check_permission, check_permissions

@check_permission(product_id="dashboard", feature="analytics", permission="read")
def dashboard_analytics(request):
    """View for dashboard analytics - requires read permission"""
    return JsonResponse({
        'data': 'analytics data here',
        'tenant': request.permission_context['tenant'].name
    })

@check_permission(product_id="dashboard", feature="reports", permission="write", use_api=True)
def create_report(request):
    """Create report - requires write permission, uses centralized API"""
    return JsonResponse({'message': 'Report created successfully'})

@check_permissions(
    ("billing", "invoices", "read"),
    ("billing", "payments", "read"),
    require_all=False
)
def billing_overview(request):
    """Billing overview - requires either invoice read OR payment read permission"""
    return JsonResponse({'billing': 'overview data'})

# Middleware for automatic tenant resolution
class TenantMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
    
    def __call__(self, request):
        # Add tenant to request if not already present
        if not hasattr(request, 'tenant'):
            request.tenant = PermissionService.get_user_tenant(request)
        
        response = self.get_response(request)
        return response