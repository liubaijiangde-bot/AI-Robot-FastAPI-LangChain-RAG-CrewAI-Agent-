"""国际化（i18n）支持：多语言翻译、语言检测、本地化。"""
import json
import logging
from pathlib import Path
from typing import Dict, Optional

logger = logging.getLogger(__name__)


class I18nService:
    """国际化服务"""

    def __init__(self, default_locale: str = "zh_CN"):
        self.default_locale = default_locale
        self.current_locale = default_locale
        self.translations: Dict[str, Dict[str, str]] = {}
        self.locale_dir = Path(__file__).resolve().parents[2] / "locales"
        self.load_all_locales()

    def load_all_locales(self):
        """加载所有语言包"""
        if not self.locale_dir.exists():
            self.locale_dir.mkdir(parents=True, exist_ok=True)
            self._create_default_locales()

        for locale_file in self.locale_dir.glob("*.json"):
            locale_code = locale_file.stem
            try:
                translations = json.loads(locale_file.read_text(encoding="utf-8"))
                self.translations[locale_code] = translations
                logger.info(f"加载语言包: {locale_code} ({len(translations)} 条)")
            except Exception as e:
                logger.error(f"加载语言包 {locale_file} 失败: {e}")

    def _create_default_locales(self):
        """创建默认语言包"""
        # 中文简体
        zh_cn = {
            # 通用
            "app.name": "AI Robot 智能客服",
            "app.welcome": "您好！我是 AI 智能客服，有什么可以帮助您的吗？",
            "app.goodbye": "感谢使用，再见！",

            # 错误消息
            "error.not_found": "未找到相关信息",
            "error.server_error": "服务器错误，请稍后重试",
            "error.unauthorized": "未授权，请先登录",
            "error.invalid_input": "输入参数无效",
            "error.rate_limit": "请求过于频繁，请稍后再试",

            # 功能提示
            "chat.thinking": "思考中...",
            "chat.typing": "正在输入...",
            "chat.intent.knowledge": "知识问答",
            "chat.intent.order": "订单查询",
            "chat.intent.chat": "闲聊",

            # 按钮和操作
            "action.submit": "提交",
            "action.cancel": "取消",
            "action.confirm": "确认",
            "action.delete": "删除",
            "action.edit": "编辑",
            "action.save": "保存",
            "action.upload": "上传",
            "action.download": "下载",
            "action.export": "导出",
            "action.import": "导入",

            # 知识库
            "kb.title": "知识库管理",
            "kb.create": "创建知识库",
            "kb.name": "知识库名称",
            "kb.description": "描述",
            "kb.chunks": "分块数",
            "kb.active": "当前使用",

            # 文档
            "doc.upload": "上传文档",
            "doc.supported_formats": "支持 PDF、Word、Markdown、TXT 格式",
            "doc.uploading": "正在上传...",
            "doc.success": "上传成功",
            "doc.failed": "上传失败",

            # 会话
            "session.history": "会话历史",
            "session.new": "新建会话",
            "session.delete": "删除会话",
            "session.export": "导出会话",

            # 统计
            "stats.total_sessions": "会话总数",
            "stats.total_messages": "消息总数",
            "stats.cache_hit_rate": "缓存命中率",
            "stats.avg_latency": "平均延迟"
        }

        # 英文
        en_us = {
            "app.name": "AI Robot Customer Service",
            "app.welcome": "Hello! I'm AI Customer Service. How can I help you?",
            "app.goodbye": "Thank you for using our service. Goodbye!",

            "error.not_found": "Information not found",
            "error.server_error": "Server error, please try again later",
            "error.unauthorized": "Unauthorized, please login first",
            "error.invalid_input": "Invalid input parameters",
            "error.rate_limit": "Too many requests, please try again later",

            "chat.thinking": "Thinking...",
            "chat.typing": "Typing...",
            "chat.intent.knowledge": "Knowledge Q&A",
            "chat.intent.order": "Order Query",
            "chat.intent.chat": "Chat",

            "action.submit": "Submit",
            "action.cancel": "Cancel",
            "action.confirm": "Confirm",
            "action.delete": "Delete",
            "action.edit": "Edit",
            "action.save": "Save",
            "action.upload": "Upload",
            "action.download": "Download",
            "action.export": "Export",
            "action.import": "Import",

            "kb.title": "Knowledge Base Management",
            "kb.create": "Create Knowledge Base",
            "kb.name": "Name",
            "kb.description": "Description",
            "kb.chunks": "Chunks",
            "kb.active": "Active",

            "doc.upload": "Upload Document",
            "doc.supported_formats": "Support PDF, Word, Markdown, TXT",
            "doc.uploading": "Uploading...",
            "doc.success": "Upload successful",
            "doc.failed": "Upload failed",

            "session.history": "Session History",
            "session.new": "New Session",
            "session.delete": "Delete Session",
            "session.export": "Export Session",

            "stats.total_sessions": "Total Sessions",
            "stats.total_messages": "Total Messages",
            "stats.cache_hit_rate": "Cache Hit Rate",
            "stats.avg_latency": "Avg Latency"
        }

        # 日文
        ja_jp = {
            "app.name": "AI ロボット カスタマーサービス",
            "app.welcome": "こんにちは！AIカスタマーサービスです。何かお手伝いできることはありますか？",
            "app.goodbye": "ご利用ありがとうございました。さようなら！",

            "error.not_found": "情報が見つかりません",
            "error.server_error": "サーバーエラーが発生しました。後でもう一度お試しください",
            "error.unauthorized": "認証されていません。ログインしてください",
            "error.invalid_input": "無効な入力パラメータ",
            "error.rate_limit": "リクエストが多すぎます。後でもう一度お試しください",

            "chat.thinking": "考え中...",
            "chat.typing": "入力中...",
            "chat.intent.knowledge": "知識Q&A",
            "chat.intent.order": "注文照会",
            "chat.intent.chat": "チャット",

            "action.submit": "送信",
            "action.cancel": "キャンセル",
            "action.confirm": "確認",
            "action.delete": "削除",
            "action.edit": "編集",
            "action.save": "保存",
            "action.upload": "アップロード",
            "action.download": "ダウンロード",
            "action.export": "エクスポート",
            "action.import": "インポート"
        }

        # 保存语言包
        (self.locale_dir / "zh_CN.json").write_text(
            json.dumps(zh_cn, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (self.locale_dir / "en_US.json").write_text(
            json.dumps(en_us, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (self.locale_dir / "ja_JP.json").write_text(
            json.dumps(ja_jp, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        logger.info("已创建默认语言包: zh_CN, en_US, ja_JP")

    def set_locale(self, locale: str):
        """设置当前语言"""
        if locale not in self.translations:
            logger.warning(f"语言包不存在: {locale}，使用默认语言 {self.default_locale}")
            locale = self.default_locale

        self.current_locale = locale
        logger.info(f"切换语言: {locale}")

    def translate(self, key: str, locale: Optional[str] = None, **kwargs) -> str:
        """翻译文本

        Args:
            key: 翻译键（如 'app.welcome'）
            locale: 指定语言（不指定则使用当前语言）
            **kwargs: 用于格式化的参数

        Returns:
            翻译后的文本
        """
        locale = locale or self.current_locale

        # 获取翻译
        translation = self.translations.get(locale, {}).get(key)

        # 回退到默认语言
        if translation is None:
            translation = self.translations.get(self.default_locale, {}).get(key)

        # 回退到 key 本身
        if translation is None:
            translation = key

        # 格式化参数
        if kwargs:
            try:
                translation = translation.format(**kwargs)
            except Exception as e:
                logger.warning(f"翻译格式化失败: {key} - {e}")

        return translation

    def t(self, key: str, **kwargs) -> str:
        """translate 的简写"""
        return self.translate(key, **kwargs)

    def detect_language(self, text: str) -> str:
        """检测文本语言（简单实现）"""
        # 简单的启发式检测
        if any('一' <= c <= '鿿' for c in text):
            return "zh_CN"
        elif any('぀' <= c <= 'ゟ' or '゠' <= c <= 'ヿ' for c in text):
            return "ja_JP"
        else:
            return "en_US"

    def get_available_locales(self) -> Dict[str, str]:
        """获取可用语言列表"""
        locale_names = {
            "zh_CN": "简体中文",
            "en_US": "English",
            "ja_JP": "日本語",
            "zh_TW": "繁體中文",
            "ko_KR": "한국어",
            "fr_FR": "Français",
            "de_DE": "Deutsch",
            "es_ES": "Español"
        }

        return {
            locale: locale_names.get(locale, locale)
            for locale in self.translations.keys()
        }


# 全局实例
i18n = I18nService()

# 便捷函数
def t(key: str, **kwargs) -> str:
    """全局翻译函数"""
    return i18n.translate(key, **kwargs)
