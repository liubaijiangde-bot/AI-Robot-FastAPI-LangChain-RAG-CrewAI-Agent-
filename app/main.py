# -*- coding: utf-8 -*-
"""FastAPI 入口：健康检查 / 知识导入 / 对话 / SSE 流式对话。
含请求日志中间件与统一异常兜底；chat 接口为异步实现（ainvoke / astream）。

版本: 2.0.0 - 新增 JWT 认证、多租户、多模型、插件系统、国际化等功能
"""
import asyncio
import json
import logging
import re
import tempfile
import time
import uuid
import hashlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse, RedirectResponse

# 原有导入
from app.agents.tools import CREW_TOOLS_READY
from app.config import settings
from app.rag.retriever import get_active_kb, get_kb, select_kb
from app.schemas import (ChatRequest, ChatResponse, DocumentIngestResponse,
                         DocumentUploadResponse, IngestResponse, SplitPreviewResponse,
                         SplitRequest, ChunkPreview, StatsResponse, KnowledgeBaseCreateRequest,
                         KnowledgeBaseUpdateRequest, KnowledgeBaseSelectRequest)
from app.rag.loader import parse_file
from app.services.chat import CHAT_PROMPT, chat, classify_intent
from app.services.ratelimit import limiter
from app.services.semantic_cache import semantic_cache
from app.services.tracing import traces
from app.services.knowledge_bases import catalog
from app.services.persistence import metadata
from app.services.auth import require_role, require_editor

# 新增：租户隔离中间件
from app.middleware.tenant import TenantMiddleware

# 新增：多模型管理
from app.services.model_manager import model_manager, init_model_manager_from_config

# 新增：国际化
from app.services.i18n import i18n

# 新增：插件系统
from app.plugins.base import plugin_manager

# 新增：结构化日志
from app.services.logging_config import setup_logging

# 新增：Prometheus 指标
from app.services.metrics import metrics_endpoint

# 新增：API 路由
from app.api.auth import router as auth_router
from app.api.export import router as export_router
from app.api.plugins import router as plugins_router
from app.api.batch import router as batch_router

# 新增：API 文档增强
from app.api_docs import API_DESCRIPTION, API_TAGS_METADATA

# 初始化结构化日志系统
setup_logging()

BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = BASE_DIR / "data" / "uploads"
logger = logging.getLogger("airobot.main")
jobs_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="rag-ingest")


def _document_path(document_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", document_id):
        raise HTTPException(status_code=404, detail="文档不存在")
    matches = list(UPLOAD_DIR.glob(f"{document_id}__*"))
    if not matches:
        raise HTTPException(status_code=404, detail="文档不存在")
    return matches[0]


def _original_name(path: Path) -> str:
    return path.name.split("__", 1)[1] if "__" in path.name else path.name


def _split_response(document_id: str, path: Path, req: SplitRequest, kb_obj=None):
    text = parse_file(path)
    docs = (kb_obj or get_active_kb()).split_text(path.name, text, req.strategy, req.chunk_size, req.chunk_overlap)
    chunks = [ChunkPreview(index=i, content=d.page_content, characters=len(d.page_content),
                           metadata=d.metadata) for i, d in enumerate(docs)]
    return text, docs, chunks


@asynccontextmanager
async def lifespan(_: FastAPI):
    """启动时初始化所有服务。"""
    logger.info("=" * 60)
    logger.info("AI Robot 服务启动中...")
    logger.info("=" * 60)

    # 初始化模型管理器
    try:
        init_model_manager_from_config(settings)
        logger.info("✓ 模型管理器已初始化")
    except Exception as exc:
        logger.warning("⚠ 模型管理器初始化失败: %s", exc)

    # 加载插件
    try:
        plugin_manager.discover_plugins()
        logger.info(f"✓ 已加载 {len(plugin_manager.plugins)} 个插件: {list(plugin_manager.plugins.keys())}")
    except Exception as exc:
        logger.warning("⚠ 插件加载失败: %s", exc)

    # 加载国际化语言包
    try:
        locales = i18n.get_available_locales()
        logger.info(f"✓ 已加载语言包: {list(locales.keys())}")
    except Exception as exc:
        logger.warning("⚠ 语言包加载失败: %s", exc)

    # 原有的知识库初始化
    select_kb(catalog.active_id)
    sample = BASE_DIR / "data" / "knowledge_base.md"
    if sample.exists() and get_active_kb().chunk_count == 0:
        try:
            get_active_kb().ingest_file(sample)
            logger.info("✓ 已导入示例知识库")
        except Exception as exc:
            logger.warning("⚠ 启动时导入示例知识库失败（请检查 AIROBOT_EMBEDDING_API_KEY）: %s", exc)

    logger.info("=" * 60)
    logger.info("✓ AI Robot 服务启动完成")
    logger.info("  - 聊天界面: http://localhost:8000/chat.html")
    logger.info("  - 管理后台: http://localhost:8000/admin.html")
    logger.info("  - API 文档: http://localhost:8000/docs")
    logger.info("  - 监控指标: http://localhost:8000/metrics")
    logger.info("=" * 60)

    yield

    logger.info("AI Robot 服务正在关闭...")


app = FastAPI(
    title="AI Robot 智能客服 API",
    description=API_DESCRIPTION,
    version="2.0.0",
    openapi_tags=API_TAGS_METADATA,
    lifespan=lifespan,
)

# 添加租户隔离中间件
app.add_middleware(TenantMiddleware)

# 设置开发模式（生产环境改为 False）
app.state.dev_mode = True

# 注册新的 API 路由
app.include_router(auth_router)
app.include_router(export_router)
app.include_router(plugins_router)
app.include_router(batch_router)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """请求日志 + 耗时统计（后续可接 OpenTelemetry / 指标埋点）。"""
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info("%s %s -> %s (%.1f ms)", request.method, request.url.path,
                response.status_code, elapsed_ms)
    response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.1f}"
    return response


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    """接口限流：滑动窗口（按 IP，60 秒），返回 JSON 429。"""
    if (settings.ratelimit_enabled and request.url.path.startswith("/api/v1")
            and request.url.path not in ("/api/v1/stats", "/api/v1/traces")):
        client_ip = request.client.host if request.client else "unknown"
        if not limiter.allow(client_ip):
            logger.warning("限流拦截: %s %s from %s", request.method, request.url.path, client_ip)
            traces.record({"message": f"{request.method} {request.url.path}",
                           "session_id": client_ip, "intent": "ratelimited",
                           "status": 429, "cache_checked": False, "total_ms": 0.0})
            return JSONResponse(status_code=429, content={"detail": "请求过于频繁，请稍后再试。"})
    return await call_next(request)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """统一异常兜底：非流式接口返回 JSON 500，避免堆栈泄露给客户端。"""
    logger.exception("未处理异常: %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "服务内部错误，请稍后重试。"})


# ==================== 新增：前端界面路由 ====================

@app.get("/")
def root():
    """重定向到聊天界面"""
    return RedirectResponse(url="/chat.html")


@app.get("/chat.html")
def chat_ui():
    """用户聊天界面"""
    try:
        html = (BASE_DIR / "app" / "static" / "chat.html").read_text(encoding="utf-8")
        return HTMLResponse(html)
    except FileNotFoundError:
        return HTMLResponse("<h1>聊天界面文件不存在</h1><p>请确保 app/static/chat.html 文件存在</p>", status_code=404)


@app.get("/admin.html")
def admin_ui():
    """管理后台"""
    try:
        html = (BASE_DIR / "app" / "static" / "admin.html").read_text(encoding="utf-8")
        return HTMLResponse(html)
    except FileNotFoundError:
        return HTMLResponse("<h1>管理后台文件不存在</h1><p>请确保 app/static/admin.html 文件存在</p>", status_code=404)


# ==================== 新增：Prometheus 指标端点 ====================

@app.get("/metrics")
def metrics():
    """Prometheus 指标端点"""
    return metrics_endpoint()


# ==================== 新增：会话管理端点 ====================

@app.get("/api/v1/sessions", tags=["会话"])
def list_sessions(user_id: str = None, _auth=Depends(require_role)):
    """列出会话"""
    from app.services.session_store import session_store
    sessions = session_store.list_sessions(user_id)
    return {"sessions": sessions, "total": len(sessions)}


@app.get("/api/v1/sessions/{session_id}/messages", tags=["会话"])
def get_session_messages(session_id: str, limit: int = 50, _auth=Depends(require_role)):
    """获取会话消息"""
    from app.services.session_store import session_store
    messages = session_store.get_messages(session_id, limit)
    return {"session_id": session_id, "messages": messages, "total": len(messages)}


@app.delete("/api/v1/sessions/{session_id}", tags=["会话"])
def delete_session(session_id: str, _auth=Depends(require_editor)):
    """删除会话"""
    from app.services.session_store import session_store
    session_store.delete_session(session_id)
    return {"deleted": True, "session_id": session_id}


@app.get("/api/v1/sessions/stats", tags=["会话"])
def session_stats(_auth=Depends(require_role)):
    """会话统计"""
    from app.services.session_store import session_store
    return session_store.get_session_stats()


# ==================== 原有路由 ====================

@app.get("/health")
def health():
    return {"status": "ok", "llm_model": settings.llm_model,
            "embedding_model": settings.embedding_model}


@app.get("/api/v1/stats", response_model=StatsResponse)
def stats():
    cache = semantic_cache.stats()
    rl = limiter.stats()
    return StatsResponse(
        total_chunks=get_active_kb().chunk_count,
        llm_model=settings.llm_model,
        embedding_model=settings.embedding_model,
        use_crew=settings.use_crew,
        crew_available=CREW_TOOLS_READY,
        hybrid_enabled=settings.hybrid_enabled,
        bm25_ready=get_active_kb().bm25_ready,
        rerank_enabled=settings.rerank_enabled,
        cache_enabled=settings.cache_enabled,
        cache_size=cache["size"],
        cache_hits=cache["hits"],
        cache_misses=cache["misses"],
        cache_threshold=cache["threshold"],
        ratelimit_enabled=settings.ratelimit_enabled,
        ratelimit_per_minute=rl["limit_per_minute"],
        ratelimit_blocked=rl["blocked"],
    )


@app.get("/api/v1/knowledge-bases")
def list_knowledge_bases(_auth=Depends(require_role)):
    return {"items": catalog.list(), "active_id": catalog.active_id}


@app.post("/api/v1/knowledge-bases")
def create_knowledge_base(req: KnowledgeBaseCreateRequest, _auth=Depends(require_editor)):
    if not req.name.strip():
        raise HTTPException(status_code=400, detail="知识库名称不能为空")
    try:
        return catalog.create(req.name.strip(), req.description.strip())
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/api/v1/knowledge-bases/{knowledge_base_id}")
def get_knowledge_base(knowledge_base_id: str, _auth=Depends(require_role)):
    item = catalog.get(knowledge_base_id)
    if not item:
        raise HTTPException(status_code=404, detail="知识库不存在")
    return item


@app.put("/api/v1/knowledge-bases/{knowledge_base_id}")
def update_knowledge_base(knowledge_base_id: str, req: KnowledgeBaseUpdateRequest, _auth=Depends(require_editor)):
    if not req.name.strip():
        raise HTTPException(status_code=400, detail="知识库名称不能为空")
    try:
        item = catalog.update(knowledge_base_id, req.name.strip(), req.description.strip())
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not item:
        raise HTTPException(status_code=404, detail="知识库不存在")
    return item


@app.delete("/api/v1/knowledge-bases/{knowledge_base_id}")
def delete_knowledge_base(knowledge_base_id: str, _auth=Depends(require_editor)):
    was_active = catalog.active_id == knowledge_base_id
    try:
        catalog.delete(knowledge_base_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    # 当前实现的向量索引是进程内索引，删除/切换后清空当前索引，避免串库。
    if was_active:
        get_active_kb().clear()
    for path in metadata.delete_documents_for_kb(knowledge_base_id):
        Path(path).unlink(missing_ok=True)
    return {"deleted": True, "active_id": catalog.active_id}


@app.post("/api/v1/knowledge-bases/select")
def select_knowledge_base(req: KnowledgeBaseSelectRequest, _auth=Depends(require_editor)):
    item = catalog.select(req.knowledge_base_id)
    if not item:
        raise HTTPException(status_code=404, detail="知识库不存在")
    select_kb(req.knowledge_base_id)
    return {"active_id": catalog.active_id, "knowledge_base": item}


@app.get("/dashboard")
def dashboard():
    """可视化控制台：功能导览 + 实时请求监控（页面轮询 /api/v1/stats 与 /api/v1/traces）。"""
    html = (BASE_DIR / "app" / "static" / "dashboard.html").read_text(encoding="utf-8")
    return HTMLResponse(html)


@app.get("/api/v1/traces")
def traces_api(limit: int = 50):
    """链路追踪：最近请求各阶段耗时 + 聚合统计（P95 / 缓存命中率 / 限流拦截数）。"""
    return {"entries": traces.recent(limit), "summary": traces.summary()}


@app.post("/api/v1/ingest", response_model=IngestResponse)
async def ingest(file: UploadFile = File(...)):
    if not settings.embedding_api_key:
        raise HTTPException(status_code=400, detail="未配置 AIROBOT_EMBEDDING_API_KEY，无法向量化入库")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in (".pdf", ".docx", ".md", ".txt", ".markdown"):
        raise HTTPException(status_code=400, detail="仅支持 pdf / docx / md / txt")
    content = await file.read()
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)
    try:
        chunks = get_active_kb().ingest_file(tmp_path)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"解析失败: {exc}") from exc
    finally:
        tmp_path.unlink(missing_ok=True)
    return IngestResponse(file_name=file.filename or "unknown",
                          chunks=chunks, total_chunks=get_active_kb().chunk_count)


@app.post("/api/v1/documents/upload", response_model=DocumentUploadResponse)
async def upload_document(file: UploadFile = File(...), _auth=Depends(require_editor)):
    """保存原始文档；切分和向量化由 preview/ingest 两步完成。"""
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in (".pdf", ".docx", ".md", ".txt", ".markdown"):
        raise HTTPException(status_code=400, detail="仅支持 pdf / docx / md / txt")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="不能上传空文件")
    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="文件不能超过 20MB")
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    document_id = uuid.uuid4().hex
    original_name = Path(file.filename or f"document{suffix}").name
    safe_name = re.sub(r"[^0-9A-Za-z._-]+", "_", original_name)[:120]
    path = UPLOAD_DIR / f"{document_id}__{safe_name}"
    path.write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()
    metadata.add_document({"id": document_id, "knowledge_base_id": catalog.active_id,
                           "file_name": _original_name(path), "path": str(path),
                           "file_size": len(content), "sha256": digest, "status": "uploaded",
                           "chunk_count": 0, "created_at": time.time(), "updated_at": time.time()})
    return DocumentUploadResponse(document_id=document_id, file_name=_original_name(path),
                                  file_size=len(content))


@app.post("/api/v1/documents/{document_id}/preview", response_model=SplitPreviewResponse)
async def preview_document(document_id: str, req: SplitRequest, _auth=Depends(require_role)):
    row = metadata.document(document_id)
    path = Path(row["path"]) if row else _document_path(document_id)
    try:
        _, docs, chunks = await asyncio.to_thread(_split_response, document_id, path, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"文档解析失败: {exc}") from exc
    return SplitPreviewResponse(document_id=document_id, file_name=_original_name(path),
                                strategy=req.strategy, chunk_size=req.chunk_size,
                                chunk_overlap=req.chunk_overlap, total_chunks=len(docs),
                                chunks=chunks[:100])


@app.post("/api/v1/documents/{document_id}/ingest")
async def ingest_document(document_id: str, req: SplitRequest, _auth=Depends(require_editor)):
    if not settings.embedding_api_key:
        raise HTTPException(status_code=400, detail="未配置 AIROBOT_EMBEDDING_API_KEY，无法向量化入库")
    row = metadata.document(document_id)
    if not row or row["knowledge_base_id"] != catalog.active_id:
        raise HTTPException(status_code=404, detail="文档不存在或不属于当前知识库")
    path = Path(row["path"])
    job_id = metadata.create_job(document_id, catalog.active_id)
    target_kb = get_kb(catalog.active_id)
    metadata.update_document(document_id, status="queued")
    def run():
        try:
            metadata.update_job(job_id, status="processing", progress=10)
            text, docs, chunks = _split_response(document_id, path, req, target_kb)
            metadata.update_job(job_id, progress=35)
            target_kb.ingest_text_with_strategy(_original_name(path), text, req.strategy, req.chunk_size, req.chunk_overlap)
            metadata.update_job(job_id, status="completed", progress=100, result={"chunks": len(docs)})
            metadata.update_document(document_id, status="indexed", chunk_count=len(docs))
        except Exception as exc:
            logger.exception("ingestion job failed: %s", job_id)
            metadata.update_job(job_id, status="failed", progress=100, error=str(exc))
            metadata.update_document(document_id, status="failed")
    jobs_executor.submit(run)
    return {"job_id": job_id, "status": "queued", "document_id": document_id,
            "message": "导入任务已创建，请通过 job_id 查询进度"}


@app.get("/api/v1/ingestion-jobs/{job_id}")
def ingestion_job(job_id: str, _auth=Depends(require_role)):
    job = metadata.job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="导入任务不存在")
    return job


@app.get("/api/v1/knowledge-bases/{knowledge_base_id}/documents")
def list_documents(knowledge_base_id: str, _auth=Depends(require_role)):
    if not catalog.get(knowledge_base_id):
        raise HTTPException(status_code=404, detail="知识库不存在")
    return {"items": metadata.list_documents(knowledge_base_id)}


@app.delete("/api/v1/documents/{document_id}")
def delete_document(document_id: str, _auth=Depends(require_editor)):
    row = metadata.document(document_id)
    if not row:
        raise HTTPException(status_code=404, detail="文档不存在")
    try:
        Path(row["path"]).unlink(missing_ok=True)
    finally:
        metadata.update_document(document_id, status="deleted")
    return {"deleted": True, "document_id": document_id}


@app.post("/api/v1/chat", response_model=ChatResponse)
async def chat_ep(req: ChatRequest):
    result = await chat(req.message, req.session_id)
    return ChatResponse(
        reply=result["reply"],
        intent=result.get("intent"),
        sources=result.get("sources", []),
        engine=result.get("engine", "langchain"),
        used_crew=result.get("used_crew", False),
        cache_hit=result.get("cache_hit", False),
    )


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@app.post("/api/v1/chat/stream")
async def chat_stream(req: ChatRequest):
    """SSE 流式对话：意图 -> (RAG/闲聊) 逐 token 输出；订单查询整段返回；带会话记忆。"""

    async def _error(message: str):
        yield _sse({"type": "token", "content": message})
        yield _sse({"type": "done"})

    if not settings.llm_api_key:
        return StreamingResponse(_error("未配置 AIROBOT_LLM_API_KEY，请复制 .env.example 为 .env。"),
                                 media_type="text/event-stream")

    from langchain_core.output_parsers import StrOutputParser

    from app.agents.tools import query_order
    from app.rag.retriever import RAG_PROMPT, build_llm
    from app.services.memory import memory

    async def gen():
        t_start = time.perf_counter()
        entry = {"message": req.message[:80], "session_id": req.session_id,
                 "status": 200, "engine": "sse"}
        try:
            yield _sse({"type": "stage", "stage": "rate_limit",
                        "msg": "限流检查通过，请求进入服务", "ms": 0.0, "ok": True})
            history = memory.get_messages(req.session_id)
            query_vec = None
            if settings.cache_enabled and settings.embedding_api_key and not history:
                t_cache = time.perf_counter()
                yield _sse({"type": "stage", "stage": "cache", "msg": "语义缓存查询中…", "ms": 0.0})
                query_vec = await asyncio.to_thread(get_active_kb().embed_query, req.message)
                cached = semantic_cache.get(query_vec, req.message)
                cache_ms = round((time.perf_counter() - t_cache) * 1000, 1)
                entry["cache_lookup_ms"] = cache_ms
                entry["cache_checked"] = True
                if cached is not None:
                    entry.update(cache_hit=True, intent=cached.get("intent"), tokens=1,
                                 total_ms=round((time.perf_counter() - t_start) * 1000, 1))
                    traces.record(entry)
                    yield _sse({"type": "stage", "stage": "cache", "msg": "语义缓存命中，直接返回",
                                "ms": cache_ms, "hit": True, "ok": True})
                    yield _sse({"type": "intent", "intent": cached.get("intent")})
                    yield _sse({"type": "token", "content": cached["reply"]})
                    yield _sse({"type": "stage", "stage": "write", "msg": "命中缓存，无需写入",
                                "ms": 0.0, "ok": True})
                    yield _sse({"type": "done", "cache_hit": True, "intent": cached.get("intent"),
                                "sources": cached.get("sources", []),
                                "total_ms": entry["total_ms"]})
                    return
                yield _sse({"type": "stage", "stage": "cache", "msg": "语义缓存未命中", "ms": cache_ms,
                            "hit": False, "ok": True})
            else:
                reason = "未开启" if not (settings.cache_enabled and settings.embedding_api_key) else "多轮会话，跳过缓存"
                yield _sse({"type": "stage", "stage": "cache", "msg": f"跳过语义缓存（{reason}）",
                            "ms": 0.0, "ok": True, "skipped": True})
            t_intent = time.perf_counter()
            intent = await classify_intent(req.message)
            intent_ms = round((time.perf_counter() - t_intent) * 1000, 1)
            entry["intent_ms"] = intent_ms
            entry["intent"] = intent
            yield _sse({"type": "intent", "intent": intent})
            yield _sse({"type": "stage", "stage": "intent", "msg": f"意图识别为 {intent}",
                        "intent": intent, "ms": intent_ms, "ok": True})

            if intent == "order":
                t_tool = time.perf_counter()
                reply = query_order(req.message)
                tool_ms = round((time.perf_counter() - t_tool) * 1000, 1)
                yield _sse({"type": "stage", "stage": "tool", "tool": "query_order",
                            "msg": "调用订单查询工具 query_order", "ms": tool_ms, "ok": True})
                yield _sse({"type": "token", "content": reply})
                yield _sse({"type": "done", "intent": intent,
                            "total_ms": round((time.perf_counter() - t_start) * 1000, 1)})
                memory.add(req.session_id, req.message, reply)
                entry.update(tokens=1, llm_ms=tool_ms,
                             total_ms=round((time.perf_counter() - t_start) * 1000, 1))
                traces.record(entry)
                return

            if intent == "knowledge" and get_active_kb().chunk_count > 0:
                t_retr = time.perf_counter()
                docs, detail = await asyncio.to_thread(get_active_kb().search_detailed, req.message)
                retr_ms = round((time.perf_counter() - t_retr) * 1000, 1)
                entry["retrieval_ms"] = retr_ms
                entry["retrieval_detail"] = detail
                sources = [f"{d.metadata.get('title', '')}#{d.metadata.get('chunk', 0)}" for d in docs]
                yield _sse({"type": "stage", "stage": "retrieval", "msg": "混合检索完成",
                            "ms": retr_ms, "detail": detail, "sources": sources, "ok": True})
                context = "\n\n".join(d.page_content for d in docs)
                chain = RAG_PROMPT | build_llm() | StrOutputParser()
                parts: list[str] = []
                t_gen = time.perf_counter()
                async for chunk in chain.astream({"context": context, "question": req.message, "history": history}):
                    if chunk:
                        if not parts:
                            entry["first_token_ms"] = round(
                                (time.perf_counter() - t_start) * 1000, 1)
                        parts.append(chunk)
                        yield _sse({"type": "token", "content": chunk})
                llm_ms = round((time.perf_counter() - t_gen) * 1000, 1)
                entry["llm_ms"] = llm_ms
                entry["tokens"] = len(parts)
                yield _sse({"type": "stage", "stage": "generate",
                            "msg": f"RAG 生成完成（{len(parts)} tokens）", "ms": llm_ms,
                            "tokens": len(parts), "ok": True})
                yield _sse({"type": "stage", "stage": "write",
                            "msg": "写入会话记忆与语义缓存", "ms": 0.0, "ok": True})
                yield _sse({"type": "done", "intent": intent, "sources": sources,
                            "total_ms": round((time.perf_counter() - t_start) * 1000, 1)})
                memory.add(req.session_id, req.message, "".join(parts))
                if query_vec is not None:
                    semantic_cache.put(query_vec, {
                        "reply": "".join(parts), "intent": "knowledge",
                        "sources": sources, "engine": "langchain"}, req.message)
                entry.update(sources=len(sources),
                             total_ms=round((time.perf_counter() - t_start) * 1000, 1))
                traces.record(entry)
                return

            chain = CHAT_PROMPT | build_llm() | StrOutputParser()
            parts = []
            t_gen = time.perf_counter()
            async for chunk in chain.astream({"message": req.message, "history": history}):
                if chunk:
                    if not parts:
                        entry["first_token_ms"] = round(
                            (time.perf_counter() - t_start) * 1000, 1)
                    parts.append(chunk)
                    yield _sse({"type": "token", "content": chunk})
            llm_ms = round((time.perf_counter() - t_gen) * 1000, 1)
            entry["llm_ms"] = llm_ms
            entry["tokens"] = len(parts)
            yield _sse({"type": "stage", "stage": "generate",
                        "msg": f"闲聊生成完成（{len(parts)} tokens）", "ms": llm_ms,
                        "tokens": len(parts), "ok": True})
            yield _sse({"type": "stage", "stage": "write",
                        "msg": "写入会话记忆与语义缓存", "ms": 0.0, "ok": True})
            yield _sse({"type": "done", "intent": intent,
                        "total_ms": round((time.perf_counter() - t_start) * 1000, 1)})
            memory.add(req.session_id, req.message, "".join(parts))
            if query_vec is not None:
                semantic_cache.put(query_vec, {
                    "reply": "".join(parts), "intent": "chat",
                    "sources": [], "engine": "langchain"}, req.message)
            entry.update(total_ms=round((time.perf_counter() - t_start) * 1000, 1))
            traces.record(entry)
        except Exception as exc:
            logger.exception("流式对话异常: %s", exc)
            entry.update(status=500,
                         total_ms=round((time.perf_counter() - t_start) * 1000, 1))
            traces.record(entry)
            yield _sse({"type": "stage", "stage": "error", "msg": f"处理失败：{exc}", "ok": False})
            yield _sse({"type": "token", "content": f"服务开小差了：{exc}"})
            yield _sse({"type": "done"})
    return StreamingResponse(gen(), media_type="text/event-stream")
