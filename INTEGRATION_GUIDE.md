# 🔧 新功能集成指南

> 依赖已安装完成，现在只需 3 步即可启用所有新功能！

---

## ✅ Step 1: 更新 app/main.py

将以下代码添加到 `app/main.py` 中：

### 1.1 在文件开头添加导入

```python
# 在现有导入后添加：

# 新增：认证和租户
from app.middleware.tenant import TenantMiddleware
from app.services.auth_jwt import auth_service

# 新增：多模型管理
from app.services.model_manager import model_manager, init_model_manager_from_config

# 新增：国际化
from app.services.i18n import i18n

# 新增：插件系统
from app.plugins.base import plugin_manager

# 新增：结构化日志
from app.services.logging_config import setup_logging

# 新增：Prometheus 指标
from app.services.metrics import metrics_endpoint

# 新增：API 路由
from app.api.auth import router as auth_router
from app.api.export import router as export_router
from app.api.plugins import router as plugins_router
from app.api.batch import router as batch_router

# 新增：API 文档增强
from app.api_docs import API_DESCRIPTION, API_TAGS_METADATA
```

### 1.2 初始化日志（在创建 app 之前）

```python
# 在 @asynccontextmanager 之前添加：
setup_logging()
```

### 1.3 更新 FastAPI 实例化

```python
# 修改原来的 app = FastAPI(...) 为：
app = FastAPI(
    title="AI Robot 智能客服 API",
    description=API_DESCRIPTION,
    version="1.0.0",
    openapi_tags=API_TAGS_METADATA,
    lifespan=lifespan,
)
```

### 1.4 更新 lifespan 函数

```python
@asynccontextmanager
async def lifespan(_: FastAPI):
    """启动时初始化所有服务"""
    
    # 初始化模型管理器
    init_model_manager_from_config(settings)
    logger.info("模型管理器已初始化")
    
    # 加载插件
    plugin_manager.discover_plugins()
    logger.info(f"已加载 {len(plugin_manager.plugins)} 个插件")
    
    # 加载国际化
    i18n.load_all_locales()
    logger.info(f"已加载语言包: {list(i18n.translations.keys())}")
    
    # 原有的知识库初始化
    select_kb(catalog.active_id)
    sample = BASE_DIR / "data" / "knowledge_base.md"
    if sample.exists() and get_active_kb().chunk_count == 0:
        try:
            get_active_kb().ingest_file(sample)
        except Exception as exc:
            logger.warning("启动时导入示例知识库失败: %s", exc)
    
    yield
```

### 1.5 添加中间件

```python
# 在 @app.middleware("http") 之前添加：

# 租户隔离中间件
app.add_middleware(TenantMiddleware)

# 设置开发模式（生产环境改为 False）
app.state.dev_mode = True
```

### 1.6 注册新的 API 路由

```python
# 在其他路由定义之后添加：

# 注册新的 API 路由
app.include_router(auth_router)
app.include_router(export_router)
app.include_router(plugins_router)
app.include_router(batch_router)
```

### 1.7 添加新的端点

```python
# 在现有路由后添加：

@app.get("/")
def root():
    """重定向到聊天界面"""
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/chat.html")


@app.get("/chat.html")
def chat_ui():
    """用户聊天界面"""
    html = (BASE_DIR / "app" / "static" / "chat.html").read_text(encoding="utf-8")
    return HTMLResponse(html)


@app.get("/admin.html")
def admin_ui():
    """管理后台"""
    html = (BASE_DIR / "app" / "static" / "admin.html").read_text(encoding="utf-8")
    return HTMLResponse(html)


@app.get("/metrics")
def metrics():
    """Prometheus 指标端点"""
    return metrics_endpoint()


@app.get("/api/v1/sessions")
def list_sessions(user_id: str = None, _auth=Depends(require_role)):
    """列出会话"""
    from app.services.session_store import session_store
    return session_store.list_sessions(user_id)


@app.get("/api/v1/sessions/{session_id}/messages")
def get_session_messages(session_id: str, _auth=Depends(require_role)):
    """获取会话消息"""
    from app.services.session_store import session_store
    return session_store.get_messages(session_id)


@app.delete("/api/v1/sessions/{session_id}")
def delete_session(session_id: str, _auth=Depends(require_editor)):
    """删除会话"""
    from app.services.session_store import session_store
    session_store.delete_session(session_id)
    return {"deleted": True}


@app.get("/api/v1/sessions/stats")
def session_stats(_auth=Depends(require_role)):
    """会话统计"""
    from app.services.session_store import session_store
    return session_store.get_session_stats()
```

---

## ✅ Step 2: 更新 .env 配置

在 `.env` 文件末尾添加：

```ini
# ==================== 新功能配置 ====================

# JWT 认证（生产环境必须修改！）
AIROBOT_JWT_SECRET_KEY=change-this-to-a-random-secret-key-in-production

# 备用模型（可选，用于负载均衡和降级）
# AIROBOT_FALLBACK_LLM_BASE_URL=http://localhost:11434/v1
# AIROBOT_FALLBACK_LLM_API_KEY=ollama
# AIROBOT_FALLBACK_LLM_MODEL=qwen2.5:1.5b

# 会话存储
AIROBOT_SESSION_BACKEND=sqlite

# 日志配置
AIROBOT_LOG_LEVEL=INFO
AIROBOT_LOG_FORMAT=json

# 默认语言
AIROBOT_DEFAULT_LOCALE=zh_CN
```

---

## ✅ Step 3: 重启服务并测试

```bash
# 停止服务
.\stop.ps1

# 启动服务
.\start.ps1

# 或手动启动
uvicorn app.main:app --reload --port 8000
```

---

## 🎉 验证新功能

### 1. 访问新界面

```bash
# 打开浏览器访问
http://localhost:8000/                # 自动跳转到聊天界面
http://localhost:8000/chat.html       # 用户聊天
http://localhost:8000/admin.html      # 管理后台
http://localhost:8000/docs            # API 文档
http://localhost:8000/metrics         # Prometheus 指标
```

### 2. 测试认证 API

```powershell
# 登录
$loginBody = @{
    email = "admin@example.com"
    password = "admin123"
} | ConvertTo-Json

$response = Invoke-RestMethod -Uri http://localhost:8000/api/v1/auth/login `
    -Method Post -Body $loginBody -ContentType "application/json"

$token = $response.access_token
Write-Host "Token: $token"

# 使用令牌访问
Invoke-RestMethod http://localhost:8000/api/v1/knowledge-bases `
    -Headers @{ Authorization = "Bearer $token" }
```

### 3. 测试插件系统

```powershell
# 列出插件
Invoke-RestMethod http://localhost:8000/api/v1/plugins/

# 执行天气插件
$pluginBody = @{
    name = "weather_query"
    parameters = @{
        city = "北京"
    }
} | ConvertTo-Json

Invoke-RestMethod -Uri http://localhost:8000/api/v1/plugins/execute `
    -Method Post -Body $pluginBody -ContentType "application/json"
```

### 4. 测试数据导出

```powershell
# 导出会话列表
curl "http://localhost:8000/api/v1/export/sessions?format=csv" -o sessions.csv

# 打开查看
notepad sessions.csv
```

### 5. 运行性能测试

```powershell
# 快速压测
python tests\test_performance.py

# Locust Web UI
locust -f tests\locustfile.py --host=http://localhost:8000
# 访问 http://localhost:8089
```

---

## 🐛 常见问题排查

### 问题 1: 导入错误

```
ModuleNotFoundError: No module named 'app.api'
```

**解决**：创建 `app/api/__init__.py` 文件

```bash
New-Item -Path "app\api" -ItemType Directory -Force
New-Item -Path "app\api\__init__.py" -ItemType File -Force
```

### 问题 2: 插件未加载

```
没有找到任何插件
```

**解决**：创建 `app/plugins/__init__.py` 文件

```bash
New-Item -Path "app\plugins" -ItemType Directory -Force
New-Item -Path "app\plugins\__init__.py" -ItemType File -Force
```

### 问题 3: 语言包不存在

```
FileNotFoundError: locales/zh_CN.json
```

**解决**：创建 locales 目录，首次运行时会自动生成语言包

```bash
New-Item -Path "locales" -ItemType Directory -Force
```

### 问题 4: JWT Secret 未设置

**警告**：生产环境必须设置随机的 Secret Key

```bash
# 生成随机密钥（PowerShell）
$bytes = New-Object Byte[] 32
[Security.Cryptography.RNGCryptoServiceProvider]::Create().GetBytes($bytes)
$secret = [Convert]::ToBase64String($bytes)
Write-Host "AIROBOT_JWT_SECRET_KEY=$secret"

# 复制输出到 .env 文件
```

---

## 📊 功能验证清单

完成集成后，确认以下功能正常：

- [ ] ✅ 服务正常启动，无错误日志
- [ ] ✅ 访问 http://localhost:8000/ 能看到聊天界面
- [ ] ✅ 访问 http://localhost:8000/admin.html 能看到管理后台
- [ ] ✅ 访问 http://localhost:8000/docs 能看到完整 API 文档
- [ ] ✅ 登录 API 能返回 token
- [ ] ✅ 插件列表显示 weather_query
- [ ] ✅ 执行插件能返回结果
- [ ] ✅ 导出接口能下载 CSV 文件
- [ ] ✅ Prometheus 指标端点有数据
- [ ] ✅ 性能测试脚本能正常运行

---

## 🎯 下一步

所有功能集成完成后，你可以：

1. **定制前端** - 修改 `app/static/chat.html` 和 `admin.html`
2. **开发插件** - 在 `app/plugins/` 创建自定义工具
3. **配置多模型** - 在 `.env` 添加备用模型实现负载均衡
4. **部署生产** - 关闭开发模式，配置数据库和 Redis
5. **监控告警** - 配置 Prometheus + Grafana 仪表板

---

## 📚 完整文档

- **QUICKSTART.md** - 5分钟快速体验指南
- **README_FEATURES.md** - 功能升级完整报告
- **改进方向/中优先级功能实现文档.md** - 详细功能说明
- **API 文档** - http://localhost:8000/docs

---

**集成指南版本**: v1.0  
**最后更新**: 2026-11-16  
**预计完成时间**: 10 分钟

需要帮助？查看日志文件 `logs/airobot-*.log` 或访问 API 文档。
