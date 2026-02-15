"""
配置管理模块
支持环境变量和 .env 文件
"""
import os
from pathlib import Path
from typing import Optional, List
from dataclasses import dataclass, field


def _load_dotenv():
    """加载 .env 文件（简单实现，不依赖 python-dotenv）"""
    env_file = Path(__file__).parent / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value


# 启动时加载 .env
_load_dotenv()


@dataclass
class Config:
    """应用配置"""
    
    # 天道账号配置
    account: str = ""
    password: str = ""
    
    # API 密钥验证
    api_keys: List[str] = field(default_factory=list)
    
    # 服务器配置
    host: str = "0.0.0.0"
    port: int = 8000
    
    # 会话配置
    session_prefix: str = "openai_proxy"
    max_sessions: int = 10
    
    # 日志配置
    log_level: str = "INFO"
    log_file: Optional[str] = None
    
    # 缓存配置（容器环境默认写 /tmp，避免权限问题）
    token_file: str = ".tiandao_token.json"
    session_file: str = ".tiandao_sessions.json"
    model_cache_file: str = ".tiandao_models.json"
    
    def __post_init__(self):
        """容器环境下自动将缓存文件放到 /tmp"""
        import platform
        if platform.system() == "Linux" and os.path.exists("/.dockerenv"):
            for attr in ("token_file", "session_file", "model_cache_file"):
                val = getattr(self, attr)
                if not os.path.isabs(val):
                    setattr(self, attr, f"/tmp/{val}")
    
    @classmethod
    def from_env(cls) -> "Config":
        """从环境变量加载配置"""
        api_keys_str = os.getenv("API_KEYS", "")
        api_keys = [k.strip() for k in api_keys_str.split(",") if k.strip()]
        
        return cls(
            account=os.getenv("TIANDAO_ACCOUNT", ""),
            password=os.getenv("TIANDAO_PASSWORD", ""),
            api_keys=api_keys,
            host=os.getenv("HOST", "0.0.0.0"),
            port=int(os.getenv("PORT", "8000")),
            session_prefix=os.getenv("SESSION_PREFIX", "openai_proxy"),
            max_sessions=int(os.getenv("MAX_SESSIONS", "10")),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            log_file=os.getenv("LOG_FILE"),
            token_file=os.getenv("TOKEN_FILE", ".tiandao_token.json"),
            session_file=os.getenv("SESSION_FILE", ".tiandao_sessions.json"),
            model_cache_file=os.getenv("MODEL_CACHE_FILE", ".tiandao_models.json"),
        )
    
    def validate(self) -> List[str]:
        """验证配置，返回错误列表"""
        errors = []
        if not self.account:
            errors.append("TIANDAO_ACCOUNT 未设置")
        if not self.password:
            errors.append("TIANDAO_PASSWORD 未设置")
        return errors


# 全局配置实例
config = Config.from_env()
