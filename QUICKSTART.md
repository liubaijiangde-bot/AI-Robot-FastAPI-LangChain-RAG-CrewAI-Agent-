# 🚀 AI Robot 快速启动指南（全新功能版）

> 5 分钟完整体验所有新功能！

---

## ✅ 前置检查

```bash
# 1. 检查 Python 版本（需要 3.10+）
python --version

# 2. 检查虚拟环境
.\.venv\Scripts\Activate.ps1  # Windows
# source .venv/bin/activate    # Linux/Mac
```

---

## 📦 安装依赖（首次运行）

```bash
# 核心依赖（必须）
pip install -r requirements.txt

# 新功能依赖（推荐）
pip install pyjwt passlib[bcrypt] prometheus-client

# 性能测试（可选）
pip install locust
```

---

## ⚡ 一键启动

```bash
# Windows
.\start.ps1

# 服务会自动：
# ✅ 检查配置文件
# ✅ 启动服务
# ✅ 打开浏览器
```

---

## 🎨 功能体验清单

### 1. 用户聊天界面（全新 ✨）

**访问**: http://localhost:8000/chat.html

**功能测试**:
- 输入"怎么申请退款？"（知识问答）
- 输入"查询订单 ORD123456"（订单查询）
- 输入"你好"（闲聊）

**特色**:
- ✅ SSE 流式输出
- ✅ 意图标签显示
- ✅ 缓存命中提示
- ✅ 来源引用展示

---

### 2. 管理后台（全新 ✨）

**访问**: http://localhost:8000/admin.html

**功能测试**:
```
1. 查看统计卡片（知识库/分块/文档/请求数）
2. 创建新知识库
3. 上传文档（拖拽上传）
4. 切换知识库
5. 导航到监控面板
```

---

### 3. 用户认证（全新 ✨）

#### 测试登录

```bash
# 使用演示账号登录
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "admin@example.com",
    "password": "admin123"
  }'

# 返回 access_token 和 refresh_token
```

**演示账号**:
| 邮箱 | 密码 | 角色 |
|------|------|------|
| admin@example.com | admin123 | 管理员 |
| alice@example.com | alice123 | 编辑者 |
| bob@example.com | bob123 | 普通用户 |

#### 测试受保护接口

```bash
# 使用令牌访问
curl http://localhost:8000/api/v1/knowledge-bases \
  -H "Authorization: Bearer <your_access_token>"
```

---

### 4. 批量导入（全新 ✨）

#### 准备测试文件

```bash
# 创建测试目录
mkdir E:\test_docs
# 放入一些 PDF/DOCX/MD 文件
```

#### 启动批量导入

```bash
curl -X POST http://localhost:8000/api/v1/batch/import-directory \
  -H "Content-Type: application/json" \
  -d '{
    "kb_id": "你的知识库ID",
    "directory": "E:/test_docs",
    "recursive": true
  }'

# 返回 task_id
```

#### 查询进度

```bash
curl http://localhost:8000/api/v1/batch/tasks/<task_id>

# 返回进度、成功数、失败数
```

---

### 5. 数据导出（全新 ✨）

```bash
# 导出会话列表（CSV）
curl "http://localhost:8000/api/v1/export/sessions?format=csv" -o sessions.csv

# 导出会话消息（JSON）
curl "http://localhost:8000/api/v1/export/sessions/user-001/messages?format=json" -o messages.json

# 导出完整对话（TXT）
curl "http://localhost:8000/api/v1/export/sessions/user-001/history?format=txt" -o conversation.txt

# 打开文件查看
```

---

### 6. 插件系统（全新 ✨）

#### 查看已加载插件

```bash
curl http://localhost:8000/api/v1/plugins/
```

#### 执行天气查询插件

```bash
curl -X POST http://localhost:8000/api/v1/plugins/execute \
  -H "Content-Type: application/json" \
  -d '{
    "name": "weather_query",
    "parameters": {
      "city": "北京",
      "days": 3
    }
  }'

# 返回天气信息（当前为 Mock 数据）
```

#### 创建自定义插件

```python
# 在 app/plugins/ 创建 my_plugin.py
from app.plugins.base import ToolPlugin, ToolMetadata, ToolParameter

class MyPlugin(ToolPlugin):
    @property
    def metadata(self):
        return ToolMetadata(
            name="my_tool",
            description="我的工具"
        )
    
    def execute(self, **kwargs):
        return "Hello from my plugin!"
```

```bash
# 重启服务，插件自动加载
.\stop.ps1
.\start.ps1
```

---

### 7. 国际化（全新 ✨）

#### 测试多语言

```python
from app.services.i18n import i18n, t

# 中文
i18n.set_locale("zh_CN")
print(t("app.welcome"))  # "您好！我是 AI 智能客服..."

# 英文
i18n.set_locale("en_US")
print(t("app.welcome"))  # "Hello! I'm AI Customer Service..."

# 日文
i18n.set_locale("ja_JP")
print(t("app.welcome"))  # "こんにちは！AIカスタマーサービスです..."
```

---

### 8. 性能测试（全新 ✨）

#### 快速压测

```bash
# 运行内置压测工具
python tests/test_performance.py

# 100 个请求，并发 10
# 输出完整性能报告
```

#### Locust 压测（Web UI）

```bash
# 启动 Locust
locust -f tests/locustfile.py --host=http://localhost:8000

# 访问 Web UI
# http://localhost:8089

# 配置：
# - Users: 100
# - Spawn rate: 10
# - 点击 Start Swarming
```

---

### 9. Prometheus 监控（全新 ✨）

#### 查看指标

```bash
# 访问指标端点
curl http://localhost:8000/metrics

# 输出 Prometheus 格式的指标
# 包括：请求数、延迟、缓存命中率、错误率等
```

#### 集成 Grafana

```yaml
# prometheus.yml
scrape_configs:
  - job_name: 'airobot'
    scrape_interval: 15s
    static_configs:
      - targets: ['localhost:8000']
```

---

### 10. Webhook 回调（全新 ✨）

#### 注册 Webhook

```bash
curl -X POST "http://localhost:8000/api/v1/webhooks?event_type=chat.completed&url=https://your-api.com/webhook"
```

#### 测试触发

```bash
# 发起对话，会自动触发 webhook
curl -X POST http://localhost:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"测试webhook","session_id":"test-001"}'

# Webhook 会收到：
# {
#   "event": "chat.completed",
#   "timestamp": "2026-11-16T08:30:45Z",
#   "data": {
#     "session_id": "test-001",
#     "message": "测试webhook",
#     "reply": "...",
#     "intent": "chat"
#   }
# }
```

---

## 📊 监控面板

### 实时监控

访问: http://localhost:8000/dashboard

**查看**:
- 实时请求监控
- 缓存命中率
- P95 延迟
- 意图分布
- 限流统计

---

## 🔄 常用操作

### 查看日志

```bash
# 查看实时日志
tail -f logs/airobot-*.log

# Windows
Get-Content logs\airobot-*.log -Tail 50 -Wait
```

### 查看统计

```bash
curl http://localhost:8000/api/v1/stats | jq .
```

### 查看链路追踪

```bash
curl http://localhost:8000/api/v1/traces | jq .
```

### 查看会话统计

```bash
curl http://localhost:8000/api/v1/sessions/stats | jq .
```

---

## 🛠️ 开发模式

### 启用热重载

```bash
uvicorn app.main:app --reload --port 8000
```

### 运行测试

```bash
# 稳定性测试
python tests/test_stability.py

# 性能测试
python tests/test_performance.py

# Locust 压测
locust -f tests/locustfile.py
```

### 查看 API 文档

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

---

## 🐛 常见问题

### Q: 依赖安装失败？

```bash
# 升级 pip
python -m pip install --upgrade pip

# 使用国内镜像
pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt
```

### Q: 端口被占用？

```bash
# 查看占用 8000 端口的进程
netstat -ano | findstr :8000

# 杀死进程（Windows）
taskkill /PID <进程ID> /F

# 或修改端口
uvicorn app.main:app --port 8001
```

### Q: JWT 认证失败？

```bash
# 检查 .env 配置
# 确保设置了 AIROBOT_JWT_SECRET_KEY

# 或使用开发模式（跳过认证）
# 在 app/main.py 中:
app.state.dev_mode = True
```

### Q: 插件不生效？

```bash
# 检查插件文件命名（必须以 _plugin.py 结尾）
# 例如: weather_plugin.py

# 手动重新加载
curl -X POST http://localhost:8000/api/v1/plugins/weather_query/reload
```

---

## 📚 进阶阅读

完成快速体验后，建议阅读：

1. **完整功能文档** - `改进方向/中优先级功能实现文档.md`
2. **短板分析报告** - `改进方向/项目短板分析与补齐方案.md`
3. **功能总览** - `README_FEATURES.md`
4. **API 文档** - http://localhost:8000/docs

---

## 🎉 完成！

恭喜！你已经体验了 airobot 的所有核心功能。

**下一步建议**:
1. 根据业务需求定制插件
2. 配置生产环境（JWT Secret、数据库等）
3. 集成到你的业务系统
4. 部署到生产环境

需要帮助？查看完整文档或查看日志排查问题。

---

**快速启动指南版本**: v1.0  
**最后更新**: 2026-11-16  
**预计完成时间**: 5 分钟
