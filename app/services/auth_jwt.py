"""JWT 认证系统：支持用户注册、登录、令牌刷新、角色权限（SQLite 持久化）。"""
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional, List

import jwt
from passlib.context import CryptContext
from pydantic import BaseModel, EmailStr

from app.config import settings


# 密码加密上下文
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# JWT 配置
# 未配置 AIROBOT_JWT_SECRET_KEY 时随机生成，重启后已签发令牌失效
SECRET_KEY = settings.jwt_secret_key or secrets.token_urlsafe(32)
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = settings.jwt_access_token_expire_minutes
REFRESH_TOKEN_EXPIRE_DAYS = settings.jwt_refresh_token_expire_days

_DEFAULT_AUTH_DB = Path(__file__).resolve().parents[2] / "data" / "airobot.sqlite3"


class User(BaseModel):
    """用户模型"""
    id: str
    email: EmailStr
    username: str
    full_name: Optional[str] = None
    role: str = "user"  # admin / editor / user / viewer
    tenant_id: str
    is_active: bool = True
    created_at: float
    last_login: Optional[float] = None


class TokenData(BaseModel):
    """令牌数据"""
    user_id: str
    email: str
    role: str
    tenant_id: str
    exp: int


class AuthService:
    """认证服务（SQLite 持久化用户与刷新令牌）"""

    def __init__(self, db_path: Optional[Path] = None, seed_demo: Optional[bool] = None):
        self.db_path = db_path or _DEFAULT_AUTH_DB
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_db()
        should_seed = settings.dev_mode if seed_demo is None else seed_demo
        if should_seed:
            self._init_demo_users_if_empty()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    email TEXT UNIQUE NOT NULL,
                    username TEXT UNIQUE NOT NULL,
                    full_name TEXT,
                    role TEXT NOT NULL DEFAULT 'user',
                    tenant_id TEXT NOT NULL DEFAULT 'default',
                    password_hash TEXT NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at REAL NOT NULL,
                    last_login REAL
                );
                CREATE TABLE IF NOT EXISTS refresh_tokens (
                    token TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    expires_at REAL NOT NULL,
                    created_at REAL NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );
                CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
                CREATE INDEX IF NOT EXISTS idx_refresh_user ON refresh_tokens(user_id);
            """)

    @staticmethod
    def _row_to_user(row: sqlite3.Row) -> User:
        return User(
            id=row["id"],
            email=row["email"],
            username=row["username"],
            full_name=row["full_name"],
            role=row["role"],
            tenant_id=row["tenant_id"],
            is_active=bool(row["is_active"]),
            created_at=row["created_at"],
            last_login=row["last_login"],
        )

    def _init_demo_users_if_empty(self) -> None:
        """仅在开发模式且用户表为空时初始化演示用户。"""
        with self._lock, self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            if count > 0:
                return
            demo_users = [
                ("user_admin", "admin@example.com", "admin", "系统管理员", "admin", "default", "admin123"),
                ("user_alice", "alice@example.com", "alice", "Alice", "editor", "tenant_a", "alice123"),
                ("user_bob", "bob@example.com", "bob", "Bob", "user", "tenant_b", "bob123"),
            ]
            now = time.time()
            for uid, email, username, full_name, role, tenant_id, password in demo_users:
                conn.execute(
                    """INSERT OR IGNORE INTO users
                       (id, email, username, full_name, role, tenant_id, password_hash, is_active, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)""",
                    (uid, email, username, full_name, role, tenant_id, self.get_password_hash(password), now),
                )

    def get_password_hash(self, password: str) -> str:
        """生成密码哈希"""
        return pwd_context.hash(password)

    def verify_password(self, plain_password: str, user_or_hash) -> bool:
        """验证密码（支持传 User 对象或密码哈希字符串）"""
        if isinstance(user_or_hash, str):
            return pwd_context.verify(plain_password, user_or_hash)
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_or_hash.id,)).fetchone()
            if not row:
                return False
            return pwd_context.verify(plain_password, row["password_hash"])

    def create_access_token(self, user: User) -> str:
        """创建访问令牌"""
        expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        to_encode = {
            "sub": user.id,
            "email": user.email,
            "role": user.role,
            "tenant_id": user.tenant_id,
            "exp": int(expire.timestamp()),
            "type": "access",
        }
        return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

    def create_refresh_token(self, user: User) -> str:
        """创建并持久化刷新令牌"""
        now = time.time()
        expires_at = (datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)).timestamp()
        refresh_token = secrets.token_urlsafe(32)
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO refresh_tokens (token, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
                (refresh_token, user.id, expires_at, now),
            )
        return refresh_token

    def verify_token(self, token: str) -> Optional[TokenData]:
        """验证令牌"""
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
            if payload.get("exp", 0) < time.time():
                return None
            return TokenData(
                user_id=payload["sub"],
                email=payload["email"],
                role=payload["role"],
                tenant_id=payload["tenant_id"],
                exp=payload["exp"],
            )
        except jwt.InvalidTokenError:
            return None

    def refresh_access_token(self, refresh_token: str) -> Optional[str]:
        """使用刷新令牌获取新的访问令牌"""
        now = time.time()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT user_id, expires_at FROM refresh_tokens WHERE token = ?",
                (refresh_token,),
            ).fetchone()
            if not row:
                return None
            if row["expires_at"] < now:
                conn.execute("DELETE FROM refresh_tokens WHERE token = ?", (refresh_token,))
                return None
            user = self.get_user(row["user_id"])
            if not user or not user.is_active:
                return None
            return self.create_access_token(user)

    def authenticate(self, email: str, password: str) -> Optional[User]:
        """认证用户"""
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if not row or not row["is_active"]:
                return None
            if not pwd_context.verify(password, row["password_hash"]):
                return None
            now = time.time()
            conn.execute("UPDATE users SET last_login = ? WHERE id = ?", (now, row["id"]))
            user = self._row_to_user(row)
            user.last_login = now
            return user

    def register(
        self,
        email: str,
        username: str,
        password: str,
        full_name: Optional[str] = None,
        tenant_id: Optional[str] = None,
    ) -> User:
        """注册新用户"""
        with self._lock, self._connect() as conn:
            if conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
                raise ValueError("邮箱已被注册")
            if conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
                raise ValueError("用户名已被使用")

            user_id = f"user_{secrets.token_hex(8)}"
            now = time.time()
            resolved_tenant = tenant_id or f"tenant_{secrets.token_hex(4)}"
            pwd_hash = self.get_password_hash(password)
            conn.execute(
                """INSERT INTO users
                   (id, email, username, full_name, role, tenant_id, password_hash, is_active, created_at)
                   VALUES (?, ?, ?, ?, 'user', ?, ?, 1, ?)""",
                (user_id, email, username, full_name, resolved_tenant, pwd_hash, now),
            )
            return User(
                id=user_id,
                email=email,
                username=username,
                full_name=full_name,
                role="user",
                tenant_id=resolved_tenant,
                is_active=True,
                created_at=now,
            )

    def get_user(self, user_id: str) -> Optional[User]:
        """获取用户信息"""
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return self._row_to_user(row) if row else None

    def update_user(self, user_id: str, **kwargs) -> Optional[User]:
        """更新用户信息"""
        allowed = {"username", "full_name", "role", "tenant_id", "is_active"}
        updates = {k: v for k, v in kwargs.items() if k in allowed}
        if not updates:
            return self.get_user(user_id)
        if "is_active" in updates:
            updates["is_active"] = 1 if updates["is_active"] else 0
        with self._lock, self._connect() as conn:
            if not conn.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone():
                return None
            clauses = ", ".join(f"{k} = ?" for k in updates)
            conn.execute(f"UPDATE users SET {clauses} WHERE id = ?", (*updates.values(), user_id))
        return self.get_user(user_id)

    def delete_user(self, user_id: str) -> bool:
        """删除用户（软删除）"""
        with self._lock, self._connect() as conn:
            cur = conn.execute("UPDATE users SET is_active = 0 WHERE id = ?", (user_id,))
            conn.execute("DELETE FROM refresh_tokens WHERE user_id = ?", (user_id,))
            return cur.rowcount > 0

    def list_users(self, tenant_id: Optional[str] = None) -> List[User]:
        """列出用户"""
        with self._lock, self._connect() as conn:
            if tenant_id:
                rows = conn.execute("SELECT * FROM users WHERE tenant_id = ? ORDER BY created_at DESC", (tenant_id,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM users ORDER BY created_at DESC").fetchall()
            return [self._row_to_user(r) for r in rows]

    def check_permission(self, user: User, required_role: str) -> bool:
        """检查用户权限"""
        role_levels = {"viewer": 1, "user": 2, "editor": 3, "admin": 4}
        return role_levels.get(user.role, 0) >= role_levels.get(required_role, 0)


# 全局实例
auth_service = AuthService()
