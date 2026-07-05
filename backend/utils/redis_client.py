import time
import uuid
import logging
import redis
from typing import Optional
from backend.config import settings

logger = logging.getLogger(__name__)

# Create a connection pool for Redis
try:
    redis_pool = redis.ConnectionPool.from_url(settings.REDIS_URL, decode_responses=True)
    redis_client = redis.Redis(connection_pool=redis_pool)
except Exception as e:
    logger.error(f"Failed to connect to Redis: {e}")
    redis_client = None

def get_redis():
    """Dependency helper to get the Redis client."""
    return redis_client

# Atomic Lua script for releasing a lock only if the token matches
RELEASE_LOCK_LUA = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
else
    return 0
end
"""

def acquire_lock(lock_name: str, acquire_timeout: float = 10.0, lock_timeout: float = 10.0) -> Optional[str]:
    """
    Acquire a distributed lock using SET NX.
    Returns the lock token (UUID string) if acquired, or None if timed out.
    """
    if not redis_client:
        return None
        
    token = str(uuid.uuid4())
    lock_key = f"lock:{lock_name}"
    end = time.time() + acquire_timeout
    
    while time.time() < end:
        # SET NX EX
        if redis_client.set(lock_key, token, ex=int(lock_timeout), nx=True):
            return token
        time.sleep(0.05)
    return None

def release_lock(lock_name: str, token: str) -> bool:
    """
    Release a distributed lock atomically using Lua.
    """
    if not redis_client or not token:
        return False
        
    lock_key = f"lock:{lock_name}"
    try:
        result = redis_client.eval(RELEASE_LOCK_LUA, 1, lock_key, token)
        return bool(result)
    except Exception as e:
        logger.error(f"Error releasing lock {lock_name}: {e}")
        return False

def check_rate_limit(key: str, limit: int, period: int) -> bool:
    """
    Sliding window rate limiter using Redis sorted sets.
    Returns True if allowed, False if limit exceeded.
    """
    if not redis_client:
        return True  # Fallback: allow if Redis is unavailable
        
    now = time.time()
    clear_before = now - period
    pipeline = redis_client.pipeline()
    
    # Remove elements older than the period window
    pipeline.zremrangebyscore(key, 0, clear_before)
    # Add current request timestamp
    pipeline.zadd(key, {str(now): now})
    # Get current window count
    pipeline.zcard(key)
    # Set TTL for the key
    pipeline.expire(key, period)
    
    _, _, count, _ = pipeline.execute()
    
    return count <= limit
