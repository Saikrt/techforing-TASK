import re
import requests
from django.utils.deprecation import MiddlewareMixin
from django.http import JsonResponse
from urllib.parse import urlparse

class ExternalServiceCircuitBreakerMiddleware(MiddlewareMixin):
    """
    Middleware to implement circuit breaker pattern for external service calls
    """
    
    def __init__(self, get_response):
        super().__init__(get_response)
        self.circuit_breakers = {}
        self.monitored_domains = getattr(settings, 'CIRCUIT_BREAKER_DOMAINS', [
            'auth-api.example.com',
            'billing-api.example.com',
            'notification-service.example.com'
        ])
        
        # Patch requests module to intercept HTTP calls
        self._patch_requests()
    
    def _patch_requests(self):
        """Patch requests module to add circuit breaker logic"""
        original_request = requests.request
        
        def patched_request(method, url, **kwargs):
            domain = urlparse(url).netloc
            
            # Only apply circuit breaker to monitored domains
            if domain in self.monitored_domains:
                circuit_breaker = self._get_circuit_breaker(domain)
                
                # Check if request can proceed
                if not circuit_breaker.can_proceed():
                    logger.warning(f"Circuit breaker BLOCKED request to {domain}")
                    raise requests.exceptions.ConnectionError(
                        f"Circuit breaker is OPEN for {domain}"
                    )
                
                try:
                    # Make the actual request
                    response = original_request(method, url, **kwargs)
                    
                    # Check if response indicates failure
                    if response.status_code >= 500:
                        circuit_breaker.record_failure()
                        logger.warning(
                            f"Circuit breaker recorded failure for {domain} "
                            f"(status: {response.status_code})"
                        )
                    else:
                        circuit_breaker.record_success()
                    
                    return response
                
                except (requests.exceptions.ConnectionError, 
                       requests.exceptions.Timeout,
                       requests.exceptions.RequestException) as e:
                    
                    # Record failure for connection/timeout errors
                    circuit_breaker.record_failure()
                    logger.error(f"Circuit breaker recorded failure for {domain}: {str(e)}")
                    raise
            
            # For non-monitored domains, proceed normally
            return original_request(method, url, **kwargs)
        
        requests.request = patched_request
    
    def _get_circuit_breaker(self, domain: str) -> CircuitBreaker:
        """Get or create circuit breaker for domain"""
        if domain not in self.circuit_breakers:
            config = CircuitBreakerConfig(
                failure_threshold=getattr(settings, 'CIRCUIT_BREAKER_FAILURE_THRESHOLD', 3),
                timeout_window=getattr(settings, 'CIRCUIT_BREAKER_TIMEOUT_WINDOW', 60),
                recovery_timeout=getattr(settings, 'CIRCUIT_BREAKER_RECOVERY_TIMEOUT', 120),
                success_threshold=getattr(settings, 'CIRCUIT_BREAKER_SUCCESS_THRESHOLD', 2)
            )
            self.circuit_breakers[domain] = CircuitBreaker(domain, config)
        
        return self.circuit_breakers[domain]