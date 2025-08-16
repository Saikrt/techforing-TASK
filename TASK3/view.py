from django.http import JsonResponse
from django.contrib.auth import authenticate, login
from .logging_config import ContextLogger

logger = ContextLogger(__name__)

def login_view(request):
    logger.info("Login attempt started", extra={
        'endpoint': 'login',
        'ip_address': request.META.get('REMOTE_ADDR')
    })
    
    username = request.POST.get('username')
    password = request.POST.get('password')
    
    user = authenticate(request, username=username, password=password)
    
    if user:
        login(request, user)
        logger.info("Login successful", extra={
            'user_id': user.id,
            'username': username
        })
        return JsonResponse({'status': 'success'})
    else:
        logger.warning("Login failed", extra={
            'username': username,
            'reason': 'invalid_credentials'
        })
        return JsonResponse({'status': 'error', 'message': 'Invalid credentials'})
