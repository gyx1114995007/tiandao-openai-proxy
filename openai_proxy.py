"""
OpenAI API 兼容中转服务器
将 OpenAI 格式的请求转换为天道 AI API 调用
"""
import json
import time
import uuid
import asyncio
from typing import Optional, List, Dict, Any, AsyncGenerator, Union
from contextlib import asynccontextmanager
import base64
import hashlib
import re

try:
    from fastapi import FastAPI, HTTPException, Request, Depends
    from fastapi.responses import StreamingResponse, JSONResponse
    from fastapi.middleware.cors import CORSMiddleware
    from pydantic import BaseModel, Field
    import uvicorn
    import httpx
except ImportError:
    print("请安装依赖: pip install fastapi uvicorn pydantic httpx")
    raise

from tiandao_api import TiandaoAPI, TiandaoAPIError, TemplateConfig, ModelInfo as TDModelInfo, ModelCacheManager
from logger import logger, request_logger, setup_logger
from config import config


# ==================== 辅助函数 ====================

def model_to_json(model: BaseModel) -> str:
    if hasattr(model, 'model_dump_json'):
        return model.model_dump_json()
    return model.json()


def model_to_dict(model: BaseModel) -> dict:
    if hasattr(model, 'model_dump'):
        return model.model_dump()
    return model.dict()


# ==================== 数据模型 ====================

class ImageUrl(BaseModel):
    url: str
    detail: Optional[str] = "auto"

class ContentPart(BaseModel):
    type: str
    text: Optional[str] = None
    image_url: Optional[ImageUrl] = None

class ChatMessage(BaseModel):
    role: str
    content: Union[str, List[ContentPart]]

class ChatCompletionRequest(BaseModel):
    model: str
    messages: List[ChatMessage]
    temperature: Optional[float] = 0.7
    top_p: Optional[float] = 1.0
    n: Optional[int] = 1
    stream: Optional[bool] = False
    stop: Optional[List[str]] = None
    max_tokens: Optional[int] = None
    presence_penalty: Optional[float] = 0
    frequency_penalty: Optional[float] = 0
    user: Optional[str] = None

class ChatCompletionChoice(BaseModel):
    index: int
    message: ChatMessage
    finish_reason: str

class ChatCompletionUsage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int

class ChatCompletionResponse(BaseModel):
    id: str
    object: str = "chat.completion"
    created: int
    model: str
    choices: List[ChatCompletionChoice]
    usage: ChatCompletionUsage

class ChatCompletionChunkChoice(BaseModel):
    index: int
    delta: Dict[str, Any]
    finish_reason: Optional[str] = None

class ChatCompletionChunk(BaseModel):
    id: str
    object: str = "chat.completion.chunk"
    created: int
    model: str
    choices: List[ChatCompletionChunkChoice]

class OpenAIErrorDetail(BaseModel):
    message: str
    type: str
    param: Optional[str] = None
    code: Optional[str] = None

class OpenAIErrorResponse(BaseModel):
    error: OpenAIErrorDetail


def create_error_response(
    message: str,
    error_type: str = "invalid_request_error",
    param: Optional[str] = None,
    code: Optional[str] = None,
    status_code: int = 400,
) -> JSONResponse:
    error_response = OpenAIErrorResponse(
        error=OpenAIErrorDetail(message=message, type=error_type, param=param, code=code)
    )
    return JSONResponse(status_code=status_code, content=json.loads(model_to_json(error_response)))


class ModelInfo(BaseModel):
    id: str
    object: str = "model"
    created: int = 1626777600
    owned_by: str = "tiandao"

class ModelList(BaseModel):
    object: str = "list"
    data: List[ModelInfo]


# ==================== 模型配置 ====================

DEFAULT_MODEL = "gpt-5-chat"

FALLBACK_MODELS = [
    "gpt-5-chat",
    "gpt-4o",
    "claude-sonnet-4-5-20250929",
    "gemini-2.5-flash",
    "deepseek-chat",
    "deepseek-reasoner",
    "grok-3",
    "kimi-k2",
]


# ==================== 会话池管理器 ====================

class SessionPool:
    """会话池管理器，支持并发请求和等待队列"""
    
    def __init__(self, prefix: str = "openai_proxy", max_sessions: int = 10, wait_timeout: float = 30.0):
        self.prefix = prefix
        self.max_sessions = max_sessions
        self.wait_timeout = wait_timeout
        self._sessions: Dict[int, Dict[str, Any]] = {}
        self._lock = asyncio.Lock()
        self._initialized = False
        self._wait_event = asyncio.Event()
        self._waiting_count = 0
    
    async def initialize(self, api: 'TiandaoAPI'):
        if self._initialized:
            return
        async with self._lock:
            if self._initialized:
                return
            sessions = await api.get_sessions()
            pattern = re.compile(rf'^{re.escape(self.prefix)}-(\d{{1,4}})-\d{{8}}$')
            for s in sessions:
                match = pattern.match(s.name)
                if match:
                    self._sessions[s.id] = {
                        "model": s.model,
                        "in_use": False,
                        "name": s.name,
                        "number": int(match.group(1)),
                    }
            self._initialized = True
            logger.info(f"✓ 会话池初始化完成，已加载 {len(self._sessions)} 个会话")
    
    async def _ensure_session_config(self, api: 'TiandaoAPI', session_id: int, model: str, force_model: bool = False):
        """校验并修正会话配置，确保 context_count=0, temperature=0, prompt 为空"""
        sessions = await api.get_sessions()
        for s in sessions:
            if s.id == session_id:
                needs_update = False
                if force_model and s.model != model:
                    s.model = model
                    needs_update = True
                if s.context_count != 0:
                    s.context_count = 0
                    needs_update = True
                if s.temperature != 0:
                    s.temperature = 0
                    needs_update = True
                if s.prompt and s.prompt.strip():
                    s.prompt = ""
                    needs_update = True
                if needs_update:
                    await api.update_session(s)
                    logger.info(f"🔧 修正会话配置: id={session_id} model={model}")
                return
        logger.warning(f"⚠ 会话 {session_id} 在上游未找到，跳过配置校验")

    async def acquire(self, api: 'TiandaoAPI', model: str) -> int:
        start_time = time.time()
        while True:
            async with self._lock:
                # 1. 优先查找空闲且模型匹配的会话
                for sid, info in self._sessions.items():
                    if not info["in_use"] and info["model"] == model:
                        info["in_use"] = True
                        logger.debug(f"🔄 复用会话: id={sid} model={model}")
                        # 复用时也校验配置是否被平台篡改
                        await self._ensure_session_config(api, sid, model)
                        return sid
                
                # 2. 查找空闲但模型不匹配的会话，更新模型+配置
                for sid, info in self._sessions.items():
                    if not info["in_use"]:
                        try:
                            await self._ensure_session_config(api, sid, model, force_model=True)
                            info["model"] = model
                            info["in_use"] = True
                            logger.debug(f"🔄 更新会话模型+配置: id={sid} model={model}")
                            return sid
                        except Exception as e:
                            logger.warning(f"更新会话失败: {e}")
                        break
                
                # 3. 创建新会话
                if len(self._sessions) < self.max_sessions:
                    session = await self._create_new_session(api, model)
                    logger.info(f"✓ 创建新会话: id={session.id} name={session.name} model={model}")
                    return session.id
            
            # 4. 等待空闲会话
            elapsed = time.time() - start_time
            if elapsed >= self.wait_timeout:
                raise TimeoutError(f"等待会话超时 ({self.wait_timeout}s)，所有 {self.max_sessions} 个会话都在使用中")
            
            self._waiting_count += 1
            self._wait_event.clear()
            logger.debug(f"⏳ 等待空闲会话... (等待队列: {self._waiting_count})")
            try:
                remaining = self.wait_timeout - elapsed
                await asyncio.wait_for(self._wait_event.wait(), timeout=remaining)
            except asyncio.TimeoutError:
                self._waiting_count -= 1
                raise TimeoutError(f"等待会话超时 ({self.wait_timeout}s)，所有 {self.max_sessions} 个会话都在使用中")
            finally:
                self._waiting_count -= 1
    
    async def _create_new_session(self, api: 'TiandaoAPI', model: str):
        from datetime import datetime
        max_num = 0
        for info in self._sessions.values():
            if info.get("number", 0) > max_num:
                max_num = info["number"]
        next_num = max_num + 1
        date_str = datetime.now().strftime('%Y%m%d')
        session_name = f"{self.prefix}-{next_num}-{date_str}"
        
        session = await api.create_session(model=model)
        session.name = session_name
        session.context_count = 0   # 不限制上下文
        session.temperature = 0     # 随机性为0
        session.prompt = ""         # 清空平台注入的合规提示词
        session = await api.update_session(session)
        
        self._sessions[session.id] = {
            "model": model,
            "in_use": True,
            "name": session_name,
            "number": next_num,
        }
        return session
    
    def release(self, session_id: int):
        if session_id in self._sessions:
            self._sessions[session_id]["in_use"] = False
            if self._waiting_count > 0:
                self._wait_event.set()
            logger.debug(f"🔄 释放会话: id={session_id}")
    
    def get_status(self) -> Dict[str, Any]:
        total = len(self._sessions)
        in_use = sum(1 for info in self._sessions.values() if info["in_use"])
        return {
            "total": total,
            "in_use": in_use,
            "available": total - in_use,
            "max_sessions": self.max_sessions,
            "waiting": self._waiting_count,
            "sessions": [
                {"id": sid, "name": info["name"], "model": info["model"], "in_use": info["in_use"]}
                for sid, info in self._sessions.items()
            ]
        }


# ==================== 代理服务器 ====================

class OpenAIProxy:
    """OpenAI API 兼容代理服务器"""
    
    def __init__(self, account: str, password: str, api_keys: Optional[List[str]] = None,
                 session_prefix: str = "openai_proxy", max_sessions: int = 10):
        self.account = account
        self.password = password
        self.api_keys = set(api_keys) if api_keys else None
        self._api: Optional[TiandaoAPI] = None
        self._session_pool = SessionPool(prefix=session_prefix, max_sessions=max_sessions)
        self._template_config: Optional[TemplateConfig] = None
        self._lock = asyncio.Lock()

    async def get_api(self) -> TiandaoAPI:
        if self._api is None:
            self._api = TiandaoAPI()
            await self._api.ensure_login(self.account, self.password)
        return self._api
    
    async def get_available_models(self, use_cache: bool = True) -> List[TDModelInfo]:
        api = await self.get_api()
        return await api.get_available_models(use_cache=use_cache)

    async def sync_models(self) -> tuple:
        api = await self.get_api()
        return await api.get_models_with_sync()

    def _parse_model_name(self, model: str) -> str:
        match = re.match(r'^(.+?)\[.+\]$', model)
        return match.group(1) if match else model
    
    async def acquire_session(self, model: str) -> int:
        if not model:
            model = DEFAULT_MODEL
        else:
            model = self._parse_model_name(model)
        api = await self.get_api()
        await self._session_pool.initialize(api)
        return await self._session_pool.acquire(api, model)
    
    def release_session(self, session_id: int):
        self._session_pool.release(session_id)
    
    def get_session_pool_status(self) -> Dict[str, Any]:
        return self._session_pool.get_status()

    def verify_api_key(self, api_key: Optional[str]) -> bool:
        if self.api_keys is None:
            return True
        if api_key is None:
            return False
        if api_key.startswith("Bearer "):
            api_key = api_key[7:]
        return api_key in self.api_keys
    
    async def _fetch_image_as_base64(self, url: str) -> Optional[Dict[str, str]]:
        if url.startswith("data:"):
            try:
                header, data = url.split(",", 1)
                mime_match = header.split(";")[0].split(":")[1] if ":" in header else "image/jpeg"
                ext = mime_match.split("/")[1] if "/" in mime_match else "jpg"
                ext = ext.replace("jpeg", "jpg")
                file_hash = hashlib.md5(data[:100].encode()).hexdigest()[:16].upper()
                return {"name": f"{file_hash}.{ext}", "data": url}
            except Exception:
                return None
        if url.startswith(("http://", "https://")):
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    resp = await client.get(url)
                    resp.raise_for_status()
                    ct = resp.headers.get("content-type", "image/jpeg")
                    mime = ct.split(";")[0].strip()
                    ext = mime.split("/")[1] if "/" in mime else "jpg"
                    ext = ext.replace("jpeg", "jpg")
                    b64 = base64.b64encode(resp.content).decode("utf-8")
                    fh = hashlib.md5(resp.content[:100]).hexdigest()[:16].upper()
                    return {"name": f"{fh}.{ext}", "data": f"data:{mime};base64,{b64}"}
            except Exception:
                return None
        return None
    
    def _extract_content_text(self, content: Union[str, List[ContentPart]]) -> str:
        if isinstance(content, str):
            return content
        return " ".join(p.text for p in content if p.type == "text" and p.text)
    
    async def _extract_images(self, content: Union[str, List[ContentPart]]) -> List[Dict[str, str]]:
        if isinstance(content, str):
            return []
        images = []
        for part in content:
            if part.type == "image_url" and part.image_url:
                img = await self._fetch_image_as_base64(part.image_url.url)
                if img:
                    images.append(img)
        return images
    
    async def build_prompt_and_files(self, messages: List[ChatMessage]) -> tuple:
        parts = []
        all_files = []
        for msg in messages:
            text = self._extract_content_text(msg.content)
            if msg.role == "system":
                parts.append(f"[System]: {text}")
            elif msg.role == "user":
                parts.append(f"[User]: {text}")
                all_files.extend(await self._extract_images(msg.content))
            elif msg.role == "assistant":
                parts.append(f"[Assistant]: {text}")
        return "\n\n".join(parts), all_files

    async def chat_completion(self, request: ChatCompletionRequest) -> ChatCompletionResponse:
        api = await self.get_api()
        session_id = await self.acquire_session(request.model)
        try:
            prompt, files = await self.build_prompt_and_files(request.messages)
            response_text = await api.chat_sync(session_id, prompt, files=files or None)
            cid = f"chatcmpl-{uuid.uuid4().hex[:24]}"
            return ChatCompletionResponse(
                id=cid, created=int(time.time()), model=request.model,
                choices=[ChatCompletionChoice(
                    index=0, message=ChatMessage(role="assistant", content=response_text), finish_reason="stop",
                )],
                usage=ChatCompletionUsage(
                    prompt_tokens=len(prompt) // 4,
                    completion_tokens=len(response_text) // 4,
                    total_tokens=(len(prompt) + len(response_text)) // 4,
                ),
            )
        finally:
            self.release_session(session_id)
    
    async def chat_completion_stream(self, request: ChatCompletionRequest) -> AsyncGenerator[str, None]:
        """假流式：先完整获取上游响应，再逐块模拟 SSE 输出，避免断流截断"""
        api = await self.get_api()
        session_id = await self.acquire_session(request.model)
        try:
            prompt, files = await self.build_prompt_and_files(request.messages)
            cid = f"chatcmpl-{uuid.uuid4().hex[:24]}"
            created = int(time.time())
            
            # 第一步：完整获取上游响应
            try:
                full_text = await api.chat_sync(session_id, prompt, files=files or None)
            except TiandaoAPIError as e:
                err = {"error": {"message": e.message, "type": "upstream_error", "code": e.code}}
                yield f"data: {json.dumps(err, ensure_ascii=False)}\n\n"
                yield "data: [DONE]\n\n"
                return
            
            # 第二步：发送角色信息
            chunk = ChatCompletionChunk(
                id=cid, created=created, model=request.model,
                choices=[ChatCompletionChunkChoice(index=0, delta={"role": "assistant"})],
            )
            yield f"data: {model_to_json(chunk)}\n\n"
            
            # 第三步：逐块模拟流式输出（每块约 4-6 个字符）
            chunk_size = 5
            for i in range(0, len(full_text), chunk_size):
                text_piece = full_text[i:i + chunk_size]
                chunk = ChatCompletionChunk(
                    id=cid, created=created, model=request.model,
                    choices=[ChatCompletionChunkChoice(index=0, delta={"content": text_piece})],
                )
                yield f"data: {model_to_json(chunk)}\n\n"
                await asyncio.sleep(0.02)  # 模拟打字效果
            
            # 第四步：发送结束标记
            chunk = ChatCompletionChunk(
                id=cid, created=created, model=request.model,
                choices=[ChatCompletionChunkChoice(index=0, delta={}, finish_reason="stop")],
            )
            yield f"data: {model_to_json(chunk)}\n\n"
            yield "data: [DONE]\n\n"
        finally:
            self.release_session(session_id)
    
    async def close(self):
        if self._api:
            await self._api.close()
            self._api = None


# ==================== FastAPI 应用 ====================

def create_app(account: str, password: str, api_keys: Optional[List[str]] = None,
               session_prefix: str = "openai_proxy", max_sessions: int = 10) -> FastAPI:
    proxy = OpenAIProxy(account=account, password=password, api_keys=api_keys,
                        session_prefix=session_prefix, max_sessions=max_sessions)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            all_models, added_models, removed_models = await proxy.sync_models()
            logger.info(f"✓ 已加载 {len(all_models)} 个模型")
            if added_models:
                logger.info(f"✨ 发现 {len(added_models)} 个新模型:")
                for m in added_models:
                    logger.info(f"   + {m.value} [{m.attr.integral}]")
            if removed_models:
                logger.warning(f"🗑️ 移除 {len(removed_models)} 个失效模型:")
                for m in removed_models:
                    logger.warning(f"   - {m.value}")
        except Exception as e:
            logger.error(f"⚠ 模型同步失败: {e}")
        yield
        logger.info("🛑 服务器关闭中...")
        await proxy.close()

    app = FastAPI(title="OpenAI API Proxy", description="OpenAI 兼容的 API 代理服务器，后端使用天道 AI",
                  version="1.0.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"])

    async def verify_key(request: Request):
        if proxy.api_keys is not None:
            auth = request.headers.get("Authorization")
            if not proxy.verify_api_key(auth):
                raise HTTPException(status_code=401, detail="Invalid API key")

    @app.get("/")
    async def root():
        return {"message": "OpenAI API Proxy Server (Tiandao)", "status": "running"}

    @app.get("/v1/models", response_model=ModelList)
    async def list_models(_=Depends(verify_key)):
        try:
            td_models = await proxy.get_available_models(use_cache=True)
            models = [ModelInfo(id=f"{m.value}[{m.attr.integral}]") for m in td_models]
            return ModelList(data=models)
        except Exception:
            models = [ModelInfo(id=f"{m}[未知]") for m in FALLBACK_MODELS]
            return ModelList(data=models)

    @app.get("/v1/models/{model_id:path}", response_model=ModelInfo)
    async def get_model(model_id: str, _=Depends(verify_key)):
        return ModelInfo(id=model_id)

    @app.post("/v1/models/refresh")
    async def refresh_models(_=Depends(verify_key)):
        try:
            all_models, new_models, removed = await proxy.sync_models()
            return {"success": True, "total": len(all_models), "new_count": len(new_models),
                    "new_models": [{"label": m.label, "value": m.value, "integral": m.attr.integral} for m in new_models]}
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"刷新失败: {str(e)}")

    @app.post("/v1/chat/completions")
    async def chat_completions(request: ChatCompletionRequest, raw_request: Request, _=Depends(verify_key)):
        start_time = time.time()
        client_ip = raw_request.client.host if raw_request.client else None
        request_logger.log_request(method="POST", path="/v1/chat/completions",
                                   model=request.model, stream=request.stream or False, client_ip=client_ip)
        try:
            if request.stream:
                return StreamingResponse(proxy.chat_completion_stream(request), media_type="text/event-stream")
            else:
                response = await proxy.chat_completion(request)
                duration_ms = (time.time() - start_time) * 1000
                request_logger.log_response(status_code=200, duration_ms=duration_ms,
                                            tokens=response.usage.total_tokens if response.usage else None)
                return response
        except TimeoutError as e:
            duration_ms = (time.time() - start_time) * 1000
            request_logger.log_response(status_code=503, duration_ms=duration_ms, error=str(e))
            return create_error_response(message=str(e), error_type="server_error",
                                         code="session_pool_exhausted", status_code=503)
        except TiandaoAPIError as e:
            duration_ms = (time.time() - start_time) * 1000
            request_logger.log_response(status_code=502, duration_ms=duration_ms, error=e.message)
            return create_error_response(message=f"上游服务错误: {e.message}", error_type="upstream_error",
                                         code=str(e.code), status_code=502)
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            request_logger.log_response(status_code=500, duration_ms=duration_ms, error=str(e))
            logger.exception(f"未处理的异常: {e}")
            return create_error_response(message=f"内部错误: {str(e)}", error_type="internal_error", status_code=500)

    # 兼容旧版接口（无 /v1 前缀）
    @app.post("/chat/completions")
    async def chat_completions_compat(request: ChatCompletionRequest, raw_request: Request, _=Depends(verify_key)):
        return await chat_completions(request, raw_request, _)

    @app.get("/models")
    async def list_models_compat(_=Depends(verify_key)):
        return await list_models(_)

    @app.get("/models/{model_id}")
    async def get_model_compat(model_id: str, _=Depends(verify_key)):
        return await get_model(model_id, _)

    @app.post("/models/refresh")
    async def refresh_models_compat(_=Depends(verify_key)):
        return await refresh_models(_)

    @app.get("/v1/sessions/status")
    async def get_session_status(_=Depends(verify_key)):
        return proxy.get_session_pool_status()

    @app.get("/sessions/status")
    async def get_session_status_compat(_=Depends(verify_key)):
        return await get_session_status(_)

    return app


# ==================== 运行服务器 ====================

def run_server(account: Optional[str] = None, password: Optional[str] = None,
               host: Optional[str] = None, port: Optional[int] = None,
               api_keys: Optional[List[str]] = None, session_prefix: Optional[str] = None,
               max_sessions: Optional[int] = None, log_level: Optional[str] = None,
               log_file: Optional[str] = None):
    final_account = account or config.account
    final_password = password or config.password
    final_host = host or config.host
    final_port = port or config.port
    final_api_keys = api_keys if api_keys is not None else (config.api_keys if config.api_keys else None)
    final_session_prefix = session_prefix or config.session_prefix
    final_max_sessions = max_sessions or config.max_sessions
    final_log_level = log_level or config.log_level
    final_log_file = log_file or config.log_file

    if not final_account or not final_password:
        logger.error("❌ 配置错误: TIANDAO_ACCOUNT 和 TIANDAO_PASSWORD 必须设置")
        logger.error("   请创建 .env 文件或设置环境变量")
        return

    setup_logger("openai_proxy", final_log_level, final_log_file)

    app = create_app(account=final_account, password=final_password, api_keys=final_api_keys,
                      session_prefix=final_session_prefix, max_sessions=final_max_sessions)

    logger.info("=" * 60)
    logger.info("🚀 OpenAI API 兼容代理服务器 (天道 AI)")
    logger.info("=" * 60)
    logger.info(f"📍 服务地址: http://{final_host}:{final_port}")
    logger.info(f"📍 API 端点: http://{final_host}:{final_port}/v1/chat/completions")
    logger.info(f"🔐 API 密钥验证: {'启用' if final_api_keys else '禁用'}")
    logger.info(f"📊 最大并发会话: {final_max_sessions}")
    logger.info(f"📝 日志级别: {final_log_level}")
    logger.info("=" * 60)

    uvicorn.run(app, host=final_host, port=final_port, log_level="warning")
