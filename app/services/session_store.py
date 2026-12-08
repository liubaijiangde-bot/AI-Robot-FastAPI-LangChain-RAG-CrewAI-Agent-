"""用户会话持久化：支持 SQLite（默认）与 Redis 分布式后端。"""
import json
import logging
import sqlite3
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional

from app.config import settings

logger = logging.getLogger("airobot.session_store")


class SessionStore:
    """会话存储抽象层，支持 SQLite 与 Redis 后端（Redis 不可用时自动降级 SQLite）。"""

    def __init__(self, backend: str = "sqlite", db_path: Optional[Path] = None, redis_client=None):
        self.backend = backend
        self.db_path = db_path
        self._redis = None
        if backend == "redis":
            if redis_client is not None:
                self._redis = redis_client
            elif settings.redis_url:
                try:
                    import redis
                    client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=2)
                    client.ping()
                    self._redis = client
                    logger.info("✓ SessionStore 已启用 Redis 后端")
                except Exception as exc:
                    logger.warning("⚠ Redis 会话存储初始化失败，降级为 SQLite: %s", exc)
                    self.backend = "sqlite"
            else:
                self.backend = "sqlite"
        if self.backend == "sqlite":
            self._init_sqlite()

    def _init_sqlite(self):
        db_path = self.db_path or (Path(__file__).resolve().parents[1] / "sessionStore" / "sessions.db")
        db_path.parent.mkdir(parents=True, exist_ok=True)

        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.lock = threading.RLock()

        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    user_id TEXT,
                    created_at REAL,
                    updated_at REAL,
                    metadata TEXT
                )
            """)
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT,
                    role TEXT,
                    content TEXT,
                    metadata TEXT,
                    timestamp REAL,
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                )
            """)
            self.conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_session_messages
                ON messages(session_id, timestamp)
            """)

    def create_session(self, session_id: str, user_id: str = "anonymous", metadata: Dict = None):
        """创建新会话（若已存在则不覆盖）。"""
        now = time.time()
        if self._redis is not None:
            skey = f"airobot:session:{session_id}"
            if not self._redis.exists(skey):
                self._redis.hset(skey, mapping={
                    "session_id": session_id,
                    "user_id": user_id,
                    "created_at": str(now),
                    "updated_at": str(now),
                    "metadata": json.dumps(metadata or {}, ensure_ascii=False),
                })
                self._redis.sadd("airobot:sessions", session_id)
            return
        with self.lock:
            self.conn.execute(
                "INSERT OR IGNORE INTO sessions (session_id, user_id, created_at, updated_at, metadata) VALUES (?, ?, ?, ?, ?)",
                (session_id, user_id, now, now, json.dumps(metadata or {}, ensure_ascii=False))
            )
            self.conn.commit()

    def add_message(self, session_id: str, role: str, content: str, metadata: Dict = None, user_id: str = "anonymous"):
        """添加消息到会话。"""
        now = time.time()
        if self._redis is not None:
            self.create_session(session_id, user_id=user_id)
            mkey = f"airobot:messages:{session_id}"
            payload = json.dumps({
                "role": role,
                "content": content,
                "metadata": metadata or {},
                "timestamp": now,
            }, ensure_ascii=False)
            self._redis.rpush(mkey, payload)
            self._redis.hset(f"airobot:session:{session_id}", "updated_at", str(now))
            return
        with self.lock:
            # 确保会话存在（使用 RLock 避免重入死锁）
            cursor = self.conn.execute("SELECT 1 FROM sessions WHERE session_id = ?", (session_id,))
            if not cursor.fetchone():
                self.create_session(session_id, user_id=user_id)

            self.conn.execute(
                "INSERT INTO messages (session_id, role, content, metadata, timestamp) VALUES (?, ?, ?, ?, ?)",
                (session_id, role, content, json.dumps(metadata or {}, ensure_ascii=False), now)
            )
            self.conn.execute(
                "UPDATE sessions SET updated_at = ? WHERE session_id = ?",
                (now, session_id)
            )
            self.conn.commit()

    def get_messages(self, session_id: str, limit: int = 50) -> List[Dict]:
        """获取会话消息历史。"""
        if self._redis is not None:
            raw_items = self._redis.lrange(f"airobot:messages:{session_id}", -limit, -1)
            return [json.loads(item) for item in raw_items]
        with self.lock:
            cursor = self.conn.execute(
                """SELECT role, content, metadata, timestamp
                   FROM messages
                   WHERE session_id = ?
                   ORDER BY timestamp DESC
                   LIMIT ?""",
                (session_id, limit)
            )
            rows = cursor.fetchall()
            return [
                {
                    "role": row[0],
                    "content": row[1],
                    "metadata": json.loads(row[2]) if row[2] else {},
                    "timestamp": row[3]
                }
                for row in reversed(rows)
            ]

    def list_sessions(self, user_id: Optional[str] = None, limit: int = 100) -> List[Dict]:
        """列出会话列表。"""
        if self._redis is not None:
            sids = self._redis.smembers("airobot:sessions")
            out: List[Dict] = []
            for sid in sids:
                data = self._redis.hgetall(f"airobot:session:{sid}")
                if not data:
                    continue
                if user_id and data.get("user_id") != user_id:
                    continue
                out.append({
                    "session_id": sid,
                    "user_id": data.get("user_id", "anonymous"),
                    "created_at": float(data.get("created_at", 0)),
                    "updated_at": float(data.get("updated_at", 0)),
                    "metadata": json.loads(data.get("metadata") or "{}"),
                    "message_count": int(self._redis.llen(f"airobot:messages:{sid}")),
                })
            out.sort(key=lambda x: x["updated_at"], reverse=True)
            return out[:limit]
        with self.lock:
            if user_id:
                cursor = self.conn.execute(
                    """SELECT session_id, user_id, created_at, updated_at, metadata,
                              (SELECT COUNT(*) FROM messages WHERE messages.session_id = sessions.session_id) as message_count
                       FROM sessions
                       WHERE user_id = ?
                       ORDER BY updated_at DESC
                       LIMIT ?""",
                    (user_id, limit)
                )
            else:
                cursor = self.conn.execute(
                    """SELECT session_id, user_id, created_at, updated_at, metadata,
                              (SELECT COUNT(*) FROM messages WHERE messages.session_id = sessions.session_id) as message_count
                       FROM sessions
                       ORDER BY updated_at DESC
                       LIMIT ?""",
                    (limit,)
                )

            rows = cursor.fetchall()
            return [
                {
                    "session_id": row[0],
                    "user_id": row[1],
                    "created_at": row[2],
                    "updated_at": row[3],
                    "metadata": json.loads(row[4]) if row[4] else {},
                    "message_count": row[5]
                }
                for row in rows
            ]

    def delete_session(self, session_id: str):
        """删除会话及其所有消息。"""
        if self._redis is not None:
            self._redis.delete(f"airobot:messages:{session_id}", f"airobot:session:{session_id}")
            self._redis.srem("airobot:sessions", session_id)
            return
        with self.lock:
            self.conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
            self.conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
            self.conn.commit()

    def get_session_stats(self) -> Dict:
        """获取会话统计信息。"""
        if self._redis is not None:
            sessions = self.list_sessions(limit=10_000)
            return {
                "total_sessions": len(sessions),
                "total_messages": sum(s["message_count"] for s in sessions),
                "unique_users": len({s["user_id"] for s in sessions}),
            }
        with self.lock:
            cursor = self.conn.execute("SELECT COUNT(*) FROM sessions")
            session_count = cursor.fetchone()[0]

            cursor = self.conn.execute("SELECT COUNT(*) FROM messages")
            message_count = cursor.fetchone()[0]

            cursor = self.conn.execute("SELECT COUNT(DISTINCT user_id) FROM sessions")
            user_count = cursor.fetchone()[0]

            return {
                "total_sessions": session_count,
                "total_messages": message_count,
                "unique_users": user_count
            }


# 全局实例
session_store = SessionStore(backend=settings.session_backend if hasattr(settings, 'session_backend') else "sqlite")
