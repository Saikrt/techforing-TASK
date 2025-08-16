import threading
import uuid
from django.utils.deprecation import MiddlewareMixin

# Thread-local storage for trace ID
_trace_context = threading.local()

class TraceMiddleware(MiddlewareMixin):
    """Middleware to handle trace ID propagation"""
    
    def process_request(self, request):
        # Get trace ID from header or generate new one
        trace_id = request.META.get('HTTP_X_TRACE_ID', str(uuid.uuid4()))
        
        # Store in thread-local storage
        _trace_context.trace_id = trace_id
        
        # Add to request for easy access
        request.trace_id = trace_id
        
        # Set response header
        self.trace_id = trace_id
    
    def process_response(self, request, response):
        # Add trace ID to response header
        if hasattr(self, 'trace_id'):
            response['X-Trace-ID'] = self.trace_id
        return response

def get_trace_id():
    """Get current trace ID from thread-local storage"""
    return getattr(_trace_context, 'trace_id', str(uuid.uuid4()))

# Custom logging adapter
class ContextLogger:
    """Logger that automatically includes context information"""
    
    def __init__(self, logger_name):
        self.logger = logging.getLogger(logger_name)
    
    def _add_context(self, extra=None):
        """Add contextual information to log record"""
        context = {
            'trace_id': get_trace_id()
        }
        
        # Add request context if available
        try:
            from django.core.context_processors import request
            if hasattr(request, 'user') and request.user.is_authenticated:
                context['user_id'] = request.user.id
        except:
            pass
        
        if extra:
            context.update(extra)
        
        return context
    
    def debug(self, message, extra=None):
        self.logger.debug(message, extra=self._add_context(extra))
    
    def info(self, message, extra=None):
        self.logger.info(message, extra=self._add_context(extra))
    
    def warning(self, message, extra=None):
        self.logger.warning(message, extra=self._add_context(extra))
    
    def error(self, message, extra=None):
        self.logger.error(message, extra=self._add_context(extra))
    
    def critical(self, message, extra=None):
        self.logger.critical(message, extra=self._add_context(extra))

# settings.py - Django settings for logging
LOGGING_CONFIG = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'json': {
            '()': 'myapp.logging_config.JSONFormatter',
            'service_name': os.environ.get('SERVICE_NAME', 'django-app')
        }
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'json',
            'stream': 'ext://sys.stdout'
        },
        'file': {
            'class': 'logging.FileHandler',
            'formatter': 'json',
            'filename': '/var/log/app/django.log'
        }
    },
    'root': {
        'level': 'INFO',
        'handlers': ['console', 'file']
    },
    'loggers': {
        'django': {
            'level': 'INFO',
            'handlers': ['console', 'file'],
            'propagate': False
        },
        'myapp': {
            'level': 'DEBUG',
            'handlers': ['console', 'file'],
            'propagate': False
        }
    }
}

# Service-specific settings
MIDDLEWARE = [
    'myapp.middleware.TraceMiddleware',
    # ... other middleware
]

# http_client.py - HTTP client with trace propagation
import requests
from .middleware import get_trace_id

class TracedHttpClient:
    """HTTP client that propagates trace IDs"""
    
    @staticmethod
    def get(url, **kwargs):
        return TracedHttpClient._make_request('GET', url, **kwargs)
    
    @staticmethod
    def post(url, **kwargs):
        return TracedHttpClient._make_request('POST', url, **kwargs)
    
    @staticmethod
    def _make_request(method, url, **kwargs):
        # Add trace ID header
        headers = kwargs.get('headers', {})
        headers['X-Trace-ID'] = get_trace_id()
        kwargs['headers'] = headers
        
        # Log the request
        logger = ContextLogger(__name__)
        logger.info(f"Making {method} request to {url}", extra={
            'http_method': method,
            'url': url,
            'request_headers': headers
        })
        
        try:
            response = requests.request(method, url, **kwargs)
            
            # Log successful response
            logger.info(f"Received response from {url}", extra={
                'status_code': response.status_code,
                'response_headers': dict(response.headers)
            })
            
            return response
            
        except requests.RequestException as e:
            # Log error
            logger.error(f"Request to {url} failed", extra={
                'error': str(e),
                'error_type': type(e).__name__
            })
            raise