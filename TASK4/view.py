from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.contrib.admin.views.decorators import staff_member_required

@staff_member_required
def circuit_breaker_status(request):
    """Get status of all circuit breakers"""
    middleware = ExternalServiceCircuitBreakerMiddleware(None)
    
    status = {}
    for domain in middleware.monitored_domains:
        circuit_breaker = middleware._get_circuit_breaker(domain)
        status[domain] = circuit_breaker.get_stats_summary()
    
    return JsonResponse({
        'status': 'success',
        'circuit_breakers': status
    })

@staff_member_required
@require_http_methods(["POST"])
@csrf_exempt
def reset_circuit_breaker(request, domain):
    """Manually reset a circuit breaker"""
    middleware = ExternalServiceCircuitBreakerMiddleware(None)
    
    if domain not in middleware.monitored_domains:
        return JsonResponse({
            'status': 'error',
            'message': f'Domain {domain} is not monitored'
        }, status=400)
    
    # Reset circuit breaker by clearing cache
    cache_key_prefix = f"circuit_breaker:{domain}"
    cache.delete(f"{cache_key_prefix}:stats")
    cache.delete(f"{cache_key_prefix}:failures")
    
    logger.info(f"Circuit breaker for {domain} manually reset")
    
    return JsonResponse({
        'status': 'success',
        'message': f'Circuit breaker for {domain} has been reset'
    })

# settings.py - Django settings
MIDDLEWARE = [
    'myapp.middleware.ExternalServiceCircuitBreakerMiddleware',
    # ... other middleware
]

# Circuit breaker configuration
CIRCUIT_BREAKER_DOMAINS = [
    'auth-api.example.com',
    'billing-api.example.com',
    'notification-service.example.com',
]

CIRCUIT_BREAKER_FAILURE_THRESHOLD = 3  # failures before opening circuit
CIRCUIT_BREAKER_TIMEOUT_WINDOW = 60    # window to count failures (seconds)
CIRCUIT_BREAKER_RECOVERY_TIMEOUT = 120 # time before attempting recovery (seconds)
CIRCUIT_BREAKER_SUCCESS_THRESHOLD = 2  # successes needed to close circuit

# Example usage in views
import requests
from django.http import JsonResponse

def call_auth_service(request):
    """Example view that calls external auth service"""
    try:
        response = requests.post(
            'https://auth-api.example.com/validate',
            json={'token': request.headers.get('Authorization')},
            timeout=5
        )
        
        if response.status_code == 200:
            return JsonResponse({'status': 'valid', 'user': response.json()})
        else:
            return JsonResponse({'status': 'invalid'}, status=401)
    
    except requests.exceptions.ConnectionError as e:
        # Circuit breaker will automatically handle this
        logger.error(f"Auth service unavailable: {str(e)}")
        return JsonResponse({
            'status': 'error',
            'message': 'Authentication service temporarily unavailable'
        }, status=503)

def call_billing_service(request):
    """Example view that calls external billing service"""
    try:
        response = requests.get(
            'https://billing-api.example.com/user/invoices',
            headers={'Authorization': request.headers.get('Authorization')},
            timeout=10
        )
        
        return JsonResponse({
            'invoices': response.json()
        })
    
    except requests.exceptions.ConnectionError:
        return JsonResponse({
            'status': 'error',
            'message': 'Billing service temporarily unavailable'
        }, status=503)

# urls.py
from django.urls import path
from . import views

urlpatterns = [
    path('circuit-breaker/status/', views.circuit_breaker_status, name='circuit-breaker-status'),
    path('circuit-breaker/reset/<str:domain>/', views.reset_circuit_breaker, name='reset-circuit-breaker'),
    
    # Example endpoints
    path('auth/validate/', views.call_auth_service, name='validate-auth'),
    path('billing/invoices/', views.call_billing_service, name='get-invoices'),
]

# Monitoring and alerting integration
class CircuitBreakerMonitor:
    """Monitor circuit breaker states and send alerts"""
    
    @staticmethod
    def check_and_alert():
        """Check all circuit breakers and send alerts if needed"""
        middleware = ExternalServiceCircuitBreakerMiddleware(None)
        
        alerts = []
        for domain in middleware.monitored_domains:
            circuit_breaker = middleware._get_circuit_breaker(domain)
            stats = circuit_breaker.get_stats_summary()
            
            if stats['state'] == 'open':
                alerts.append({
                    'domain': domain,
                    'message': f'Circuit breaker is OPEN for {domain}',
                    'severity': 'high',
                    'stats': stats
                })
            elif stats['failures_in_window'] >= 2:  # Warning threshold
                alerts.append({
                    'domain': domain,
                    'message': f'High failure rate detected for {domain}',
                    'severity': 'medium',
                    'stats': stats
                })
        
        return alerts

# Management command for monitoring
# management/commands/monitor_circuit_breakers.py
from django.core.management.base import BaseCommand

class Command(BaseCommand):
    help = 'Monitor circuit breaker states'
    
    def handle(self, *args, **options):
        monitor = CircuitBreakerMonitor()
        alerts = monitor.check_and_alert()
        
        if alerts:
            self.stdout.write(
                self.style.WARNING(f'Found {len(alerts)} circuit breaker alerts')
            )
            for alert in alerts:
                self.stdout.write(f"- {alert['message']}")
        else:
            self.stdout.write(
                self.style.SUCCESS('All circuit breakers are healthy')
            )