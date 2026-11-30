"""多模型管理：模型池、负载均衡、自动降级。"""
import asyncio
import logging
import time
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field
from enum import Enum

from langchain_openai import ChatOpenAI, OpenAIEmbeddings

logger = logging.getLogger(__name__)


class ModelStatus(Enum):
    """模型状态"""
    HEALTHY = "healthy"
    DEGRADED = "degraded"  # 降级（错误率高但仍可用）
    UNAVAILABLE = "unavailable"


@dataclass
class ModelConfig:
    """模型配置"""
    name: str
    provider: str  # openai, dashscope, ollama, deepseek
    base_url: str
    api_key: str
    model_name: str
    priority: int = 1  # 优先级，数字越小越优先
    max_qps: int = 10  # 最大每秒请求数
    timeout: int = 30
    max_retries: int = 2

    # 运行时状态
    status: ModelStatus = field(default=ModelStatus.HEALTHY, init=False)
    total_calls: int = field(default=0, init=False)
    failed_calls: int = field(default=0, init=False)
    total_latency: float = field(default=0.0, init=False)
    last_error_time: Optional[float] = field(default=None, init=False)
    current_qps: int = field(default=0, init=False)
    last_qps_reset: float = field(default_factory=time.time, init=False)


class ModelManager:
    """模型管理器"""

    def __init__(self):
        self.llm_models: List[ModelConfig] = []
        self.embedding_models: List[ModelConfig] = []
        self.llm_instances: Dict[str, ChatOpenAI] = {}
        self.embedding_instances: Dict[str, OpenAIEmbeddings] = {}

        # 健康检查配置
        self.health_check_interval = 60  # 秒
        self.error_rate_threshold = 0.3  # 错误率阈值（30%）
        self.degraded_cooldown = 300  # 降级冷却时间（5分钟）

    def add_llm_model(self, config: ModelConfig):
        """添加 LLM 模型"""
        self.llm_models.append(config)

        # 创建 LangChain 实例
        instance = ChatOpenAI(
            base_url=config.base_url,
            api_key=config.api_key,
            model=config.model_name,
            timeout=config.timeout,
            max_retries=config.max_retries
        )
        self.llm_instances[config.name] = instance

        logger.info(f"添加 LLM 模型: {config.name} (优先级: {config.priority})")

    def add_embedding_model(self, config: ModelConfig):
        """添加 Embedding 模型"""
        self.embedding_models.append(config)

        # 创建 LangChain 实例
        instance = OpenAIEmbeddings(
            base_url=config.base_url,
            api_key=config.api_key,
            model=config.model_name,
            timeout=config.timeout,
            max_retries=config.max_retries
        )
        self.embedding_instances[config.name] = instance

        logger.info(f"添加 Embedding 模型: {config.name} (优先级: {config.priority})")

    def _reset_qps_if_needed(self, config: ModelConfig):
        """重置 QPS 计数器（如果需要）"""
        now = time.time()
        if now - config.last_qps_reset >= 1.0:
            config.current_qps = 0
            config.last_qps_reset = now

    def _check_qps_limit(self, config: ModelConfig) -> bool:
        """检查是否超过 QPS 限制"""
        self._reset_qps_if_needed(config)
        return config.current_qps < config.max_qps

    def _update_qps(self, config: ModelConfig):
        """更新 QPS 计数"""
        self._reset_qps_if_needed(config)
        config.current_qps += 1

    def _update_status(self, config: ModelConfig):
        """更新模型状态"""
        if config.total_calls == 0:
            return

        error_rate = config.failed_calls / config.total_calls

        # 检查是否需要标记为不可用
        if error_rate >= 0.9:  # 90% 错误率
            config.status = ModelStatus.UNAVAILABLE
            logger.warning(f"模型 {config.name} 标记为不可用（错误率: {error_rate:.1%}）")
            return

        # 检查是否需要降级
        if error_rate >= self.error_rate_threshold:
            config.status = ModelStatus.DEGRADED
            logger.warning(f"模型 {config.name} 降级（错误率: {error_rate:.1%}）")
            return

        # 检查是否从降级恢复
        if config.status == ModelStatus.DEGRADED:
            now = time.time()
            if config.last_error_time and (now - config.last_error_time) > self.degraded_cooldown:
                config.status = ModelStatus.HEALTHY
                logger.info(f"模型 {config.name} 恢复健康")

    def get_best_llm(self) -> Optional[ChatOpenAI]:
        """获取最佳 LLM 模型（基于优先级、健康状态、QPS）"""
        if not self.llm_models:
            return None

        # 按优先级排序
        sorted_models = sorted(self.llm_models, key=lambda m: m.priority)

        # 选择第一个可用的模型
        for config in sorted_models:
            # 跳过不可用的模型
            if config.status == ModelStatus.UNAVAILABLE:
                continue

            # 检查 QPS 限制
            if not self._check_qps_limit(config):
                logger.debug(f"模型 {config.name} QPS 已满（{config.max_qps}/s）")
                continue

            # 找到可用模型
            self._update_qps(config)
            return self.llm_instances[config.name]

        # 所有模型都不可用，返回优先级最高的（降级策略）
        logger.warning("所有 LLM 模型都不可用或 QPS 已满，使用降级模型")
        return self.llm_instances[sorted_models[0].name]

    def get_best_embedding(self) -> Optional[OpenAIEmbeddings]:
        """获取最佳 Embedding 模型"""
        if not self.embedding_models:
            return None

        sorted_models = sorted(self.embedding_models, key=lambda m: m.priority)

        for config in sorted_models:
            if config.status == ModelStatus.UNAVAILABLE:
                continue

            if not self._check_qps_limit(config):
                continue

            self._update_qps(config)
            return self.embedding_instances[config.name]

        logger.warning("所有 Embedding 模型都不可用或 QPS 已满，使用降级模型")
        return self.embedding_instances[sorted_models[0].name]

    def record_success(self, model_name: str, latency: float, model_type: str = "llm"):
        """记录成功调用"""
        models = self.llm_models if model_type == "llm" else self.embedding_models
        config = next((m for m in models if m.name == model_name), None)

        if not config:
            return

        config.total_calls += 1
        config.total_latency += latency

        self._update_status(config)

    def record_failure(self, model_name: str, model_type: str = "llm"):
        """记录失败调用"""
        models = self.llm_models if model_type == "llm" else self.embedding_models
        config = next((m for m in models if m.name == model_name), None)

        if not config:
            return

        config.total_calls += 1
        config.failed_calls += 1
        config.last_error_time = time.time()

        self._update_status(config)

    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        llm_stats = []
        for config in self.llm_models:
            avg_latency = config.total_latency / config.total_calls if config.total_calls > 0 else 0
            error_rate = config.failed_calls / config.total_calls if config.total_calls > 0 else 0

            llm_stats.append({
                "name": config.name,
                "provider": config.provider,
                "priority": config.priority,
                "status": config.status.value,
                "total_calls": config.total_calls,
                "failed_calls": config.failed_calls,
                "error_rate": round(error_rate, 3),
                "avg_latency_ms": round(avg_latency * 1000, 1),
                "current_qps": config.current_qps,
                "max_qps": config.max_qps
            })

        embedding_stats = []
        for config in self.embedding_models:
            avg_latency = config.total_latency / config.total_calls if config.total_calls > 0 else 0
            error_rate = config.failed_calls / config.total_calls if config.total_calls > 0 else 0

            embedding_stats.append({
                "name": config.name,
                "provider": config.provider,
                "priority": config.priority,
                "status": config.status.value,
                "total_calls": config.total_calls,
                "failed_calls": config.failed_calls,
                "error_rate": round(error_rate, 3),
                "avg_latency_ms": round(avg_latency * 1000, 1),
                "current_qps": config.current_qps,
                "max_qps": config.max_qps
            })

        return {
            "llm_models": llm_stats,
            "embedding_models": embedding_stats
        }

    async def health_check_loop(self):
        """健康检查循环（后台任务）"""
        while True:
            await asyncio.sleep(self.health_check_interval)

            for config in self.llm_models + self.embedding_models:
                self._update_status(config)


# 全局实例
model_manager = ModelManager()


def init_model_manager_from_config(settings):
    """从配置初始化模型管理器"""
    # 添加主 LLM 模型
    model_manager.add_llm_model(ModelConfig(
        name="primary_llm",
        provider="primary",
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        model_name=settings.llm_model,
        priority=1,
        max_qps=10
    ))

    # 添加主 Embedding 模型
    model_manager.add_embedding_model(ModelConfig(
        name="primary_embedding",
        provider="primary",
        base_url=settings.embedding_base_url,
        api_key=settings.embedding_api_key,
        model_name=settings.embedding_model,
        priority=1,
        max_qps=20
    ))

    # 可选：添加备用模型（从环境变量）
    if hasattr(settings, "fallback_llm_base_url"):
        model_manager.add_llm_model(ModelConfig(
            name="fallback_llm",
            provider="fallback",
            base_url=settings.fallback_llm_base_url,
            api_key=settings.fallback_llm_api_key,
            model_name=settings.fallback_llm_model,
            priority=2,
            max_qps=5
        ))
