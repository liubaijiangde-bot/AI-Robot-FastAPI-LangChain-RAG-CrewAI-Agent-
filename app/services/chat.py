# -*- coding: utf-8 -*-
"""对话编排服务（统一同步与 SSE 流式主链路）：
1) 优先通过 ModelManager 获取健康 LLM（未配置时回退默认 ChatOpenAI）；
2) 支持多轮 Query 改写（指代消解），提升追问场景的 RAG 召回率；
3) 优先 CrewAI 多智能体（非流式，未安装/异常时自动降级）；
4) 语义缓存按 knowledge_base_id 隔离，所有路径通过 MemoryStore 透写至 SQLite SessionStore。
"""
import asyncio
import json
import logging
import time
from typing import AsyncIterator

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_openai import ChatOpenAI

from app.agents.native_agent import run_native_agent
from app.agents.tools import CREW_TOOLS_READY, query_order
from app.config import settings
from app.rag.retriever import RAG_PROMPT, aanswer_with_rag, get_active_kb
from app.services.guardrails import check_input_safety, mask_pii
from app.services.memory import format_history, memory
from app.services.metrics import (
    cache_counter,
    guardrail_blocked_counter,
    intent_counter,
    llm_call_counter,
    llm_duration_histogram,
    output_tokens_counter,
    retrieval_histogram,
    ttft_histogram,
)
from app.services.model_manager import model_manager
from app.services.resilience import ainvoke_with_retry
from app.services.semantic_cache import semantic_cache
from app.services.tracing import traces

logger = logging.getLogger("airobot.chat")

INTENT_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "你是意图分类器，只输出 JSON：{{\"intent\": \"knowledge|order|chat\", \"reason\": \"简短理由\"}}"),
    ("human", "{message}"),
])

REWRITE_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "你是检索查询改写助手。结合对话历史，把用户的最新追问改写为一条完整、独立、适合知识库检索的中文问句。"
     "如果最新消息本身已经完整，请原样返回。只输出改写后的问句，不要解释。"),
    ("human", "对话历史：\n{history}\n\n最新问题：{message}"),
])

CHAT_PROMPT = ChatPromptTemplate.from_messages([
    ("system", "你是二手交易平台的智能客服，语气友好简洁；涉及订单或平台规则时引导用户使用对应功能。"),
    MessagesPlaceholder("history"),
    ("human", "{message}"),
])

_llm_cache: dict = {}


def get_llm_callbacks() -> list:
    """可选接入 Langfuse 回调（配置 AIROBOT_LANGFUSE_* 且安装 langfuse 时启用）。"""
    if settings.langfuse_public_key and settings.langfuse_secret_key:
        try:
            from langfuse.callback import CallbackHandler
            return [
                CallbackHandler(
                    public_key=settings.langfuse_public_key,
                    secret_key=settings.langfuse_secret_key,
                    host=settings.langfuse_host,
                )
            ]
        except Exception as exc:
            logger.debug("Langfuse 回调未启用: %s", exc)
    return []


def get_llm() -> ChatOpenAI:
    """优先从 ModelManager 获取可用模型实例，未初始化时回退默认配置缓存。"""
    try:
        managed = model_manager.get_available_llm()
        if managed is not None:
            return managed[1]
    except Exception as exc:
        logger.debug("ModelManager 获取模型失败，回退默认配置: %s", exc)

    key = (settings.llm_model, settings.llm_base_url, settings.llm_api_key)
    if key not in _llm_cache:
        _llm_cache[key] = ChatOpenAI(
            model=settings.llm_model,
            api_key=settings.llm_api_key or "sk-placeholder-not-configured",
            base_url=settings.llm_base_url,
            temperature=0.3,
        )
    return _llm_cache[key]


async def classify_intent(message: str) -> str:
    chain = INTENT_PROMPT | get_llm() | StrOutputParser()
    raw = await ainvoke_with_retry(chain.ainvoke, {"message": message})
    try:
        cleaned = raw.strip().strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()
        data = json.loads(cleaned)
        return data.get("intent", "chat")
    except Exception:
        logger.warning("意图 JSON 解析失败，默认 chat: %s", raw[:80])
        return "chat"


async def rewrite_query(message: str, history: list) -> str:
    """多轮追问指代消解：将依赖上下文的短问题改写为独立检索问句。"""
    if not settings.query_rewrite_enabled or not history:
        return message
    history_text = format_history(history, max_len=300)
    if not history_text:
        return message
    try:
        chain = REWRITE_PROMPT | get_llm() | StrOutputParser()
        rewritten = (await ainvoke_with_retry(
            chain.ainvoke, {"history": history_text, "message": message}
        )).strip()
        return rewritten or message
    except Exception as exc:
        logger.warning("Query 改写失败，使用原始问题检索: %s", exc)
        return message


async def fallback_chat(message: str, session_id: str) -> dict:
    """内置路由：不依赖 CrewAI，逻辑与 Crew 中 Task 一致；带会话记忆与多轮 Query 改写。"""
    history = memory.get_messages(session_id)
    intent = await classify_intent(message)
    if intent == "order":
        return {"reply": query_order(message), "intent": intent, "sources": [], "engine": "langchain"}
    if intent == "knowledge":
        search_query = await rewrite_query(message, history)
        answer, sources = await aanswer_with_rag(search_query, get_llm(), history)
        return {"reply": answer, "intent": intent, "sources": sources, "engine": "langchain"}
    chain = CHAT_PROMPT | get_llm() | StrOutputParser()
    reply = await ainvoke_with_retry(chain.ainvoke, {"message": message, "history": history})
    return {"reply": reply, "intent": "chat", "sources": [], "engine": "langchain"}


def _maybe_cache(query_vec: list | None, result: dict, message: str = "", kb_id: str = "default") -> None:
    """动态数据（订单）不缓存；无上下文问题才写入语义缓存。"""
    if query_vec is not None and result.get("intent") != "order":
        semantic_cache.put(query_vec, result, message, kb_id=kb_id)


async def chat(message: str, session_id: str = "default", user_id: str = "anonymous") -> dict:
    """同步对话入口：安全护栏 -> 语义缓存 -> Native Agent / CrewAI / 内置路由 -> 持久化记忆与指标埋点。"""
    safe_msg = mask_pii(message)[:80]
    entry = {"message": safe_msg, "session_id": session_id, "status": 200}
    t_start = time.perf_counter()

    if settings.guardrails_enabled:
        ok, reason = check_input_safety(message)
        if not ok:
            guardrail_blocked_counter.inc()
            intent_counter.labels(intent="blocked").inc()
            traces.record({**entry, "intent": "blocked", "status": 400,
                           "total_ms": round((time.perf_counter() - t_start) * 1000, 1)})
            return {"reply": reason, "intent": "blocked", "sources": [], "engine": "guardrails"}

    if not settings.llm_api_key:
        traces.record({**entry, "intent": "no-key", "total_ms": 0.0})
        return {"reply": "未配置 AIROBOT_LLM_API_KEY，请复制 .env.example 为 .env 并填入密钥。",
                "intent": None, "sources": [], "engine": "langchain"}

    active_kb = get_active_kb()
    kb_id = active_kb.kb_id

    # 语义缓存：仅无上下文的首轮问题参与命中/写入（按 kb_id 隔离）
    query_vec = None
    if settings.cache_enabled and settings.embedding_api_key and not memory.get_messages(session_id):
        t_cache = time.perf_counter()
        query_vec = await asyncio.to_thread(active_kb.embed_query, message)
        cached = semantic_cache.get(query_vec, message, kb_id=kb_id)
        entry["cache_lookup_ms"] = round((time.perf_counter() - t_cache) * 1000, 1)
        entry["cache_checked"] = True
        if cached is not None:
            cache_counter.labels(result="hit").inc()
            intent_counter.labels(intent=cached.get("intent") or "unknown").inc()
            entry.update(cache_hit=True, intent=cached.get("intent"),
                         total_ms=round((time.perf_counter() - t_start) * 1000, 1))
            traces.record(entry)
            memory.add(session_id, message, cached["reply"], user_id=user_id,
                       metadata={"intent": cached.get("intent"), "cache_hit": True})
            return {**cached, "cache_hit": True}
        cache_counter.labels(result="miss").inc()
    else:
        entry["cache_lookup_ms"] = 0.0

    t_llm = time.perf_counter()
    # 模式 1：原生 Tool-Calling 多步 Agent（支持复合意图与动态插件）
    if settings.agent_mode == "native":
        try:
            history = memory.get_messages(session_id)
            result = await run_native_agent(message, get_llm(), history=history)
            llm_sec = time.perf_counter() - t_llm
            llm_call_counter.labels(model=settings.llm_model, status="ok").inc()
            llm_duration_histogram.labels(model=settings.llm_model).observe(llm_sec)
            intent_counter.labels(intent="agent").inc()
            entry.update(intent="agent", engine="native_agent",
                         llm_ms=round(llm_sec * 1000, 1),
                         sources=len(result.get("sources", [])),
                         total_ms=round((time.perf_counter() - t_start) * 1000, 1))
            _maybe_cache(query_vec, result, message, kb_id=kb_id)
            memory.add(session_id, message, result["reply"], user_id=user_id,
                       metadata={"intent": "agent", "sources": result.get("sources", []),
                                 "tool_calls": result.get("tool_calls", []), "engine": "native_agent"})
            traces.record(entry)
            return result
        except Exception as exc:
            llm_call_counter.labels(model=settings.llm_model, status="error").inc()
            logger.warning("Native Agent 调用失败，降级到内置路由: %s", exc)

    # 模式 2：CrewAI 多智能体
    if (settings.agent_mode == "crew" or settings.use_crew) and CREW_TOOLS_READY:
        try:
            history_text = format_history(memory.get_messages(session_id))
            from app.agents.crew import run_crew
            reply = await asyncio.to_thread(run_crew, message, history_text)
            llm_sec = time.perf_counter() - t_llm
            llm_call_counter.labels(model=settings.llm_model, status="ok").inc()
            llm_duration_histogram.labels(model=settings.llm_model).observe(llm_sec)
            intent_counter.labels(intent="crew").inc()
            result = {"reply": reply, "intent": "crew", "sources": [],
                      "engine": "crew", "used_crew": True}
            entry.update(intent="crew", engine="crew",
                         llm_ms=round(llm_sec * 1000, 1),
                         sources=0, total_ms=round((time.perf_counter() - t_start) * 1000, 1))
            _maybe_cache(query_vec, result, message, kb_id=kb_id)
            memory.add(session_id, message, reply, user_id=user_id,
                       metadata={"intent": "crew", "engine": "crew"})
            traces.record(entry)
            return result
        except Exception as exc:  # CrewAI 调用失败 -> 降级
            llm_call_counter.labels(model=settings.llm_model, status="error").inc()
            logger.warning("CrewAI 调用失败，降级到内置路由: %s", exc)

    # 模式 3：内置 LangChain 路由（默认/降级）
    result = await fallback_chat(message, session_id)
    llm_sec = time.perf_counter() - t_llm
    llm_call_counter.labels(model=settings.llm_model, status="ok").inc()
    llm_duration_histogram.labels(model=settings.llm_model).observe(llm_sec)
    intent_counter.labels(intent=result.get("intent") or "unknown").inc()
    entry.update(intent=result.get("intent"), engine=result.get("engine"),
                 llm_ms=round(llm_sec * 1000, 1),
                 sources=len(result.get("sources", [])),
                 total_ms=round((time.perf_counter() - t_start) * 1000, 1))
    _maybe_cache(query_vec, result, message, kb_id=kb_id)
    memory.add(session_id, message, result["reply"], user_id=user_id,
               metadata={"intent": result.get("intent"), "sources": result.get("sources", []),
                         "engine": result.get("engine")})
    traces.record(entry)
    return result


async def chat_stream_events(
    message: str,
    session_id: str = "default",
    user_id: str = "anonymous",
) -> AsyncIterator[dict]:
    """统一流式对话事件生成器：安全护栏 + get_llm + rewrite_query + semantic_cache + metrics + memory。"""
    t_start = time.perf_counter()
    entry = {"message": mask_pii(message)[:80], "session_id": session_id, "status": 200, "engine": "sse"}
    active_kb = get_active_kb()
    kb_id = active_kb.kb_id

    try:
        if settings.guardrails_enabled:
            ok, reason = check_input_safety(message)
            if not ok:
                guardrail_blocked_counter.inc()
                intent_counter.labels(intent="blocked").inc()
                total_ms = round((time.perf_counter() - t_start) * 1000, 1)
                traces.record({**entry, "intent": "blocked", "status": 400, "total_ms": total_ms})
                yield {"type": "stage", "stage": "guardrails", "msg": reason, "ms": 0.0, "ok": False}
                yield {"type": "token", "content": reason}
                yield {"type": "done", "intent": "blocked", "total_ms": total_ms}
                return

        yield {"type": "stage", "stage": "rate_limit",
               "msg": "限流检查通过，请求进入服务", "ms": 0.0, "ok": True}
        history = memory.get_messages(session_id)
        query_vec = None

        if settings.cache_enabled and settings.embedding_api_key and not history:
            t_cache = time.perf_counter()
            yield {"type": "stage", "stage": "cache", "msg": "语义缓存查询中…", "ms": 0.0}
            query_vec = await asyncio.to_thread(active_kb.embed_query, message)
            cached = semantic_cache.get(query_vec, message, kb_id=kb_id)
            cache_ms = round((time.perf_counter() - t_cache) * 1000, 1)
            entry["cache_lookup_ms"] = cache_ms
            entry["cache_checked"] = True
            if cached is not None:
                cache_counter.labels(result="hit").inc()
                intent_counter.labels(intent=cached.get("intent") or "unknown").inc()
                entry.update(cache_hit=True, intent=cached.get("intent"), tokens=1,
                             total_ms=round((time.perf_counter() - t_start) * 1000, 1))
                traces.record(entry)
                memory.add(session_id, message, cached["reply"], user_id=user_id,
                           metadata={"intent": cached.get("intent"), "cache_hit": True})
                yield {"type": "stage", "stage": "cache", "msg": "语义缓存命中，直接返回",
                       "ms": cache_ms, "hit": True, "ok": True}
                yield {"type": "intent", "intent": cached.get("intent")}
                yield {"type": "token", "content": cached["reply"]}
                yield {"type": "stage", "stage": "write", "msg": "命中缓存，已记录会话",
                       "ms": 0.0, "ok": True}
                yield {"type": "done", "cache_hit": True, "intent": cached.get("intent"),
                       "sources": cached.get("sources", []), "total_ms": entry["total_ms"]}
                return
            cache_counter.labels(result="miss").inc()
            yield {"type": "stage", "stage": "cache", "msg": "语义缓存未命中",
                   "ms": cache_ms, "hit": False, "ok": True}
        else:
            reason = "未开启" if not (settings.cache_enabled and settings.embedding_api_key) else "多轮会话，跳过缓存"
            yield {"type": "stage", "stage": "cache", "msg": f"跳过语义缓存（{reason}）",
                   "ms": 0.0, "ok": True, "skipped": True}

        t_intent = time.perf_counter()
        intent = await classify_intent(message)
        intent_ms = round((time.perf_counter() - t_intent) * 1000, 1)
        entry["intent_ms"] = intent_ms
        entry["intent"] = intent
        intent_counter.labels(intent=intent).inc()
        yield {"type": "intent", "intent": intent}
        yield {"type": "stage", "stage": "intent", "msg": f"意图识别为 {intent}",
               "intent": intent, "ms": intent_ms, "ok": True}

        if intent == "order":
            t_tool = time.perf_counter()
            reply = query_order(message)
            tool_ms = round((time.perf_counter() - t_tool) * 1000, 1)
            yield {"type": "stage", "stage": "tool", "tool": "query_order",
                   "msg": "调用订单查询工具 query_order", "ms": tool_ms, "ok": True}
            yield {"type": "token", "content": reply}
            total_ms = round((time.perf_counter() - t_start) * 1000, 1)
            yield {"type": "done", "intent": intent, "total_ms": total_ms}
            memory.add(session_id, message, reply, user_id=user_id,
                       metadata={"intent": intent, "engine": "sse"})
            entry.update(tokens=1, llm_ms=tool_ms, total_ms=total_ms)
            traces.record(entry)
            return

        callbacks = get_llm_callbacks()
        run_cfg = {"callbacks": callbacks} if callbacks else None

        if intent == "knowledge" and active_kb.chunk_count > 0:
            search_query = await rewrite_query(message, history)
            t_retr = time.perf_counter()
            docs, detail = await asyncio.to_thread(active_kb.search_detailed, search_query)
            retr_sec = time.perf_counter() - t_retr
            retrieval_histogram.labels(method="hybrid" if detail.get("hybrid") else "vector").observe(retr_sec)
            retr_ms = round(retr_sec * 1000, 1)
            entry["retrieval_ms"] = retr_ms
            entry["retrieval_detail"] = detail
            sources = [f"{d.metadata.get('title', '')}#{d.metadata.get('chunk', 0)}" for d in docs]
            yield {"type": "stage", "stage": "retrieval", "msg": "混合检索完成",
                   "ms": retr_ms, "detail": detail, "sources": sources, "ok": True}

            context = "\n\n".join(d.page_content for d in docs)
            chain = RAG_PROMPT | get_llm() | StrOutputParser()
            parts: list[str] = []
            t_gen = time.perf_counter()
            async for chunk in chain.astream(
                {"context": context, "question": message, "history": history},
                config=run_cfg,
            ):
                if chunk:
                    if not parts:
                        ttft_sec = time.perf_counter() - t_start
                        ttft_histogram.labels(intent="knowledge").observe(ttft_sec)
                        entry["first_token_ms"] = round(ttft_sec * 1000, 1)
                    parts.append(chunk)
                    yield {"type": "token", "content": chunk}
            llm_sec = time.perf_counter() - t_gen
            llm_call_counter.labels(model=settings.llm_model, status="ok").inc()
            llm_duration_histogram.labels(model=settings.llm_model).observe(llm_sec)
            output_tokens_counter.labels(model=settings.llm_model).inc(len(parts))
            llm_ms = round(llm_sec * 1000, 1)
            reply_text = "".join(parts)
            entry["llm_ms"] = llm_ms
            entry["tokens"] = len(parts)
            yield {"type": "stage", "stage": "generate",
                   "msg": f"RAG 生成完成（{len(parts)} tokens）", "ms": llm_ms,
                   "tokens": len(parts), "ok": True}
            yield {"type": "stage", "stage": "write",
                   "msg": "写入会话记忆与语义缓存", "ms": 0.0, "ok": True}
            total_ms = round((time.perf_counter() - t_start) * 1000, 1)
            yield {"type": "done", "intent": intent, "sources": sources, "total_ms": total_ms}
            memory.add(session_id, message, reply_text, user_id=user_id,
                       metadata={"intent": intent, "sources": sources, "engine": "sse"})
            _maybe_cache(query_vec, {
                "reply": reply_text, "intent": "knowledge",
                "sources": sources, "engine": "langchain"}, message, kb_id=kb_id)
            entry.update(sources=len(sources), total_ms=total_ms)
            traces.record(entry)
            return

        chain = CHAT_PROMPT | get_llm() | StrOutputParser()
        parts = []
        t_gen = time.perf_counter()
        async for chunk in chain.astream({"message": message, "history": history}, config=run_cfg):
            if chunk:
                if not parts:
                    ttft_sec = time.perf_counter() - t_start
                    ttft_histogram.labels(intent="chat").observe(ttft_sec)
                    entry["first_token_ms"] = round(ttft_sec * 1000, 1)
                parts.append(chunk)
                yield {"type": "token", "content": chunk}
        llm_sec = time.perf_counter() - t_gen
        llm_call_counter.labels(model=settings.llm_model, status="ok").inc()
        llm_duration_histogram.labels(model=settings.llm_model).observe(llm_sec)
        output_tokens_counter.labels(model=settings.llm_model).inc(len(parts))
        llm_ms = round(llm_sec * 1000, 1)
        reply_text = "".join(parts)
        entry["llm_ms"] = llm_ms
        entry["tokens"] = len(parts)
        yield {"type": "stage", "stage": "generate",
               "msg": f"闲聊生成完成（{len(parts)} tokens）", "ms": llm_ms,
               "tokens": len(parts), "ok": True}
        yield {"type": "stage", "stage": "write",
               "msg": "写入会话记忆与语义缓存", "ms": 0.0, "ok": True}
        total_ms = round((time.perf_counter() - t_start) * 1000, 1)
        yield {"type": "done", "intent": intent, "total_ms": total_ms}
        memory.add(session_id, message, reply_text, user_id=user_id,
                   metadata={"intent": "chat", "engine": "sse"})
        _maybe_cache(query_vec, {
            "reply": reply_text, "intent": "chat",
            "sources": [], "engine": "langchain"}, message, kb_id=kb_id)
        entry.update(total_ms=total_ms)
        traces.record(entry)
    except Exception as exc:
        llm_call_counter.labels(model=settings.llm_model, status="error").inc()
        logger.exception("流式对话异常: %s", exc)
        entry.update(status=500, total_ms=round((time.perf_counter() - t_start) * 1000, 1))
        traces.record(entry)
        yield {"type": "stage", "stage": "error", "msg": f"处理失败：{exc}", "ok": False}
        yield {"type": "token", "content": f"服务开小差了：{exc}"}
        yield {"type": "done"}
