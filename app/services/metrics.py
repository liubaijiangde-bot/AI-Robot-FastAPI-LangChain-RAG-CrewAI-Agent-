"""Prometheus 监控指标导出。"""
from prometheus_client import Counter, Gauge, Histogram, generate_latest, CONTENT_TYPE_LATEST
from fastapi import Response
import time

# 请求计数器
request_counter = Counter(
    'airobot_requests_total',
    'Total number of requests',
    ['method', 'endpoint', 'status']
)

# 意图分布
intent_counter = Counter(
    'airobot_intent_total',
    'Total number of requests by intent',
    ['intent']
)

# 缓存命中
cache_counter = Counter(
    'airobot_cache_total',
    'Total number of cache lookups',
    ['result']
)

# 限流拦截
ratelimit_counter = Counter(
    'airobot_ratelimit_blocked_total',
    'Total number of rate-limited requests'
)

# 响应延迟直方图
response_histogram = Histogram(
    'airobot_response_duration_seconds',
    'Response duration in seconds',
    ['endpoint'],
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0]
)

# 知识库指标
kb_chunks_gauge = Gauge(
    'airobot_knowledge_base_chunks',
    'Number of chunks in knowledge base'
)

kb_count_gauge = Gauge(
    'airobot_knowledge_bases_total',
    'Total number of knowledge bases'
)

# LLM 调用
llm_call_counter = Counter(
    'airobot_llm_calls_total',
    'Total number of LLM API calls',
    ['model', 'status']
)

llm_duration_histogram = Histogram(
    'airobot_llm_duration_seconds',
    'LLM API call duration in seconds',
    ['model'],
    buckets=[0.5, 1.0, 2.0, 5.0, 10.0, 30.0]
)

# 检索指标
retrieval_histogram = Histogram(
    'airobot_retrieval_duration_seconds',
    'Retrieval duration in seconds',
    ['method'],
    buckets=[0.01, 0.05, 0.1, 0.5, 1.0, 2.0]
)

# 流式首字延迟（TTFT）
ttft_histogram = Histogram(
    'airobot_first_token_duration_seconds',
    'Time to first token in seconds',
    ['intent'],
    buckets=[0.1, 0.3, 0.5, 1.0, 2.0, 5.0, 10.0]
)

# 安全护栏拦截计数
guardrail_blocked_counter = Counter(
    'airobot_guardrail_blocked_total',
    'Total number of requests blocked by input guardrails'
)

# 输出 Token 估算计数
output_tokens_counter = Counter(
    'airobot_output_tokens_total',
    'Total number of generated output tokens/chunks',
    ['model']
)


def metrics_endpoint():
    """Prometheus 指标端点。"""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


class MetricsMiddleware:
    """记录请求指标的中间件。"""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope["method"]
        path = scope["path"]

        start_time = time.time()

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status = message["status"]
                duration = time.time() - start_time

                request_counter.labels(method=method, endpoint=path, status=status).inc()
                response_histogram.labels(endpoint=path).observe(duration)

            await send(message)

        await self.app(scope, receive, send_wrapper)
