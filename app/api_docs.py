"""API 文档生成配置和示例。"""

API_DESCRIPTION = """
## 🤖 AI Robot 智能客服 API

基于 FastAPI + LangChain RAG + CrewAI 多智能体构建的完整智能客服服务。

### 核心能力

- **智能对话**: 意图识别路由 + RAG 知识问答 + 多智能体协作
- **流式输出**: SSE 实时流式对话，支持逐 token 输出
- **知识库管理**: 多知识库隔离，支持 PDF/Word/Markdown 文档导入
- **稳定性保障**: 重试机制 + 限流保护 + 语义缓存
- **可观测性**: 完整的链路追踪 + 运行指标 + 监控面板

### 认证方式

API 支持可选的基于 API Key 的 RBAC 认证：

- 在请求头中添加 `X-API-Key: your-api-key`
- 三种角色：`viewer` (查看), `editor` (编辑), `admin` (管理员)
- 本地开发时默认无需认证

### 限流说明

- 默认限流：每个 IP 每分钟 60 次请求
- 超出限流返回 HTTP 429
- 监控接口 `/api/v1/stats` 和 `/api/v1/traces` 不受限流限制

### 快速开始

```python
import requests

# 发起对话
response = requests.post(
    "http://localhost:8000/api/v1/chat",
    json={
        "message": "怎么申请退款？",
        "session_id": "user-001"
    }
)
print(response.json())

# 流式对话
import sseclient

response = requests.post(
    "http://localhost:8000/api/v1/chat/stream",
    json={"message": "退货运费谁承担？", "session_id": "user-001"},
    stream=True
)

client = sseclient.SSEClient(response)
for event in client.events():
    data = json.loads(event.data)
    if data['type'] == 'token':
        print(data['content'], end='', flush=True)
```

### 错误码

- `400`: 请求参数错误
- `401`: 未授权（需要有效的 API Key）
- `404`: 资源不存在
- `409`: 资源冲突（如重复的知识库名称）
- `429`: 请求过于频繁（触发限流）
- `500`: 服务器内部错误

### 支持

- 📖 完整文档: [GitHub README](https://github.com/your-repo/airobot)
- 🐛 问题反馈: [GitHub Issues](https://github.com/your-repo/airobot/issues)
- 💬 讨论交流: [GitHub Discussions](https://github.com/your-repo/airobot/discussions)
"""

API_TAGS_METADATA = [
    {
        "name": "对话",
        "description": "智能对话接口，支持同步和流式两种模式",
    },
    {
        "name": "知识库",
        "description": "知识库 CRUD 操作，支持多知识库管理",
    },
    {
        "name": "文档",
        "description": "文档上传、导入、预览和管理",
    },
    {
        "name": "会话",
        "description": "会话历史和消息管理",
    },
    {
        "name": "监控",
        "description": "运行指标、链路追踪和健康检查",
    },
    {
        "name": "系统",
        "description": "系统配置和管理接口",
    },
]

# API 示例
CHAT_EXAMPLES = {
    "知识问答": {
        "summary": "查询退款流程",
        "value": {
            "message": "怎么申请退款？",
            "session_id": "user-001"
        }
    },
    "订单查询": {
        "summary": "查询订单状态",
        "value": {
            "message": "查询订单 ORD123456",
            "session_id": "user-001"
        }
    },
    "多轮对话": {
        "summary": "追问上文",
        "value": {
            "message": "那运费谁承担？",
            "session_id": "user-001"
        }
    },
}

INGEST_EXAMPLES = {
    "Markdown文件": {
        "summary": "上传 Markdown 知识库文件",
        "description": "将 .md 文件作为 multipart/form-data 上传",
    },
    "PDF文档": {
        "summary": "上传 PDF 文档",
        "description": "支持多页 PDF 文件解析和分块",
    },
}
