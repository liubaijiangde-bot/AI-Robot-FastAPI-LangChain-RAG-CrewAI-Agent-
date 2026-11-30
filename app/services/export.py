"""数据导出：对话历史、知识库、统计报告导出为 CSV/JSON/Excel。"""
import csv
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional
from io import StringIO, BytesIO

logger = logging.getLogger(__name__)


class ExportService:
    """导出服务"""

    def __init__(self):
        self.export_dir = Path(__file__).resolve().parents[2] / "exports"
        self.export_dir.mkdir(parents=True, exist_ok=True)

    def export_sessions_to_csv(self, sessions: List[Dict]) -> str:
        """导出会话列表为 CSV"""
        output = StringIO()

        if not sessions:
            return output.getvalue()

        fieldnames = ["session_id", "user_id", "created_at", "updated_at", "message_count"]
        writer = csv.DictWriter(output, fieldnames=fieldnames)

        writer.writeheader()

        for session in sessions:
            writer.writerow({
                "session_id": session["session_id"],
                "user_id": session.get("user_id", ""),
                "created_at": datetime.fromtimestamp(session["created_at"]).isoformat(),
                "updated_at": datetime.fromtimestamp(session["updated_at"]).isoformat(),
                "message_count": session.get("message_count", 0)
            })

        return output.getvalue()

    def export_messages_to_csv(self, messages: List[Dict]) -> str:
        """导出消息历史为 CSV"""
        output = StringIO()

        if not messages:
            return output.getvalue()

        fieldnames = ["timestamp", "role", "content", "intent", "sources"]
        writer = csv.DictWriter(output, fieldnames=fieldnames)

        writer.writeheader()

        for msg in messages:
            metadata = msg.get("metadata", {})

            writer.writerow({
                "timestamp": datetime.fromtimestamp(msg["timestamp"]).isoformat(),
                "role": msg["role"],
                "content": msg["content"],
                "intent": metadata.get("intent", ""),
                "sources": ";".join(metadata.get("sources", []))
            })

        return output.getvalue()

    def export_sessions_to_json(self, sessions: List[Dict]) -> str:
        """导出会话列表为 JSON"""
        # 转换时间戳为 ISO 格式
        for session in sessions:
            session["created_at"] = datetime.fromtimestamp(session["created_at"]).isoformat()
            session["updated_at"] = datetime.fromtimestamp(session["updated_at"]).isoformat()

        return json.dumps(sessions, ensure_ascii=False, indent=2)

    def export_messages_to_json(self, messages: List[Dict]) -> str:
        """导出消息历史为 JSON"""
        # 转换时间戳为 ISO 格式
        for msg in messages:
            msg["timestamp"] = datetime.fromtimestamp(msg["timestamp"]).isoformat()

        return json.dumps(messages, ensure_ascii=False, indent=2)

    def export_conversation_history(self, session_id: str, messages: List[Dict],
                                   format: str = "json") -> str:
        """导出完整对话历史"""
        conversation = {
            "session_id": session_id,
            "exported_at": datetime.utcnow().isoformat() + "Z",
            "message_count": len(messages),
            "messages": []
        }

        for msg in messages:
            conversation["messages"].append({
                "timestamp": datetime.fromtimestamp(msg["timestamp"]).isoformat(),
                "role": msg["role"],
                "content": msg["content"],
                "metadata": msg.get("metadata", {})
            })

        if format == "json":
            return json.dumps(conversation, ensure_ascii=False, indent=2)
        elif format == "txt":
            # 纯文本格式
            output = StringIO()
            output.write(f"对话历史 - {session_id}\n")
            output.write(f"导出时间: {conversation['exported_at']}\n")
            output.write(f"消息数: {len(messages)}\n")
            output.write("=" * 80 + "\n\n")

            for msg in conversation["messages"]:
                role_name = "用户" if msg["role"] == "user" else "助手"
                output.write(f"[{msg['timestamp']}] {role_name}:\n")
                output.write(f"{msg['content']}\n\n")

            return output.getvalue()
        else:
            raise ValueError(f"不支持的格式: {format}")

    def export_knowledge_base_summary(self, kb_info: Dict, documents: List[Dict]) -> str:
        """导出知识库摘要"""
        summary = {
            "knowledge_base": kb_info,
            "documents": documents,
            "total_documents": len(documents),
            "total_chunks": kb_info.get("chunk_count", 0),
            "exported_at": datetime.utcnow().isoformat() + "Z"
        }

        return json.dumps(summary, ensure_ascii=False, indent=2)

    def export_stats_report(self, stats: Dict) -> str:
        """导出统计报告"""
        report = {
            "report_type": "system_stats",
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "stats": stats
        }

        return json.dumps(report, ensure_ascii=False, indent=2)

    def save_export(self, content: str, filename: str) -> Path:
        """保存导出文件"""
        filepath = self.export_dir / filename

        filepath.write_text(content, encoding="utf-8")

        logger.info(f"导出文件已保存: {filepath}")

        return filepath

    def generate_filename(self, prefix: str, format: str) -> str:
        """生成导出文件名"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{prefix}_{timestamp}.{format}"


# 全局实例
export_service = ExportService()
