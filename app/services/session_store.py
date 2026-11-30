"""用户会话持久化：支持 SQLite/PostgreSQL/Redis。"""
import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional

from app.config import settings


class SessionStore:
    """会话存储抽象层，支持切换后端。"""

    def __init__(self, backend: str = "sqlite"):
        self.backend = backend
        if backend == "sqlite":
            self._init_sqlite()
        # TODO: 支持 Redis/PostgreSQL

    def _init_sqlite(self):
        db_path = Path(__file__).resolve().parents[1] / "sessionStore" / "sessions.db"
        db_path.parent.mkdir(parents=True, exist_ok=True)

        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.lock = threading.Lock()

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
        """创建新会话。"""
        with self.lock:
            now = time.time()
            self.conn.execute(
                "INSERT OR REPLACE INTO sessions (session_id, user_id, created_at, updated_at, metadata) VALUES (?, ?, ?, ?, ?)",
                (session_id, user_id, now, now, json.dumps(metadata or {}))
            )
            self.conn.commit()

    def add_message(self, session_id: str, role: str, content: str, metadata: Dict = None):
        """添加消息到会话。"""
        with self.lock:
            # 确保会话存在
            cursor = self.conn.execute("SELECT 1 FROM sessions WHERE session_id = ?", (session_id,))
            if not cursor.fetchone():
                self.create_session(session_id)

            now = time.time()
            self.conn.execute(
                "INSERT INTO messages (session_id, role, content, metadata, timestamp) VALUES (?, ?, ?, ?, ?)",
                (session_id, role, content, json.dumps(metadata or {}), now)
            )
            self.conn.execute(
                "UPDATE sessions SET updated_at = ? WHERE session_id = ?",
                (now, session_id)
            )
            self.conn.commit()

    def get_messages(self, session_id: str, limit: int = 50) -> List[Dict]:
        """获取会话消息历史。"""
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
        with self.lock:
            self.conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
            self.conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
            self.conn.commit()

    def get_session_stats(self) -> Dict:
        """获取会话统计信息。"""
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
