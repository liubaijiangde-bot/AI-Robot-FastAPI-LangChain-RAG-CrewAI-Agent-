# -*- coding: utf-8 -*-
"""会话记忆：内存 LRU/TTL 缓存 + SQLite SessionStore 持久化双写。
重启后自动从 SessionStore 恢复上下文，并防止进程内会话无限增长造成内存泄漏。
"""
import threading
import time
from collections import OrderedDict

from langchain_core.chat_history import InMemoryChatMessageHistory
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from app.config import settings
from app.services.session_store import SessionStore, session_store


class MemoryStore:
    """按 session 保存对话轮次，带 TTL/容量上限，并透写至 SessionStore。"""

    def __init__(
        self,
        max_turns: int | None = None,
        retrieve_turns: int | None = None,
        ttl_seconds: int | None = None,
        max_sessions: int | None = None,
        store: SessionStore | None = None,
        use_persistence: bool = True,
    ) -> None:
        self.max_turns = max_turns or settings.memory_max_turns
        self.retrieve_turns = retrieve_turns or settings.memory_retrieve_turns
        self.ttl_seconds = ttl_seconds if ttl_seconds is not None else settings.memory_ttl_seconds
        self.max_sessions = max_sessions if max_sessions is not None else settings.memory_max_sessions
        self._store = store if store is not None else (session_store if use_persistence else None)
        self._histories: OrderedDict[str, tuple[float, InMemoryChatMessageHistory]] = OrderedDict()
        self._lock = threading.RLock()

    def _evict_expired(self, now: float) -> None:
        if self.ttl_seconds > 0:
            expired = [sid for sid, (ts, _) in self._histories.items() if now - ts > self.ttl_seconds]
            for sid in expired:
                self._histories.pop(sid, None)
        while len(self._histories) > self.max_sessions:
            self._histories.popitem(last=False)

    def _load_from_store(self, session_id: str) -> InMemoryChatMessageHistory | None:
        if self._store is None:
            return None
        rows = self._store.get_messages(session_id, limit=self.max_turns * 2)
        if not rows:
            return None
        history = InMemoryChatMessageHistory()
        for row in rows:
            role = row.get("role")
            content = row.get("content", "")
            if role == "user":
                history.add_user_message(content)
            elif role == "assistant":
                history.add_ai_message(content)
        return history

    def get_messages(self, session_id: str, limit: int | None = None) -> list[BaseMessage]:
        """返回最近 N 轮消息（含角色），内存未命中时从持久化存储恢复。"""
        now = time.monotonic()
        with self._lock:
            self._evict_expired(now)
            item = self._histories.get(session_id)
            if item is not None:
                _, history = item
                self._histories.move_to_end(session_id)
                self._histories[session_id] = (now, history)
            else:
                history = self._load_from_store(session_id)
                if history is None:
                    return []
                self._histories[session_id] = (now, history)
                self._evict_expired(now)
            messages = list(history.messages)
            keep = (limit or self.retrieve_turns) * 2
            return messages[-keep:] if len(messages) > keep else messages

    def add(
        self,
        session_id: str,
        user_message: str,
        ai_message: str,
        user_id: str = "anonymous",
        metadata: dict | None = None,
    ) -> None:
        now = time.monotonic()
        with self._lock:
            self._evict_expired(now)
            item = self._histories.get(session_id)
            if item is not None:
                _, history = item
                self._histories.move_to_end(session_id)
            else:
                history = self._load_from_store(session_id) or InMemoryChatMessageHistory()
            history.add_user_message(user_message)
            history.add_ai_message(ai_message)
            cap = self.max_turns * 2
            if len(history.messages) > cap:
                keep = history.messages[-cap:]
                history.clear()
                history.add_messages(keep)
            self._histories[session_id] = (now, history)
            self._evict_expired(now)

        if self._store is not None:
            self._store.add_message(session_id, "user", user_message, metadata={}, user_id=user_id)
            self._store.add_message(session_id, "assistant", ai_message, metadata=metadata or {}, user_id=user_id)

    def clear(self, session_id: str) -> None:
        with self._lock:
            item = self._histories.pop(session_id, None)
            if item is not None:
                item[1].clear()
        if self._store is not None:
            self._store.delete_session(session_id)


memory = MemoryStore()


def format_history(messages: list[BaseMessage], max_len: int = 600) -> str:
    """把消息列表格式化为给 Agent 的上下文文本（如 CrewAI Task 描述）。"""
    parts = []
    for msg in messages:
        if isinstance(msg, HumanMessage):
            role = "用户"
        elif isinstance(msg, AIMessage):
            role = "助手"
        else:
            role = "系统"
        parts.append(f"{role}: {str(msg.content)[:max_len]}")
    return "\n".join(parts)
