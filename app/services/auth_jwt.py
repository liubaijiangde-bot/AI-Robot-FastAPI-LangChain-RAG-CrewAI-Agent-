"""JWT 认证系统：支持用户注册、登录、令牌刷新、角色权限。"""
import secrets
import time
from datetime import datetime, timedelta
from typing import Optional, Dict, List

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
    """认证服务"""

    def __init__(self):
        self.users: Dict[str, User] = {}  # 生产环境应使用数据库
        self.refresh_tokens: Dict[str, str] = {}  # refresh_token -> user_id
        self._init_demo_users()

    def _init_demo_users(self):
        """初始化演示用户"""
        demo_users = [
            {
                "id": "user_admin",
                "email": "admin@example.com",
                "username": "admin",
                "full_name": "系统管理员",
                "role": "admin",
                "tenant_id": "default",
                "password": "admin123"
            },
            {
                "id": "user_alice",
                "email": "alice@example.com",
                "username": "alice",
                "full_name": "Alice",
                "role": "editor",
                "tenant_id": "tenant_a",
                "password": "alice123"
            },
            {
                "id": "user_bob",
                "email": "bob@example.com",
                "username": "bob",
                "full_name": "Bob",
                "role": "user",
                "tenant_id": "tenant_b",
                "password": "bob123"
            }
        ]

        for user_data in demo_users:
            password = user_data.pop("password")
            user = User(**user_data, created_at=time.time())
            self.users[user.id] = user
            # 存储密码哈希（生产环境应存在数据库）
            setattr(user, "_password_hash", pwd_context.hash(password))

    def verify_password(self, plain_password: str, user: User) -> bool:
        """验证密码"""
        hashed = getattr(user, "_password_hash", None)
        if not hashed:
            return False
        return pwd_context.verify(plain_password, hashed)

    def get_password_hash(self, password: str) -> str:
        """生成密码哈希"""
        return pwd_context.hash(password)

    def create_access_token(self, user: User) -> str:
        """创建访问令牌"""
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        to_encode = {
            "sub": user.id,
            "email": user.email,
            "role": user.role,
            "tenant_id": user.tenant_id,
            "exp": int(expire.timestamp()),
            "type": "access"
        }
        return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

    def create_refresh_token(self, user: User) -> str:
        """创建刷新令牌"""
        expire = datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
        refresh_token = secrets.token_urlsafe(32)

        # 存储刷新令牌
        self.refresh_tokens[refresh_token] = user.id

        return refresh_token

    def verify_token(self, token: str) -> Optional[TokenData]:
        """验证令牌"""
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])

            # 检查过期
            if payload.get("exp", 0) < time.time():
                return None

            return TokenData(
                user_id=payload["sub"],
                email=payload["email"],
                role=payload["role"],
                tenant_id=payload["tenant_id"],
                exp=payload["exp"]
            )
        except jwt.InvalidTokenError:
            return None

    def refresh_access_token(self, refresh_token: str) -> Optional[str]:
        """使用刷新令牌获取新的访问令牌"""
        user_id = self.refresh_tokens.get(refresh_token)
        if not user_id:
            return None

        user = self.users.get(user_id)
        if not user or not user.is_active:
            return None

        return self.create_access_token(user)

    def authenticate(self, email: str, password: str) -> Optional[User]:
        """认证用户"""
        # 根据邮箱查找用户
        user = next((u for u in self.users.values() if u.email == email), None)

        if not user or not user.is_active:
            return None

        if not self.verify_password(password, user):
            return None

        # 更新最后登录时间
        user.last_login = time.time()

        return user

    def register(self, email: str, username: str, password: str,
                 full_name: Optional[str] = None, tenant_id: Optional[str] = None) -> User:
        """注册新用户"""
        # 检查邮箱是否已存在
        if any(u.email == email for u in self.users.values()):
            raise ValueError("邮箱已被注册")

        # 检查用户名是否已存在
        if any(u.username == username for u in self.users.values()):
            raise ValueError("用户名已被使用")

        # 生成用户ID
        user_id = f"user_{secrets.token_hex(8)}"

        # 创建用户
        user = User(
            id=user_id,
            email=email,
            username=username,
            full_name=full_name,
            role="user",
            tenant_id=tenant_id or f"tenant_{secrets.token_hex(4)}",
            is_active=True,
            created_at=time.time()
        )

        # 存储密码哈希
        setattr(user, "_password_hash", self.get_password_hash(password))

        self.users[user_id] = user

        return user

    def get_user(self, user_id: str) -> Optional[User]:
        """获取用户信息"""
        return self.users.get(user_id)

    def update_user(self, user_id: str, **kwargs) -> Optional[User]:
        """更新用户信息"""
        user = self.users.get(user_id)
        if not user:
            return None

        for key, value in kwargs.items():
            if hasattr(user, key) and key not in ("id", "email", "created_at"):
                setattr(user, key, value)

        return user

    def delete_user(self, user_id: str) -> bool:
        """删除用户（软删除）"""
        user = self.users.get(user_id)
        if not user:
            return False

        user.is_active = False
        return True

    def list_users(self, tenant_id: Optional[str] = None) -> List[User]:
        """列出用户"""
        users = list(self.users.values())

        if tenant_id:
            users = [u for u in users if u.tenant_id == tenant_id]

        return users

    def check_permission(self, user: User, required_role: str) -> bool:
        """检查用户权限"""
        role_levels = {"viewer": 1, "user": 2, "editor": 3, "admin": 4}

        user_level = role_levels.get(user.role, 0)
        required_level = role_levels.get(required_role, 0)

        return user_level >= required_level


# 全局实例
auth_service = AuthService()
