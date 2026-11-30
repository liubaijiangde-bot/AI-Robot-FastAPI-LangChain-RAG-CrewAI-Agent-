"""批量导入：目录扫描、异步任务队列、进度跟踪。"""
import asyncio
import logging
import uuid
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime

logger = logging.getLogger(__name__)


class TaskStatus(Enum):
    """任务状态"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class ImportTask:
    """导入任务"""
    id: str
    kb_id: str
    file_paths: List[Path]
    status: TaskStatus = TaskStatus.PENDING
    total_files: int = 0
    processed_files: int = 0
    failed_files: int = 0
    total_chunks: int = 0
    error_messages: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=lambda: datetime.now().timestamp())
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    progress: float = 0.0


class BatchImportService:
    """批量导入服务"""

    def __init__(self):
        self.tasks: Dict[str, ImportTask] = {}
        self.max_concurrent_tasks = 3
        self.running_tasks = 0
        self.task_queue: asyncio.Queue = asyncio.Queue()
        self.worker_started = False

    def scan_directory(self, directory: Path, recursive: bool = True) -> List[Path]:
        """扫描目录，找出所有支持的文档"""
        supported_extensions = {".pdf", ".docx", ".doc", ".md", ".txt", ".markdown"}

        files = []

        if recursive:
            for ext in supported_extensions:
                files.extend(directory.rglob(f"*{ext}"))
        else:
            for ext in supported_extensions:
                files.extend(directory.glob(f"*{ext}"))

        logger.info(f"扫描目录 {directory}，找到 {len(files)} 个文件")
        return files

    def create_task(self, kb_id: str, file_paths: List[Path]) -> ImportTask:
        """创建导入任务"""
        task_id = f"import_{uuid.uuid4().hex[:12]}"

        task = ImportTask(
            id=task_id,
            kb_id=kb_id,
            file_paths=file_paths,
            total_files=len(file_paths)
        )

        self.tasks[task_id] = task

        logger.info(f"创建导入任务 {task_id}，共 {len(file_paths)} 个文件")
        return task

    async def submit_task(self, task: ImportTask):
        """提交任务到队列"""
        await self.task_queue.put(task)

        # 启动工作线程（如果尚未启动）
        if not self.worker_started:
            asyncio.create_task(self._worker())
            self.worker_started = True

    async def _worker(self):
        """后台工作线程"""
        logger.info("批量导入工作线程已启动")

        while True:
            # 等待任务
            task = await self.task_queue.get()

            # 等待空闲槽位
            while self.running_tasks >= self.max_concurrent_tasks:
                await asyncio.sleep(1)

            # 执行任务
            self.running_tasks += 1
            asyncio.create_task(self._execute_task(task))

    async def _execute_task(self, task: ImportTask):
        """执行单个任务"""
        task.status = TaskStatus.RUNNING
        task.started_at = datetime.now().timestamp()

        logger.info(f"开始执行任务 {task.id}")

        try:
            from app.rag.retriever import get_kb
            kb = get_kb(task.kb_id)

            for i, file_path in enumerate(task.file_paths):
                if task.status == TaskStatus.CANCELLED:
                    logger.info(f"任务 {task.id} 已取消")
                    break

                try:
                    # 导入单个文件
                    chunks = await asyncio.to_thread(kb.ingest_file, file_path)
                    task.total_chunks += chunks
                    task.processed_files += 1

                    logger.info(f"任务 {task.id}: 成功导入 {file_path.name} ({chunks} 个分块)")

                except Exception as e:
                    task.failed_files += 1
                    error_msg = f"{file_path.name}: {str(e)}"
                    task.error_messages.append(error_msg)
                    logger.error(f"任务 {task.id}: 导入 {file_path.name} 失败 - {e}")

                # 更新进度
                task.progress = (i + 1) / task.total_files

            # 任务完成
            if task.status != TaskStatus.CANCELLED:
                task.status = TaskStatus.COMPLETED

            task.completed_at = datetime.now().timestamp()

            logger.info(
                f"任务 {task.id} 完成: "
                f"{task.processed_files}/{task.total_files} 文件成功, "
                f"{task.failed_files} 失败, "
                f"共 {task.total_chunks} 个分块"
            )

        except Exception as e:
            task.status = TaskStatus.FAILED
            task.error_messages.append(f"任务执行失败: {str(e)}")
            logger.exception(f"任务 {task.id} 执行失败")

        finally:
            self.running_tasks -= 1

    def get_task(self, task_id: str) -> Optional[ImportTask]:
        """获取任务状态"""
        return self.tasks.get(task_id)

    def list_tasks(self, kb_id: Optional[str] = None, limit: int = 50) -> List[ImportTask]:
        """列出任务"""
        tasks = list(self.tasks.values())

        if kb_id:
            tasks = [t for t in tasks if t.kb_id == kb_id]

        # 按创建时间倒序
        tasks.sort(key=lambda t: t.created_at, reverse=True)

        return tasks[:limit]

    def cancel_task(self, task_id: str) -> bool:
        """取消任务"""
        task = self.tasks.get(task_id)

        if not task:
            return False

        if task.status in (TaskStatus.PENDING, TaskStatus.RUNNING):
            task.status = TaskStatus.CANCELLED
            logger.info(f"任务 {task_id} 已取消")
            return True

        return False

    async def import_directory(self, kb_id: str, directory: Path, recursive: bool = True) -> ImportTask:
        """导入整个目录"""
        # 扫描文件
        files = self.scan_directory(directory, recursive)

        if not files:
            raise ValueError(f"目录 {directory} 中没有找到支持的文档")

        # 创建任务
        task = self.create_task(kb_id, files)

        # 提交任务
        await self.submit_task(task)

        return task


# 全局实例
batch_import_service = BatchImportService()
