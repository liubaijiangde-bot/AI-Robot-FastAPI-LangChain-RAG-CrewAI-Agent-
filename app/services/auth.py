from fastapi import Header, HTTPException
from app.config import settings


def require_role(role: str = "viewer", x_api_key: str | None = Header(default=None)):
    """Optional API-key RBAC. Empty configured key keeps local development open."""
    if not any((settings.admin_api_key, settings.editor_api_key, settings.viewer_api_key)):
        return
    levels = {"viewer": 1, "editor": 2, "admin": 3}
    actual = "admin" if x_api_key and x_api_key == settings.admin_api_key else "editor" if x_api_key and x_api_key == settings.editor_api_key else "viewer" if x_api_key and x_api_key == settings.viewer_api_key else ""
    if levels.get(actual, 0) < levels.get(role, 1):
        raise HTTPException(status_code=401, detail="需要有效的 X-API-Key")


def require_editor(x_api_key: str | None = Header(default=None)):
    return require_role("editor", x_api_key)
