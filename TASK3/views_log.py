from django.http import JsonResponse
from .models import Tenant
from .logging_config import ContextLogger
from .http_client import TracedHttpClient

logger = ContextLogger(__name__)

def create_tenant(request):
    logger.info("Creating new tenant", extra={
        'endpoint': 'create_tenant'
    })
    
    try:
        # Create tenant logic
        tenant_name = request.POST.get('name')
        tenant = Tenant.objects.create(name=tenant_name)
        
        # Call auth service to set up tenant permissions
        auth_response = TracedHttpClient.post(
            'http://auth-service/api/setup-tenant/',
            json={'tenant_id': tenant.id, 'tenant_name': tenant.name}
        )
        
        logger.info("Tenant created successfully", extra={
            'tenant_id': tenant.id,
            'tenant_name': tenant.name,
            'auth_service_response': auth_response.status_code
        })
        
        return JsonResponse({
            'status': 'success',
            'tenant_id': tenant.id
        })
        
    except Exception as e:
        logger.error("Failed to create tenant", extra={
            'error': str(e),
            'tenant_name': tenant_name
        })
        return JsonResponse({'status': 'error', 'message': str(e)})


