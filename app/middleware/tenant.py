"""租户隔离中间件：基于 JWT 的多租户数据隔离。"""
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.services.auth_jwt import auth_service

PUBLIC_EXACT_PATHS = {
    "/",
    "/health",
    "/docs",
    "/redoc",
    "/openapi.json",
    "/chat.html",
    "/admin.html",
    "/dashboard",
    "/metrics",
    "/api/v1/auth/login",
    "/api/v1/auth/register",
    "/api/v1/auth/refresh",
}

PUBLIC_PREFIX_PATHS = (
    "/docs/",
    "/redoc/",
    "/static/",
)


class TenantMiddleware(BaseHTTPMiddleware):
    """租户隔离中间件"""

    async def dispatch(self, request: Request, call_next):
        path = request.url.path

        # 跳过公开端点（精确匹配或特定前缀，避免 "/" 误匹配全部路径）
        if path in PUBLIC_EXACT_PATHS or any(path.startswith(p) for p in PUBLIC_PREFIX_PATHS):
            request.state.tenant_id = "default"
            request.state.user_id = "anonymous"
            request.state.role = "viewer"
            return await call_next(request)

        # 获取 Authorization header
        auth_header = request.headers.get("Authorization")

        if not auth_header or not auth_header.startswith("Bearer "):
            # 开发模式：允许无认证访问
            if getattr(request.app.state, "dev_mode", True):
                request.state.tenant_id = "default"
                request.state.user_id = "dev_user"
                request.state.role = "admin"
                return await call_next(request)

            return JSONResponse(status_code=401, content={"detail": "缺少认证令牌"})

        # 提取令牌
        token = auth_header[7:].strip()

        # 验证令牌
        token_data = auth_service.verify_token(token)

        if not token_data:
            return JSONResponse(status_code=401, content={"detail": "无效或过期的令牌"})

        # 获取用户信息
        user = auth_service.get_user(token_data.user_id)

        if not user or not user.is_active:
            return JSONResponse(status_code=401, content={"detail": "用户不存在或已被禁用"})

        # 将用户信息注入到请求状态
        request.state.tenant_id = user.tenant_id
        request.state.user_id = user.id
        request.state.user = user
        request.state.role = user.role

        return await call_next(request)


def get_current_tenant(request: Request) -> str:
    """从请求中获取当前租户ID"""
    return getattr(request.state, "tenant_id", "default")


def get_current_user_id(request: Request) -> str:
    """从请求中获取当前用户ID"""
    return getattr(request.state, "user_id", "anonymous")


def get_current_role(request: Request) -> str:
    """从请求中获取当前用户角色"""
    return getattr(request.state, "role", "viewer")
