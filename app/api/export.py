"""数据导出相关 API 端点"""
from fastapi import APIRouter, Depends, HTTPException, Response, Query

from app.services.auth import require_role
from app.services.export import export_service
from app.services.session_store import session_store

router = APIRouter(prefix="/api/v1/export", tags=["数据导出"])


@router.get("/sessions")
def export_sessions(
    format: str = Query("csv", pattern="^(csv|json)$"),
    user_id: str = Query(None),
    _auth=Depends(require_role),
):
    """导出会话列表"""
    sessions = session_store.list_sessions(user_id)

    if format == "csv":
        content = export_service.export_sessions_to_csv(sessions)
        media_type = "text/csv"
        filename = export_service.generate_filename("sessions", "csv")
    else:
        content = export_service.export_sessions_to_json(sessions)
        media_type = "application/json"
        filename = export_service.generate_filename("sessions", "json")

    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )


@router.get("/sessions/{session_id}/messages")
def export_messages(
    session_id: str,
    format: str = Query("csv", pattern="^(csv|json)$"),
    _auth=Depends(require_role),
):
    """导出会话消息"""
    messages = session_store.get_messages(session_id)

    if not messages:
        raise HTTPException(status_code=404, detail="会话不存在或无消息")

    if format == "csv":
        content = export_service.export_messages_to_csv(messages)
        media_type = "text/csv"
        filename = export_service.generate_filename(f"messages_{session_id}", "csv")
    else:
        content = export_service.export_messages_to_json(messages)
        media_type = "application/json"
        filename = export_service.generate_filename(f"messages_{session_id}", "json")

    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )


@router.get("/sessions/{session_id}/history")
def export_conversation(
    session_id: str,
    format: str = Query("json", pattern="^(json|txt)$"),
    _auth=Depends(require_role),
):
    """导出完整对话历史"""
    messages = session_store.get_messages(session_id)

    if not messages:
        raise HTTPException(status_code=404, detail="会话不存在或无消息")

    content = export_service.export_conversation_history(session_id, messages, format)

    media_type = "application/json" if format == "json" else "text/plain"
    filename = export_service.generate_filename(f"conversation_{session_id}", format)

    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )
