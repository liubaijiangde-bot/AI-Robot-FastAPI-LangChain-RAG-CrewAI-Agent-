# -*- coding: utf-8 -*-
"""全局配置：全部从环境变量 / .env 读取，密钥不落盘。"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    try:
        load_dotenv(Path(__file__).resolve().parent.parent / ".env", encoding="utf-8-sig")
    except TypeError:
        load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except Exception:
    pass


def _env(key: str, default: str = "") -> str:
    val = os.getenv(key)
    return (val if val is not None else default).strip()


class Settings:
    # 大模型（OpenAI 兼容协议）
    llm_base_url: str = _env("AIROBOT_LLM_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
    llm_api_key: str = _env("AIROBOT_LLM_API_KEY")
    llm_model: str = _env("AIROBOT_LLM_MODEL", "qwen-plus")
    # Embedding
    embedding_base_url: str = _env("AIROBOT_EMBEDDING_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
    embedding_api_key: str = _env("AIROBOT_EMBEDDING_API_KEY")
    embedding_model: str = _env("AIROBOT_EMBEDDING_MODEL", "text-embedding-v4")
    # 智能体
    use_crew: bool = _env("AIROBOT_USE_CREW", "true").lower() == "true"
    # RAG
    top_k: int = int(_env("AIROBOT_TOP_K", "5"))
    chunk_size: int = int(_env("AIROBOT_CHUNK_SIZE", "400"))
    chunk_overlap: int = int(_env("AIROBOT_CHUNK_OVERLAP", "80"))
    # 会话记忆
    memory_max_turns: int = int(_env("AIROBOT_MEMORY_MAX_TURNS", "20"))
    memory_retrieve_turns: int = int(_env("AIROBOT_MEMORY_RETRIEVE_TURNS", "6"))
    # 检索工程（混合检索 + 重排）
    hybrid_enabled: bool = _env("AIROBOT_HYBRID_ENABLED", "true").lower() == "true"
    hybrid_vector_top_k: int = int(_env("AIROBOT_HYBRID_VECTOR_TOP_K", "15"))
    hybrid_bm25_top_k: int = int(_env("AIROBOT_HYBRID_BM25_TOP_K", "15"))
    hybrid_fusion_top_k: int = int(_env("AIROBOT_HYBRID_FUSION_TOP_K", "10"))
    rerank_enabled: bool = _env("AIROBOT_RERANK_ENABLED", "true").lower() == "true"
    rerank_model: str = _env("AIROBOT_RERANK_MODEL", "BAAI/bge-reranker-base")
    # 向量库后端：inmemory（默认，零依赖）| milvus（持久化 ANN，需 langchain-milvus + 运行中的 Milvus）
    vector_store: str = _env("AIROBOT_VECTOR_STORE", "inmemory").lower()
    milvus_uri: str = _env("AIROBOT_MILVUS_URI", "http://localhost:19530")
    milvus_token: str = _env("AIROBOT_MILVUS_TOKEN")
    milvus_collection: str = _env("AIROBOT_MILVUS_COLLECTION", "airobot_kb")
    # 启动时清空 Milvus 集合再重建（与内存库"重启即初始"语义一致，避免重复导入；需要持久化时置 false）
    milvus_reset_on_start: bool = _env("AIROBOT_MILVUS_RESET_ON_START", "true").lower() == "true"
    # 稳定性工程（重试 / 限流 / 语义缓存）
    retry_attempts: int = int(_env("AIROBOT_RETRY_ATTEMPTS", "3"))
    retry_max_wait: float = float(_env("AIROBOT_RETRY_MAX_WAIT", "8"))
    ratelimit_enabled: bool = _env("AIROBOT_RATELIMIT_ENABLED", "true").lower() == "true"
    ratelimit_per_minute: int = int(_env("AIROBOT_RATELIMIT_PER_MINUTE", "30"))
    cache_enabled: bool = _env("AIROBOT_CACHE_ENABLED", "true").lower() == "true"
    cache_threshold: float = float(_env("AIROBOT_CACHE_THRESHOLD", "0.75"))
    cache_lexical_threshold: float = float(_env("AIROBOT_CACHE_LEXICAL_THRESHOLD", "0.5"))
    cache_max_entries: int = int(_env("AIROBOT_CACHE_MAX_ENTRIES", "1000"))
    admin_api_key: str = _env("AIROBOT_ADMIN_API_KEY")
    editor_api_key: str = _env("AIROBOT_EDITOR_API_KEY")
    viewer_api_key: str = _env("AIROBOT_VIEWER_API_KEY")
    jwt_secret_key: str = _env("AIROBOT_JWT_SECRET_KEY")
    jwt_access_token_expire_minutes: int = int(_env("AIROBOT_JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
    jwt_refresh_token_expire_days: int = int(_env("AIROBOT_JWT_REFRESH_TOKEN_EXPIRE_DAYS", "7"))
    # 运行模式与安全配置
    dev_mode: bool = _env("AIROBOT_DEV_MODE", "true").lower() == "true"
    cors_origins: str = _env("AIROBOT_CORS_ORIGINS", "*")
    batch_import_root: str = _env("AIROBOT_BATCH_IMPORT_ROOT", "")
    # 会话内存缓存防泄漏配置
    memory_ttl_seconds: int = int(_env("AIROBOT_MEMORY_TTL_SECONDS", "3600"))
    memory_max_sessions: int = int(_env("AIROBOT_MEMORY_MAX_SESSIONS", "1000"))
    # 多轮 Query 改写（指代消解）
    query_rewrite_enabled: bool = _env("AIROBOT_QUERY_REWRITE_ENABLED", "true").lower() == "true"
    # P2：编排模式（router | native | crew）、安全护栏、Redis 分布式状态、Langfuse 可观测性
    agent_mode: str = _env("AIROBOT_AGENT_MODE", "router").lower()
    guardrails_enabled: bool = _env("AIROBOT_GUARDRAILS_ENABLED", "true").lower() == "true"
    redis_url: str = _env("AIROBOT_REDIS_URL", "")
    session_backend: str = _env("AIROBOT_SESSION_BACKEND", "sqlite").lower()
    langfuse_public_key: str = _env("AIROBOT_LANGFUSE_PUBLIC_KEY", "")
    langfuse_secret_key: str = _env("AIROBOT_LANGFUSE_SECRET_KEY", "")
    langfuse_host: str = _env("AIROBOT_LANGFUSE_HOST", "https://cloud.langfuse.com")


settings = Settings()

