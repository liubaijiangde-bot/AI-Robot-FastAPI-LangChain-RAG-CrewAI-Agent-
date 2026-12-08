# -*- coding: utf-8 -*-
"""P0 & P1 改进回归与集成测试：
覆盖租户中间件、路径遍历防护、API Key 鉴权、语义缓存隔离与失效、
BM25 多文档对齐与文档删除同步、限流僵尸 key 清理、SQLite 会话/用户持久化、Query 改写。
"""
import asyncio
import time
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from langchain_core.embeddings import Embeddings
from langchain_core.messages import AIMessage, HumanMessage

from app.config import settings
from app.main import app
from app.rag.retriever import KnowledgeBase
from app.services.auth_jwt import AuthService
from app.services.chat import rewrite_query
from app.services.memory import MemoryStore
from app.services.ratelimit import SlidingWindowLimiter
from app.services.semantic_cache import SemanticCache
from app.services.session_store import SessionStore


class _FakeEmbeddings(Embeddings):
    """确定性离线向量，便于测试向量库增删检。"""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        # 根据关键词生成区分度明显的 4 维向量
        return [
            float("退货" in text or "运费" in text),
            float("发货" in text or "物流" in text),
            float("优惠" in text or "折扣" in text),
            0.1,
        ]


def test_tenant_middleware_enforces_auth_when_dev_mode_false():
    """dev_mode=False 时，公开接口放行，受保护接口无/错令牌返回 401 JSON（不再被 '/' 放行或报 500）。"""
    client = TestClient(app, raise_server_exceptions=False)
    orig_dev = app.state.dev_mode
    try:
        app.state.dev_mode = False
        # 公开端点放行
        assert client.get("/health").status_code == 200
        # 受保护端点缺少令牌 -> 401
        resp = client.get("/api/v1/stats")
        assert resp.status_code == 401
        assert "缺少认证令牌" in resp.json()["detail"]
        # 无效令牌 -> 401
        resp_bad = client.get("/api/v1/stats", headers={"Authorization": "Bearer invalid.token.here"})
        assert resp_bad.status_code == 401
        assert "无效或过期的令牌" in resp_bad.json()["detail"]
    finally:
        app.state.dev_mode = orig_dev


def test_batch_import_blocks_path_traversal():
    """批量导入接口拒绝白名单根目录外的路径遍历。"""
    client = TestClient(app)
    resp = client.post(
        "/api/v1/batch/import-directory",
        json={"kb_id": "default", "directory": "../../", "recursive": False},
    )
    assert resp.status_code == 403
    assert "禁止访问" in resp.json()["detail"]


def test_sensitive_endpoints_require_api_key_when_configured():
    """配置 API Key 后，batch / plugins / export / ingest 均需鉴权。"""
    client = TestClient(app)
    orig_editor = settings.editor_api_key
    orig_viewer = settings.viewer_api_key
    try:
        settings.editor_api_key = "test-editor-key"
        settings.viewer_api_key = "test-viewer-key"

        assert client.get("/api/v1/plugins/").status_code == 401
        assert client.get("/api/v1/plugins/", headers={"X-API-Key": "test-viewer-key"}).status_code == 200

        assert client.post("/api/v1/plugins/execute", json={"name": "weather", "parameters": {}}).status_code == 401
        assert client.get("/api/v1/export/sessions").status_code == 401
        assert client.get("/api/v1/export/sessions", headers={"X-API-Key": "test-viewer-key"}).status_code == 200
        assert client.post(
            "/api/v1/batch/import-directory",
            json={"kb_id": "default", "directory": "."},
        ).status_code == 401
    finally:
        settings.editor_api_key = orig_editor
        settings.viewer_api_key = orig_viewer


def test_admin_documents_and_select_contract():
    """管理后台依赖的 /api/v1/documents 与 /api/v1/knowledge-bases/select 契约可用。"""
    client = TestClient(app)
    r_kbs = client.get("/api/v1/knowledge-bases")
    assert r_kbs.status_code == 200
    active_id = r_kbs.json()["active_id"]

    r_docs = client.get("/api/v1/documents")
    assert r_docs.status_code == 200
    body = r_docs.json()
    assert "items" in body and body["knowledge_base_id"] == active_id

    r_sel = client.post("/api/v1/knowledge-bases/select", json={"knowledge_base_id": active_id})
    assert r_sel.status_code == 200
    assert r_sel.json()["active_id"] == active_id


def test_semantic_cache_kb_isolation_and_invalidation():
    """语义缓存按 kb_id 隔离，且 invalidate(kb_id) 仅清理目标知识库。"""
    cache = SemanticCache(threshold=0.75, lexical_threshold=0.5)
    vec = [1.0, 0.0, 0.0]
    cache.put(vec, {"reply": "A库退货规则"}, "退货怎么申请", kb_id="kb_a")
    cache.put(vec, {"reply": "B库退货规则"}, "退货怎么申请", kb_id="kb_b")

    assert cache.get(vec, "退货怎么申请", kb_id="kb_a")["reply"] == "A库退货规则"
    assert cache.get(vec, "退货怎么申请", kb_id="kb_b")["reply"] == "B库退货规则"
    assert cache.get(vec, "退货怎么申请", kb_id="kb_c") is None

    removed = cache.invalidate("kb_a")
    assert removed == 1
    assert cache.get(vec, "退货怎么申请", kb_id="kb_a") is None
    assert cache.get(vec, "退货怎么申请", kb_id="kb_b")["reply"] == "B库退货规则"


def test_kb_multi_document_bm25_alignment_and_delete():
    """多次导入后 BM25 索引与文档列表保持对齐；删除文档后向量库和 BM25 同步移除。"""
    with patch("app.rag.retriever.build_embeddings", return_value=_FakeEmbeddings()):
        kb = KnowledgeBase(kb_id="test_kb")
        n1 = kb.ingest_text_with_strategy("doc1.txt", "七天无理由退货，运费由卖家承担。", document_id="doc-1")
        n2 = kb.ingest_text_with_strategy("doc2.txt", "顺丰速运发货后通常三天送达。", document_id="doc-2")
        n3 = kb.ingest_text_with_strategy("doc3.txt", "会员专享折扣与平台优惠券规则。", document_id="doc-3")
        assert n1 == 1 and n2 == 1 and n3 == 1 and kb.chunk_count == 3

        # 确认多篇文档都能被 BM25 正确召回（修复覆盖 bug）
        bm25_1 = kb.search_bm25("退货 运费", top_k=3)
        bm25_2 = kb.search_bm25("顺丰 发货", top_k=3)
        assert any(d.metadata["document_id"] == "doc-1" for d in bm25_1)
        assert any(d.metadata["document_id"] == "doc-2" for d in bm25_2)

        # 删除 doc-1 后，向量库与 BM25 均不再返回 doc-1
        removed = kb.delete_document(document_id="doc-1")
        assert removed == 1
        assert kb.chunk_count == 2
        assert all(d.metadata["document_id"] != "doc-1" for d in kb.search_bm25("退货 运费", top_k=5))
        assert all(d.metadata["document_id"] != "doc-1" for d in kb.search_vector("退货 运费", top_k=5))


def test_ratelimiter_cleanup_evicts_stale_single_hit_keys():
    """限流器清理可驱逐过期的单次访问僵尸 IP。"""
    rl = SlidingWindowLimiter(limit_per_minute=5, window_sec=0.05)
    assert rl.allow("stale-ip-1")
    assert rl.allow("stale-ip-2")
    time.sleep(0.08)
    rl._cleanup(max_keys=0)
    assert rl.stats()["active_keys"] == 0


def test_memory_persists_to_session_store_and_recovers(tmp_path: Path):
    """MemoryStore 透写至 SQLite SessionStore（无死锁），重启后可恢复，且遵守容量上限。"""
    store = SessionStore(backend="sqlite", db_path=tmp_path / "sessions.db")
    mem1 = MemoryStore(max_turns=5, retrieve_turns=3, ttl_seconds=60, max_sessions=2, store=store)
    mem1.add("s1", "你好", "您好，请问有什么可以帮您？", user_id="u1", metadata={"intent": "chat"})
    mem1.add("s2", "退货规则", "7天无理由退货", user_id="u1", metadata={"intent": "knowledge"})
    mem1.add("s3", "查订单", "订单已发货", user_id="u2", metadata={"intent": "order"})

    # 内存缓存最多保留 2 个会话
    assert len(mem1._histories) <= 2

    # SQLite 中全部 3 个会话都已持久化
    assert store.get_session_stats()["total_sessions"] == 3
    assert store.get_session_stats()["total_messages"] == 6

    # 模拟进程重启：新建 MemoryStore 实例，自动从 SQLite 恢复 s1
    mem2 = MemoryStore(max_turns=5, retrieve_turns=3, ttl_seconds=60, max_sessions=10, store=store)
    recovered = mem2.get_messages("s1")
    assert len(recovered) == 2
    assert recovered[0].content == "你好"
    assert recovered[1].content == "您好，请问有什么可以帮您？"


def test_auth_service_sqlite_persistence(tmp_path: Path):
    """JWT 用户与刷新令牌持久化到 SQLite，生产模式不自动写入演示账号。"""
    db_file = tmp_path / "auth.sqlite3"
    svc1 = AuthService(db_path=db_file, seed_demo=False)
    assert svc1.list_users() == []

    user = svc1.register("tester@example.com", "tester", "secret123", full_name="Tester")
    refresh = svc1.create_refresh_token(user)

    # 模拟服务重启：新实例读取同一 SQLite 文件
    svc2 = AuthService(db_path=db_file, seed_demo=False)
    authed = svc2.authenticate("tester@example.com", "secret123")
    assert authed is not None and authed.id == user.id
    new_access = svc2.refresh_access_token(refresh)
    assert new_access is not None
    assert svc2.verify_token(new_access).user_id == user.id


def test_rewrite_query_resolves_followup():
    """多轮追问时调用 LLM 进行指代消解；首轮无历史直接返回原句。"""
    assert asyncio.run(rewrite_query("退货规则是什么", [])) == "退货规则是什么"

    history = [
        HumanMessage(content="七天无理由退货怎么申请？"),
        AIMessage(content="在订单详情页点击申请退货即可。"),
    ]
    with patch("app.services.chat.ainvoke_with_retry", new=AsyncMock(return_value="七天无理由退货的运费由谁承担？")):
        rewritten = asyncio.run(rewrite_query("那运费呢？", history))
    assert rewritten == "七天无理由退货的运费由谁承担？"
