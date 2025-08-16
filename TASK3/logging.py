import logging
import json
import uuid
from datetime import datetime
import socket
import os

class JSONFormatter(logging.Formatter):
    """Custom JSON formatter for structured logging"""
    
    def __init__(self, service_name):
        super().__init__()
        self.service_name = service_name
        self.hostname = socket.gethostname()
    
    def format(self, record):
        # Get trace ID from thread local storage or create new one
        trace_id = getattr(record, 'trace_id', str(uuid.uuid4()))
        
        log_entry = {
            'timestamp': datetime.utcfromtimestamp(record.created).isoformat() + 'Z',
            'service_name': self.service_name,
            'hostname': self.hostname,
            'level': record.levelname,
            'logger_name': record.name,
            'message': record.getMessage(),
            'trace_id': trace_id,
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno,
        }
        
        # Add optional fields if present
        if hasattr(record, 'user_id'):
            log_entry['user_id'] = record.user_id
        
        if hasattr(record, 'tenant_id'):
            log_entry['tenant_id'] = record.tenant_id
        
        if hasattr(record, 'request_id'):
            log_entry['request_id'] = record.request_id
        
        # Add exception info if present
        if record.exc_info:
            log_entry['exception'] = self.formatException(record.exc_info)
        
        # Add extra fields
        if hasattr(record, 'extra_data'):
            log_entry['extra'] = record.extra_data
        
        return json.dumps(log_entry, ensure_ascii=False)

def setup_logging(service_name, log_level='INFO', log_file=None):
    """Setup structured logging for a service"""
    
    # Create logger
    logger = logging.getLogger()
    logger.setLevel(getattr(logging, log_level.upper()))
    
    # Remove existing handlers
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)
    
    # Console handler with JSON formatting
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(JSONFormatter(service_name))
    logger.addHandler(console_handler)
    
    # File handler if specified
    if log_file:
        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(JSONFormatter(service_name))
        logger.addHandler(file_handler)
    
    return logger
