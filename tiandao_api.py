"""
天道 AI API 模块
基于 httpx 实现的异步 API 客户端
"""
import httpx
from typing import Optional, List, Dict, Any, AsyncGenerator, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
import json
import base64
import time


@dataclass
class Session:
    """会话数据模型"""
    id: int
    name: str
    model: str
    max_token: int = 0
    context_count: int = 10
    temperature: float = 0.7
    presence_penalty: float = 0
    frequency_penalty: float = 0
    prompt: str = ""
    plugins: List[str] = field(default_factory=list)
    mcp: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "Session":
        return cls(
            id=data["id"],
            name=data.get("name", "新对话"),
            model=data.get("model", ""),
            max_token=data.get("maxToken", 0),
            context_count=data.get("contextCount", 10),
            temperature=data.get("temperature", 0.7),
            presence_penalty=data.get("presencePenalty", 0),
            frequency_penalty=data.get("frequencyPenalty", 0),
            prompt=data.get("prompt", ""),
            plugins=data.get("plugins") or [],
            mcp=data.get("mcp") or [],
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "model": self.model,
            "maxToken": self.max_token,
            "contextCount": self.context_count,
            "temperature": self.temperature,
            "presencePenalty": self.presence_penalty,
            "frequencyPenalty": self.frequency_penalty,
            "prompt": self.prompt,
            "plugins": self.plugins,
            "mcp": self.mcp,
        }


@dataclass
class UserInfo:
    """用户信息数据模型"""
    token: str
    email: str
    phone: str
    role: str
    register_time: str

    @classmethod
    def from_dict(cls, data: dict) -> "UserInfo":
        return cls(
            token=data["token"],
            email=data.get("email", ""),
            phone=data.get("phone", ""),
            role=data.get("role", "user"),
            register_time=data.get("registerTime", ""),
        )


class TiandaoAPIError(Exception):
    """API 错误异常"""
    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message
        super().__init__(f"API Error [{code}]: {message}")


@dataclass
class ModelAttr:
    """模型属性"""
    icon: str
    integral: str
    multimodal: bool

    @classmethod
    def from_dict(cls, data: dict) -> "ModelAttr":
        return cls(
            icon=data.get("icon", ""),
            integral=data.get("integral", "1积分"),
            multimodal=data.get("multimodal", False),
        )


@dataclass
class ModelInfo:
    """模型信息"""
    label: str
    value: str
    attr: ModelAttr

    @classmethod
    def from_dict(cls, data: dict) -> "ModelInfo":
        return cls(
            label=data.get("label", ""),
            value=data.get("value", ""),
            attr=ModelAttr.from_dict(data.get("attr", {})),
        )


@dataclass
class TemplateConfig:
    """模板配置"""
    def_model: str
    max_file_count: int
    max_file_size: int
    models: List[ModelInfo]

    @classmethod
    def from_dict(cls, data: dict) -> "TemplateConfig":
        return cls(
            def_model=data.get("defModel", ""),
            max_file_count=data.get("mFileCount", 5),
            max_file_size=data.get("mFileSize", 10),
            models=[ModelInfo.from_dict(m) for m in data.get("models", [])],
        )


class TokenManager:
    """Token 管理器"""
    
    DEFAULT_TOKEN_FILE = ".tiandao_token.json"
    
    def __init__(self, token_file: Optional[str] = None):
        self.token_file = Path(token_file or self.DEFAULT_TOKEN_FILE)
        self._cache: Optional[Dict] = None
    
    def _decode_jwt_exp(self, token: str) -> Optional[int]:
        try:
            parts = token.split(".")
            if len(parts) != 3:
                return None
            payload = parts[1]
            padding = 4 - len(payload) % 4
            if padding != 4:
                payload += "=" * padding
            decoded = base64.urlsafe_b64decode(payload)
            data = json.loads(decoded)
            return data.get("exp")
        except Exception:
            return None
    
    def is_token_valid(self, token: str, margin_seconds: int = 300) -> bool:
        exp = self._decode_jwt_exp(token)
        if exp is None:
            return False
        return time.time() < (exp - margin_seconds)
    
    def save(self, account: str, token: str, user_info: dict):
        data = {
            "account": account,
            "token": token,
            "user_info": user_info,
            "saved_at": time.time(),
        }
        self.token_file.write_text(json.dumps(data, ensure_ascii=False, indent=2))
        self._cache = data
    
    def load(self, account: Optional[str] = None) -> Optional[Dict]:
        if self._cache:
            data = self._cache
        elif self.token_file.exists():
            try:
                data = json.loads(self.token_file.read_text())
                self._cache = data
            except Exception:
                return None
        else:
            return None
        if account and data.get("account") != account:
            return None
        token = data.get("token")
        if token and self.is_token_valid(token):
            return data
        return None

    def clear(self):
        if self.token_file.exists():
            self.token_file.unlink()
        self._cache = None


class ModelCacheManager:
    """模型缓存管理器"""
    
    DEFAULT_CACHE_FILE = ".tiandao_models.json"
    
    def __init__(self, cache_file: Optional[str] = None):
        self.cache_file = Path(cache_file or self.DEFAULT_CACHE_FILE)
        self._cache: Optional[Dict] = None
    
    def save(self, models: List[ModelInfo]):
        data = {
            "models": [{"label": m.label, "value": m.value, "attr": {"icon": m.attr.icon, "integral": m.attr.integral, "multimodal": m.attr.multimodal}} for m in models],
            "saved_at": time.time(),
            "count": len(models),
        }
        self.cache_file.write_text(json.dumps(data, ensure_ascii=False, indent=2))
        self._cache = data
    
    def load(self) -> Optional[List[ModelInfo]]:
        if self._cache:
            data = self._cache
        elif self.cache_file.exists():
            try:
                data = json.loads(self.cache_file.read_text())
                self._cache = data
            except Exception:
                return None
        else:
            return None
        try:
            return [ModelInfo.from_dict(m) for m in data.get("models", [])]
        except Exception:
            return None
    
    def sync_models(self, cloud_models: List[ModelInfo]) -> Tuple[List[ModelInfo], List[ModelInfo], List[ModelInfo]]:
        cached = self.load() or []
        cached_map = {m.value: m for m in cached}
        cloud_map = {m.value: m for m in cloud_models}
        added = [m for m in cloud_models if m.value not in cached_map]
        removed = [m for m in cached if m.value not in cloud_map]
        if cloud_models:
            self.save(cloud_models)
        return cloud_models, added, removed
    
    def clear(self):
        if self.cache_file.exists():
            self.cache_file.unlink()
        self._cache = None


class SessionManager:
    """会话管理器"""
    
    DEFAULT_SESSION_FILE = ".tiandao_sessions.json"
    
    def __init__(self, session_file: Optional[str] = None):
        self.session_file = Path(session_file or self.DEFAULT_SESSION_FILE)
        self._cache: Optional[Dict] = None
    
    def _load_data(self) -> Dict:
        if self._cache is not None:
            return self._cache
        if self.session_file.exists():
            try:
                self._cache = json.loads(self.session_file.read_text())
            except Exception:
                self._cache = {"sessions": {}}
        else:
            self._cache = {"sessions": {}}
        return self._cache
    
    def _save_data(self):
        if self._cache is not None:
            self.session_file.write_text(json.dumps(self._cache, ensure_ascii=False, indent=2))
    
    def get_session_id(self, name: str, model: Optional[str] = None) -> Optional[int]:
        data = self._load_data()
        info = data["sessions"].get(name)
        if info is None:
            return None
        if model and info.get("model") != model:
            return None
        return info.get("id")
    
    def save_session(self, name: str, session_id: int, model: str, **extra):
        data = self._load_data()
        data["sessions"][name] = {"id": session_id, "model": model, "saved_at": time.time(), **extra}
        self._save_data()
    
    def remove_session(self, name: str):
        data = self._load_data()
        if name in data["sessions"]:
            del data["sessions"][name]
            self._save_data()
    
    def list_sessions(self) -> Dict[str, Dict]:
        return self._load_data()["sessions"].copy()
    
    def clear(self):
        if self.session_file.exists():
            self.session_file.unlink()
        self._cache = None


class TiandaoAPI:
    """天道 AI API 客户端"""
    
    BASE_URL = "https://ai.ysfem.cn/api"
    APP_VERSION = "2.16.0"

    def __init__(
        self,
        token: Optional[str] = None,
        token_file: Optional[str] = None,
        session_file: Optional[str] = None,
        model_cache_file: Optional[str] = None,
        auto_save_token: bool = True,
        auto_save_session: bool = True,
    ):
        self._token = token
        self._client: Optional[httpx.AsyncClient] = None
        self._token_manager = TokenManager(token_file)
        self._session_manager = SessionManager(session_file)
        self._model_cache = ModelCacheManager(model_cache_file)
        self._auto_save_token = auto_save_token
        self._auto_save_session = auto_save_session
        self._account: Optional[str] = None
    
    @property
    def token(self) -> Optional[str]:
        return self._token
    
    @property
    def _headers(self) -> Dict[str, str]:
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "X-APP-VERSION": self.APP_VERSION,
        }
        if self._token:
            headers["Authorization"] = self._token
        return headers
    
    async def __aenter__(self) -> "TiandaoAPI":
        self._client = httpx.AsyncClient(timeout=30.0)
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._client:
            await self._client.aclose()
            self._client = None
    
    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=30.0)
        return self._client
    
    async def close(self):
        if self._client:
            await self._client.aclose()
            self._client = None
    
    def _check_response(self, data: dict) -> Any:
        if data.get("code") != 0:
            raise TiandaoAPIError(data.get("code", -1), data.get("msg", "Unknown error"))
        return data.get("data")
    
    def load_token(self, account: Optional[str] = None) -> bool:
        data = self._token_manager.load(account)
        if data:
            self._token = data["token"]
            self._account = data.get("account")
            return True
        return False
    
    def clear_token(self):
        self._token_manager.clear()
        self._token = None
    
    # ==================== 用户相关 API ====================
    
    async def login(self, account: str, password: str) -> UserInfo:
        """用户登录"""
        payload = {
            "account": account,
            "password": password,
            "code": "",
            "captcha": "",
            "invite": "",
            "agreement": True,
            "captchaId": "",
        }
        client = self._get_client()
        response = await client.post(
            f"{self.BASE_URL}/user/login",
            json=payload,
            headers=self._headers,
        )
        response.raise_for_status()
        data = self._check_response(response.json())
        user_info = UserInfo.from_dict(data)
        self._token = user_info.token
        self._account = account
        
        if self._auto_save_token:
            self._token_manager.save(account, user_info.token, {
                "email": user_info.email,
                "phone": user_info.phone,
                "role": user_info.role,
                "register_time": user_info.register_time,
            })
        return user_info
    
    async def ensure_login(self, account: str, password: str) -> bool:
        """确保已登录（优先使用缓存 token）"""
        if self.load_token(account):
            return True
        await self.login(account, password)
        return False
    
    # ==================== 配置相关 API ====================
    
    async def get_template_config(self) -> TemplateConfig:
        """获取模板配置（包含可用模型列表）"""
        client = self._get_client()
        response = await client.get(
            f"{self.BASE_URL}/chat/tmpl",
            headers=self._headers,
        )
        response.raise_for_status()
        data = self._check_response(response.json())
        return TemplateConfig.from_dict(data)

    async def get_available_models(self, use_cache: bool = True) -> List[ModelInfo]:
        if use_cache:
            cached = self._model_cache.load()
            if cached:
                return cached
        config = await self.get_template_config()
        models = config.models
        if models:
            self._model_cache.save(models)
        return models

    async def get_models_with_sync(self) -> Tuple[List[ModelInfo], List[ModelInfo], List[ModelInfo]]:
        config = await self.get_template_config()
        return self._model_cache.sync_models(config.models)
    
    def get_cached_models(self) -> Optional[List[ModelInfo]]:
        return self._model_cache.load()
    
    def clear_model_cache(self):
        self._model_cache.clear()
    
    # ==================== 会话相关 API ====================
    
    async def get_sessions(self) -> List[Session]:
        """获取会话列表（天道 API 分页返回，这里获取全部）"""
        all_sessions = []
        page = 1
        client = self._get_client()
        
        while True:
            response = await client.get(
                f"{self.BASE_URL}/chat/session",
                params={"page": page},
                headers=self._headers,
            )
            response.raise_for_status()
            data = self._check_response(response.json())
            
            # 天道 API 分页格式: {page, size, total, pages, records}
            if isinstance(data, dict) and "records" in data:
                records = data.get("records", [])
                pages = data.get("pages", 1)
                all_sessions.extend([Session.from_dict(s) for s in records])
                if page >= pages:
                    break
                page += 1
            elif isinstance(data, list):
                all_sessions = [Session.from_dict(s) for s in data]
                break
            else:
                break
        
        return all_sessions
    
    async def create_session(
        self,
        model: str = "gpt-5-chat",
        plugins: Optional[List[str]] = None,
        mcp: Optional[List[str]] = None,
    ) -> Session:
        """创建新会话"""
        payload = {
            "model": model,
            "plugins": plugins or [],
            "mcp": mcp or [],
        }
        client = self._get_client()
        response = await client.post(
            f"{self.BASE_URL}/chat/session",
            json=payload,
            headers=self._headers,
        )
        response.raise_for_status()
        data = self._check_response(response.json())
        return Session.from_dict(data)
    
    async def update_session(self, session: Session) -> Session:
        """更新会话配置"""
        client = self._get_client()
        response = await client.put(
            f"{self.BASE_URL}/chat/session/{session.id}",
            json=session.to_dict(),
            headers=self._headers,
        )
        response.raise_for_status()
        data = self._check_response(response.json())
        return Session.from_dict(data)
    
    async def delete_session(self, session_id: int) -> bool:
        """删除单个会话"""
        client = self._get_client()
        response = await client.delete(
            f"{self.BASE_URL}/chat/session/{session_id}",
            headers=self._headers,
        )
        response.raise_for_status()
        self._check_response(response.json())
        return True
    
    async def delete_sessions_batch(self, session_ids: List[int]) -> bool:
        """批量删除会话"""
        params = [("ids[]", str(sid)) for sid in session_ids]
        client = self._get_client()
        response = await client.delete(
            f"{self.BASE_URL}/chat/session/batch",
            params=params,
            headers=self._headers,
        )
        response.raise_for_status()
        self._check_response(response.json())
        return True
    
    def save_session_alias(self, name: str, session: Session):
        self._session_manager.save_session(name, session.id, session.model)
    
    def get_saved_sessions(self) -> Dict[str, Dict]:
        return self._session_manager.list_sessions()
    
    def remove_saved_session(self, name: str):
        self._session_manager.remove_session(name)
    
    def clear_saved_sessions(self):
        self._session_manager.clear()
    
    # ==================== 聊天相关 API ====================
    
    async def chat(
        self,
        session_id: int,
        text: str,
        files: Optional[List[Dict[str, str]]] = None,
        timeout: float = 120.0,
    ) -> AsyncGenerator[str, None]:
        """
        发送聊天消息（流式响应）
        
        Args:
            session_id: 会话 ID
            text: 消息内容
            files: 文件列表，每个文件为 {"name": "文件名", "data": "data:mime;base64,..."}
            timeout: 请求超时时间（秒）
        
        Yields:
            str: 流式响应的文本片段
        """
        payload = {
            "text": text,
            "sessionId": session_id,
            "files": files or [],
        }
        
        headers = self._headers.copy()
        headers["Accept"] = "text/event-stream"
        
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=10.0)) as stream_client:
            async with stream_client.stream(
                "POST",
                f"{self.BASE_URL}/chat/completions",
                json=payload,
                headers=headers,
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    data = None
                    if line.startswith("data:"):
                        data = line[5:].strip()
                    elif line.startswith("data{"):
                        data = line[4:].strip()
                    
                    if data and data != "[DONE]":
                        try:
                            parsed = json.loads(data)
                            # 检查错误
                            if parsed.get("err") or parsed.get("code", 0) != 0:
                                error_msg = parsed.get("err") or parsed.get("msg") or "Unknown error"
                                error_code = parsed.get("code", -1)
                                yield f"\n\n⚠️ **请求失败**\n\n错误代码: {error_code}\n\n错误信息: {error_msg}"
                                return
                            # type="string" 是文本片段
                            if parsed.get("type") == "string":
                                content = parsed.get("data", "")
                                if content:
                                    yield content
                            elif "content" in parsed:
                                content = parsed.get("content", "")
                                if content:
                                    yield content
                            elif "text" in parsed:
                                content = parsed.get("text", "")
                                if content:
                                    yield content
                        except json.JSONDecodeError:
                            if data:
                                yield data

    async def chat_sync(
        self,
        session_id: int,
        text: str,
        files: Optional[List[Dict[str, str]]] = None,
    ) -> str:
        """发送聊天消息（同步获取完整响应）"""
        result = []
        async for chunk in self.chat(session_id, text, files):
            result.append(chunk)
        return "".join(result)
