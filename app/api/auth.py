"""认证相关 API 端点"""
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, EmailStr

from app.services.auth_jwt import auth_service, User

router = APIRouter(prefix="/api/v1/auth", tags=["认证"])


class LoginRequest(BaseModel):
    """登录请求"""
    email: EmailStr
    password: str


class RegisterRequest(BaseModel):
    """注册请求"""
    email: EmailStr
    username: str
    password: str
    full_name: str | None = None


class TokenResponse(BaseModel):
    """令牌响应"""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: dict


class RefreshRequest(BaseModel):
    """刷新令牌请求"""
    refresh_token: str


@router.post("/register", response_model=TokenResponse)
def register(req: RegisterRequest):
    """用户注册"""
    try:
        user = auth_service.register(
            email=req.email,
            username=req.username,
            password=req.password,
            full_name=req.full_name
        )

        access_token = auth_service.create_access_token(user)
        refresh_token = auth_service.create_refresh_token(user)

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            user=user.dict()
        )

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/login", response_model=TokenResponse)
def login(req: LoginRequest):
    """用户登录"""
    user = auth_service.authenticate(req.email, req.password)

    if not user:
        raise HTTPException(status_code=401, detail="邮箱或密码错误")

    access_token = auth_service.create_access_token(user)
    refresh_token = auth_service.create_refresh_token(user)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=user.dict()
    )


@router.post("/refresh")
def refresh_token(req: RefreshRequest):
    """刷新访问令牌"""
    access_token = auth_service.refresh_access_token(req.refresh_token)

    if not access_token:
        raise HTTPException(status_code=401, detail="无效的刷新令牌")

    return {"access_token": access_token, "token_type": "bearer"}


@router.get("/me", response_model=User)
def get_current_user(user_id: str = Depends(lambda: "user_admin")):
    """获取当前用户信息"""
    user = auth_service.get_user(user_id)

    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")

    return user
