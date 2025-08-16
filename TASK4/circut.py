import time
import logging
from enum import Enum
from datetime import datetime, timedelta
from typing import Dict, Optional
from django.core.cache import cache
from django.conf import settings

logger = logging.getLogger(__name__)

class CircuitState(Enum):
    CLOSED = "closed"     # Normal operation
    OPEN = "open"         # Circuit is open, blocking requests
    HALF_OPEN = "half_open"  # Testing if service is back

class CircuitBreakerConfig:
    """Configuration for circuit breaker"""
    def __init__(self, 
                 failure_threshold: int = 3,
                 timeout_window: int = 60,  # seconds
                 recovery_timeout: int = 120,  # seconds
                 success_threshold: int = 2):  # for half-open state
        self.failure_threshold = failure_threshold
        self.timeout_window = timeout_window
        self.recovery_timeout = recovery_timeout
        self.success_threshold = success_threshold

class CircuitBreakerStats:
    """Statistics for circuit breaker"""
    def __init__(self, domain: str):
        self.domain = domain
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time = None
        self.state = CircuitState.CLOSED
        self.last_state_change = datetime.now()
        self.total_requests = 0
        self.blocked_requests = 0

class CircuitBreaker:
    """Circuit breaker implementation"""
    
    def __init__(self, domain: str, config: CircuitBreakerConfig = None):
        self.domain = domain
        self.config = config or CircuitBreakerConfig()
        self.cache_key_prefix = f"circuit_breaker:{domain}"
        
    def _get_cache_key(self, suffix: str) -> str:
        return f"{self.cache_key_prefix}:{suffix}"
    
    def _get_stats(self) -> CircuitBreakerStats:
        """Get current stats from cache"""
        stats_key = self._get_cache_key("stats")
        cached_stats = cache.get(stats_key)
        
        if cached_stats:
            return cached_stats
        
        # Create new stats if not found
        stats = CircuitBreakerStats(self.domain)
        cache.set(stats_key, stats, timeout=3600)  # Cache for 1 hour
        return stats
    
    def _save_stats(self, stats: CircuitBreakerStats):
        """Save stats to cache"""
        stats_key = self._get_cache_key("stats")
        cache.set(stats_key, stats, timeout=3600)
    
    def _should_attempt_reset(self, stats: CircuitBreakerStats) -> bool:
        """Check if we should attempt to reset from OPEN to HALF_OPEN"""
        if stats.state != CircuitState.OPEN:
            return False
        
        time_since_last_failure = datetime.now() - stats.last_state_change
        return time_since_last_failure.total_seconds() >= self.config.recovery_timeout
    
    def _record_failure_window(self):
        """Record failure in sliding window"""
        window_key = self._get_cache_key("failures")
        current_time = int(time.time())
        
        # Get existing failures in window
        failures = cache.get(window_key, [])
        
        # Remove old failures outside window
        window_start = current_time - self.config.timeout_window
        failures = [f for f in failures if f >= window_start]
        
        # Add current failure
        failures.append(current_time)
        
        # Save back to cache
        cache.set(window_key, failures, timeout=self.config.timeout_window + 60)
        
        return len(failures)
    
    def _get_failure_count_in_window(self) -> int:
        """Get number of failures in current window"""
        window_key = self._get_cache_key("failures")
        current_time = int(time.time())
        window_start = current_time - self.config.timeout_window
        
        failures = cache.get(window_key, [])
        recent_failures = [f for f in failures if f >= window_start]
        
        # Clean up old failures
        cache.set(window_key, recent_failures, timeout=self.config.timeout_window + 60)
        
        return len(recent_failures)
    
    def can_proceed(self) -> bool:
        """Check if request can proceed through circuit breaker"""
        stats = self._get_stats()
        stats.total_requests += 1
        
        if stats.state == CircuitState.CLOSED:
            # Normal operation - allow request
            self._save_stats(stats)
            return True
        
        elif stats.state == CircuitState.OPEN:
            # Check if we should attempt reset
            if self._should_attempt_reset(stats):
                stats.state = CircuitState.HALF_OPEN
                stats.success_count = 0
                stats.last_state_change = datetime.now()
                
                logger.info(f"Circuit breaker for {self.domain} moved to HALF_OPEN state")
                self._save_stats(stats)
                return True
            else:
                # Still open - block request
                stats.blocked_requests += 1
                self._save_stats(stats)
                return False
        
        elif stats.state == CircuitState.HALF_OPEN:
            # Allow limited requests to test if service recovered
            self._save_stats(stats)
            return True
    
    def record_success(self):
        """Record successful request"""
        stats = self._get_stats()
        
        if stats.state == CircuitState.HALF_OPEN:
            stats.success_count += 1
            
            # Check if we have enough successes to close circuit
            if stats.success_count >= self.config.success_threshold:
                stats.state = CircuitState.CLOSED
                stats.failure_count = 0
                stats.success_count = 0
                stats.last_state_change = datetime.now()
                
                # Clear failure window
                window_key = self._get_cache_key("failures")
                cache.delete(window_key)
                
                logger.info(f"Circuit breaker for {self.domain} CLOSED - service recovered")
        
        self._save_stats(stats)
    
    def record_failure(self):
        """Record failed request"""
        stats = self._get_stats()
        failure_count_in_window = self._record_failure_window()
        
        if stats.state == CircuitState.CLOSED:
            # Check if we should open circuit
            if failure_count_in_window >= self.config.failure_threshold:
                stats.state = CircuitState.OPEN
                stats.last_state_change = datetime.now()
                stats.last_failure_time = datetime.now()
                
                logger.warning(
                    f"Circuit breaker for {self.domain} OPENED - "
                    f"failure threshold ({self.config.failure_threshold}) exceeded"
                )
        
        elif stats.state == CircuitState.HALF_OPEN:
            # Failure during half-open - go back to open
            stats.state = CircuitState.OPEN
            stats.success_count = 0
            stats.last_state_change = datetime.now()
            stats.last_failure_time = datetime.now()
            
            logger.warning(f"Circuit breaker for {self.domain} back to OPEN - test request failed")
        
        self._save_stats(stats)
    
    def get_state(self) -> CircuitState:
        """Get current circuit state"""
        stats = self._get_stats()
        return stats.state
    
    def get_stats_summary(self) -> dict:
        """Get stats summary for monitoring"""
        stats = self._get_stats()
        failure_count = self._get_failure_count_in_window()
        
        return {
            'domain': self.domain,
            'state': stats.state.value,
            'total_requests': stats.total_requests,
            'blocked_requests': stats.blocked_requests,
            'failures_in_window': failure_count,
            'last_state_change': stats.last_state_change.isoformat(),
            'last_failure_time': stats.last_failure_time.isoformat() if stats.last_failure_time else None
        }