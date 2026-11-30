"""Webhook 回调系统：支持异步事件通知。"""
import asyncio
import json
import logging
from typing import Dict, List, Optional
from datetime import datetime
import httpx

from app.config import settings

logger = logging.getLogger(__name__)


class WebhookManager:
    """Webhook 管理器，支持异步回调通知。"""

    def __init__(self):
        self.webhooks: Dict[str, List[str]] = {}  # event_type -> [urls]
        self.timeout = 10.0
        self.retry_count = 3

    def register(self, event_type: str, url: str):
        """注册 webhook。

        Args:
            event_type: 事件类型 (chat.completed, document.ingested, kb.created 等)
            url: 回调 URL
        """
        if event_type not in self.webhooks:
            self.webhooks[event_type] = []

        if url not in self.webhooks[event_type]:
            self.webhooks[event_type].append(url)
            logger.info(f"注册 webhook: {event_type} -> {url}")

    def unregister(self, event_type: str, url: str):
        """注销 webhook。"""
        if event_type in self.webhooks and url in self.webhooks[event_type]:
            self.webhooks[event_type].remove(url)
            logger.info(f"注销 webhook: {event_type} -> {url}")

    async def trigger(self, event_type: str, payload: Dict):
        """触发 webhook 回调。

        Args:
            event_type: 事件类型
            payload: 事件数据
        """
        urls = self.webhooks.get(event_type, [])
        if not urls:
            return

        event_data = {
            "event": event_type,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "data": payload
        }

        # 并发发送所有 webhook
        tasks = [self._send_webhook(url, event_data) for url in urls]
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _send_webhook(self, url: str, data: Dict):
        """发送单个 webhook 请求，带重试。"""
        for attempt in range(self.retry_count):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.post(
                        url,
                        json=data,
                        headers={"Content-Type": "application/json"}
                    )

                    if response.status_code < 500:
                        # 2xx/3xx/4xx 都认为发送成功（4xx 是对方业务逻辑拒绝）
                        logger.info(f"Webhook 发送成功: {url} (status={response.status_code})")
                        return
                    else:
                        logger.warning(f"Webhook 返回 5xx: {url} (status={response.status_code})")

            except Exception as e:
                logger.warning(f"Webhook 发送失败 (attempt {attempt + 1}/{self.retry_count}): {url} - {e}")

            if attempt < self.retry_count - 1:
                await asyncio.sleep(2 ** attempt)  # 指数退避

        logger.error(f"Webhook 发送失败，已重试 {self.retry_count} 次: {url}")


# 全局实例
webhook_manager = WebhookManager()


# 便捷函数
async def trigger_chat_completed(session_id: str, message: str, reply: str, intent: str):
    """触发对话完成事件。"""
    await webhook_manager.trigger("chat.completed", {
        "session_id": session_id,
        "message": message,
        "reply": reply,
        "intent": intent
    })


async def trigger_document_ingested(filename: str, chunks: int, kb_id: str):
    """触发文档导入完成事件。"""
    await webhook_manager.trigger("document.ingested", {
        "filename": filename,
        "chunks": chunks,
        "knowledge_base_id": kb_id
    })


async def trigger_kb_created(kb_id: str, name: str):
    """触发知识库创建事件。"""
    await webhook_manager.trigger("kb.created", {
        "knowledge_base_id": kb_id,
        "name": name
    })
