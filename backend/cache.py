"""
Redis 缓存管理
支持 TTL、模式匹配清理、装饰器缓存
"""
import os
import json
import hashlib
from datetime import timedelta
from typing import Any, Optional, Callable
from functools import wraps

try:
    from redis import Redis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    print("Warning: redis not installed, caching disabled")


# 缓存 TTL 常量（秒）
TTL_FUND_LIST = 86400  # 1 天
TTL_NAV_HISTORY = 3600  # 1 小时
TTL_REALTIME = 300  # 5 分钟
TTL_ANALYSIS = 1800  # 30 分钟


class RedisCacheManager:
    """Redis 缓存管理器"""
    
    def __init__(self, redis_url: str = None):
        self.redis_url = redis_url or os.environ.get(
            "REDIS_URL", 
            "redis://localhost:6379/0"
        )
        self.redis = None
        self._connect()
    
    def _connect(self):
        """连接 Redis"""
        if not REDIS_AVAILABLE:
            return
        
        try:
            self.redis = Redis.from_url(self.redis_url, decode_responses=True)
            self.redis.ping()
        except Exception as e:
            print(f"Redis 连接失败: {e}")
            self.redis = None
    
    def get(self, key: str) -> Optional[Any]:
        """获取缓存"""
        if not self.redis:
            return None
        
        try:
            val = self.redis.get(key)
            return json.loads(val) if val else None
        except Exception:
            return None
    
    def set(self, key: str, value: Any, ttl: int = 3600):
        """设置缓存"""
        if not self.redis:
            return
        
        try:
            self.redis.setex(
                key,
                ttl,
                json.dumps(value, ensure_ascii=False, default=str)
            )
        except Exception:
            pass
    
    def delete(self, key: str):
        """删除缓存"""
        if not self.redis:
            return
        
        try:
            self.redis.delete(key)
        except Exception:
            pass
    
    def clear_pattern(self, pattern: str):
        """清理匹配模式的所有键"""
        if not self.redis:
            return
        
        try:
            keys = self.redis.keys(pattern)
            if keys:
                self.redis.delete(*keys)
        except Exception:
            pass
    
    def exists(self, key: str) -> bool:
        """检查键是否存在"""
        if not self.redis:
            return False
        
        try:
            return self.redis.exists(key) > 0
        except Exception:
            return False


# 全局缓存实例
cache_manager = RedisCacheManager()


def cached(ttl: int = 3600, key_prefix: str = ""):
    """缓存装饰器"""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            # 生成缓存键
            cache_key = f"{key_prefix or func.__name__}:{hashlib.md5(str((args, kwargs)).encode()).hexdigest()}"
            
            # 尝试从缓存获取
            cached_val = cache_manager.get(cache_key)
            if cached_val is not None:
                return cached_val
            
            # 执行函数
            result = func(*args, **kwargs)
            
            # 存入缓存
            cache_manager.set(cache_key, result, ttl)
            
            return result
        
        return wrapper
    
    return decorator


# 向后兼容
def get(key: str) -> Optional[Any]:
    return cache_manager.get(key)


def set(key: str, value: Any, ttl: int = 3600):
    cache_manager.set(key, value, ttl)
