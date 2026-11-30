"""批量导入相关 API 端点"""
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.services.batch_import import batch_import_service, TaskStatus

router = APIRouter(prefix="/api/v1/batch", tags=["批量导入"])


class DirectoryImportRequest(BaseModel):
    """目录导入请求"""
    kb_id: str
    directory: str
    recursive: bool = True


class TaskResponse(BaseModel):
    """任务响应"""
    id: str
    kb_id: str
    status: str
    total_files: int
    processed_files: int
    failed_files: int
    total_chunks: int
    progress: float
    error_messages: list[str] = []


@router.post("/import-directory")
async def import_directory(req: DirectoryImportRequest):
    """批量导入目录"""
    directory = Path(req.directory)

    if not directory.exists():
        raise HTTPException(status_code=404, detail="目录不存在")

    if not directory.is_dir():
        raise HTTPException(status_code=400, detail="路径不是目录")

    try:
        task = await batch_import_service.import_directory(
            kb_id=req.kb_id,
            directory=directory,
            recursive=req.recursive
        )

        return TaskResponse(
            id=task.id,
            kb_id=task.kb_id,
            status=task.status.value,
            total_files=task.total_files,
            processed_files=task.processed_files,
            failed_files=task.failed_files,
            total_chunks=task.total_chunks,
            progress=task.progress
        )

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/tasks/{task_id}")
def get_task(task_id: str):
    """获取任务状态"""
    task = batch_import_service.get_task(task_id)

    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")

    return TaskResponse(
        id=task.id,
        kb_id=task.kb_id,
        status=task.status.value,
        total_files=task.total_files,
        processed_files=task.processed_files,
        failed_files=task.failed_files,
        total_chunks=task.total_chunks,
        progress=task.progress,
        error_messages=task.error_messages
    )


@router.get("/tasks")
def list_tasks(kb_id: str = Query(None), limit: int = Query(50)):
    """列出任务"""
    tasks = batch_import_service.list_tasks(kb_id, limit)

    return [
        TaskResponse(
            id=task.id,
            kb_id=task.kb_id,
            status=task.status.value,
            total_files=task.total_files,
            processed_files=task.processed_files,
            failed_files=task.failed_files,
            total_chunks=task.total_chunks,
            progress=task.progress
        )
        for task in tasks
    ]


@router.post("/tasks/{task_id}/cancel")
def cancel_task(task_id: str):
    """取消任务"""
    success = batch_import_service.cancel_task(task_id)

    if not success:
        raise HTTPException(status_code=400, detail="无法取消任务")

    return {"cancelled": True}
