# 🔧 环境变量完整配置指南

> 本文档详细说明所有环境变量的配置方法和最佳实践

---

## 📋 目录

1. [快速配置](#快速配置)
2. [核心配置](#核心配置)
3. [数据库配置](#数据库配置)
4. [模型配置](#模型配置)
5. [功能开关](#功能开关)
6. [高级配置](#高级配置)
7. [生产环境配置](#生产环境配置)

---

## 🚀 快速配置

### 方式 1: 使用示例文件

```bash
# 复制示例文件
cp .env.example .env

# 编辑配置
notepad .env  # Windows
# 或 nano .env  # Linux/Mac
```

### 方式 2: 使用一键配置脚本

```powershell
# 运行集成脚本会自动配置
.\integrate.ps1
```

---

## ⚙️ 核心配置

### 1. 基础配置

```ini
# ==================== 基础配置 ====================

# 应用名称
APP_NAME=AI Robot

# 运行环境 (development/production)
ENVIRONMENT=development

# 日志级别 (DEBUG/INFO/WARNING/ERROR)
AIROBOT_LOG_LEVEL=INFO

# 日志格式 (text/json)
AIROBOT_LOG_FORMAT=json
```

### 2. JWT 认证配置

```ini
# ==================== JWT 认证 ====================

# JWT 密钥（生产环境必须修改！）
# 生成方法见下文"安全密钥生成"
AIROBOT_JWT_SECRET_KEY=your-secret-key-change-this-in-production

# JWT 访问令牌过期时间（分钟）
AIROBOT_JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30

# JWT 刷新令牌过期时间（天）
AIROBOT_JWT_REFRESH_TOKEN_EXPIRE_DAYS=7
```

#### 🔐 安全密钥生成

**PowerShell（Windows）：**
```powershell
# 生成随机密钥
$bytes = New-Object Byte[] 32
[Security.Cryptography.RNGCryptoServiceProvider]::Create().GetBytes($bytes)
$secret = [Convert]::ToBase64String($bytes)
Write-Host "AIROBOT_JWT_SECRET_KEY=$secret"
```

**Python：**
```bash
python -c "import secrets; print('AIROBOT_JWT_SECRET_KEY=' + secrets.token_urlsafe(32))"
```

**Linux/Mac：**
```bash
openssl rand -base64 32
```

---

## 💾 数据库配置

### 选项 1: SQLite（默认，适合开发）

```ini
# ==================== 数据库配置 ====================

# 数据库类型
DATABASE_TYPE=sqlite

# SQLite 文件路径
DATABASE_URL=sqlite:///./airobot.db

# 会话存储
AIROBOT_SESSION_BACKEND=sqlite
```

**初始化 SQLite 数据库：**
```bash
# Windows
sqlite3 airobot.db < database\init_sqlite.sql

# Linux/Mac
sqlite3 airobot.db < database/init_sqlite.sql
```

### 选项 2: PostgreSQL（推荐用于生产）

```ini
# ==================== 数据库配置 ====================

# 数据库类型
DATABASE_TYPE=postgresql

# PostgreSQL 连接字符串
DATABASE_URL=postgresql://username:password@localhost:5432/airobot

# 连接池配置
DATABASE_POOL_SIZE=10
DATABASE_MAX_OVERFLOW=20

# 会话存储
AIROBOT_SESSION_BACKEND=postgresql
```

**初始化 PostgreSQL 数据库：**
```bash
# 1. 创建数据库
createdb airobot

# 2. 执行初始化脚本
psql -d airobot -f database/init_postgresql.sql

# 或者在 psql 中执行
psql -U postgres
CREATE DATABASE airobot;
\c airobot
\i database/init_postgresql.sql
```

### 选项 3: MySQL/MariaDB

```ini
# ==================== 数据库配置 ====================

# 数据库类型
DATABASE_TYPE=mysql

# MySQL 连接字符串
DATABASE_URL=mysql+pymysql://username:password@localhost:3306/airobot?charset=utf8mb4
```

---

## 🤖 模型配置

### 方式 1: 阿里云 DashScope（推荐）

```ini
# ==================== 主模型配置 ====================

# LLM 模型
AIROBOT_LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
AIROBOT_LLM_API_KEY=sk-your-dashscope-api-key
AIROBOT_LLM_MODEL=qwen-plus

# Embedding 模型
AIROBOT_EMBEDDING_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
AIROBOT_EMBEDDING_API_KEY=sk-your-dashscope-api-key
AIROBOT_EMBEDDING_MODEL=text-embedding-v4
```

**获取 API Key：**
1. 访问 https://dashscope.console.aliyun.com/
2. 注册/登录阿里云账号
3. 在控制台创建 API Key

### 方式 2: 本地 Ollama（免费）

```ini
# ==================== 主模型配置 ====================

# LLM 模型
AIROBOT_LLM_BASE_URL=http://localhost:11434/v1
AIROBOT_LLM_API_KEY=ollama
AIROBOT_LLM_MODEL=qwen2.5:1.5b

# Embedding 模型
AIROBOT_EMBEDDING_BASE_URL=http://localhost:11434/v1
AIROBOT_EMBEDDING_API_KEY=ollama
AIROBOT_EMBEDDING_MODEL=nomic-embed-text
```

**安装 Ollama：**
```bash
# 1. 下载安装 Ollama
# https://ollama.com/

# 2. 拉取模型
ollama pull qwen2.5:1.5b
ollama pull nomic-embed-text
```

### 方式 3: OpenAI

```ini
# ==================== 主模型配置 ====================

# LLM 模型
AIROBOT_LLM_BASE_URL=https://api.openai.com/v1
AIROBOT_LLM_API_KEY=sk-your-openai-api-key
AIROBOT_LLM_MODEL=gpt-4

# Embedding 模型
AIROBOT_EMBEDDING_BASE_URL=https://api.openai.com/v1
AIROBOT_EMBEDDING_API_KEY=sk-your-openai-api-key
AIROBOT_EMBEDDING_MODEL=text-embedding-3-small
```

### 备用模型配置（可选）

```ini
# ==================== 备用模型配置 ====================

# 备用 LLM（用于负载均衡和降级）
AIROBOT_FALLBACK_LLM_BASE_URL=http://localhost:11434/v1
AIROBOT_FALLBACK_LLM_API_KEY=ollama
AIROBOT_FALLBACK_LLM_MODEL=qwen2.5:1.5b

# 备用 Embedding
AIROBOT_FALLBACK_EMBEDDING_BASE_URL=http://localhost:11434/v1
AIROBOT_FALLBACK_EMBEDDING_API_KEY=ollama
AIROBOT_FALLBACK_EMBEDDING_MODEL=nomic-embed-text
```

---

## 🎛️ 功能开关

### RAG 检索配置

```ini
# ==================== RAG 配置 ====================

# 混合检索开关
AIROBOT_HYBRID_ENABLED=true

# 向量检索 TopK
AIROBOT_VECTOR_TOP_K=10

# BM25 检索 TopK
AIROBOT_BM25_TOP_K=10

# RRF 融合后 TopK
AIROBOT_FUSION_TOP_K=5

# 最终返回 TopK
AIROBOT_TOP_K=3

# 重排开关
AIROBOT_RERANK_ENABLED=true

# 重排模型
AIROBOT_RERANK_MODEL=BAAI/bge-reranker-base

# 分块大小
AIROBOT_CHUNK_SIZE=400

# 分块重叠
AIROBOT_CHUNK_OVERLAP=80
```

### 向量数据库配置

```ini
# ==================== 向量数据库 ====================

# 向量存储类型 (inmemory/milvus/chroma)
AIROBOT_VECTOR_STORE=inmemory

# === Milvus 配置（如果使用） ===
AIROBOT_MILVUS_URI=http://localhost:19530
AIROBOT_MILVUS_TOKEN=
AIROBOT_MILVUS_COLLECTION=airobot_vectors
AIROBOT_MILVUS_RESET_ON_START=false
```

### 缓存配置

```ini
# ==================== 语义缓存 ====================

# 缓存开关
AIROBOT_CACHE_ENABLED=true

# 余弦相似度阈值
AIROBOT_CACHE_THRESHOLD=0.75

# 词面重叠阈值
AIROBOT_CACHE_LEXICAL_THRESHOLD=0.5

# 缓存最大条目数
AIROBOT_CACHE_MAX_ENTRIES=1000
```

### 限流配置

```ini
# ==================== 限流配置 ====================

# 限流开关
AIROBOT_RATELIMIT_ENABLED=true

# 每分钟请求数限制
AIROBOT_RATELIMIT_PER_MINUTE=60
```

### 会话记忆配置

```ini
# ==================== 会话记忆 ====================

# 保留最近 N 轮对话
AIROBOT_MEMORY_MAX_TURNS=10

# 生成时带入最近 N 轮
AIROBOT_MEMORY_RETRIEVE_TURNS=3
```

### 多智能体配置

```ini
# ==================== CrewAI 配置 ====================

# 是否优先使用 CrewAI
AIROBOT_USE_CREW=true
```

---

## 🔌 高级配置

### 国际化配置

```ini
# ==================== 国际化 ====================

# 默认语言 (zh_CN/en_US/ja_JP)
AIROBOT_DEFAULT_LOCALE=zh_CN

# 自动检测用户语言
AIROBOT_AUTO_DETECT_LANGUAGE=true
```

### Webhook 配置

```ini
# ==================== Webhook ====================

# Webhook 超时时间（秒）
AIROBOT_WEBHOOK_TIMEOUT=10

# Webhook 重试次数
AIROBOT_WEBHOOK_RETRY_COUNT=3
```

### API 密钥配置（RBAC）

```ini
# ==================== API 密钥 ====================

# 管理员 API Key
AIROBOT_ADMIN_API_KEY=admin-key-change-this

# 编辑者 API Key
AIROBOT_EDITOR_API_KEY=editor-key-change-this

# 查看者 API Key
AIROBOT_VIEWER_API_KEY=viewer-key-change-this

# 留空则不启用 API Key 认证
```

---

## 🌐 生产环境配置

### 完整的生产环境 .env 示例

```ini
# ==================== 生产环境配置 ====================

# 基础配置
ENVIRONMENT=production
APP_NAME=AI Robot
AIROBOT_LOG_LEVEL=INFO
AIROBOT_LOG_FORMAT=json

# JWT 认证（必须修改！）
AIROBOT_JWT_SECRET_KEY=VGhpcyBpcyBhIHZlcnkgc2VjdXJlIHJhbmRvbSBrZXk=
AIROBOT_JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30
AIROBOT_JWT_REFRESH_TOKEN_EXPIRE_DAYS=7

# PostgreSQL 数据库
DATABASE_TYPE=postgresql
DATABASE_URL=postgresql://airobot_user:SecureP@ssw0rd@db.example.com:5432/airobot
DATABASE_POOL_SIZE=20
DATABASE_MAX_OVERFLOW=40

# 阿里云 DashScope
AIROBOT_LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
AIROBOT_LLM_API_KEY=sk-prod-key-xxxxxxxxxx
AIROBOT_LLM_MODEL=qwen-plus

AIROBOT_EMBEDDING_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
AIROBOT_EMBEDDING_API_KEY=sk-prod-key-xxxxxxxxxx
AIROBOT_EMBEDDING_MODEL=text-embedding-v4

# Milvus 向量数据库
AIROBOT_VECTOR_STORE=milvus
AIROBOT_MILVUS_URI=http://milvus.example.com:19530
AIROBOT_MILVUS_TOKEN=your-milvus-token
AIROBOT_MILVUS_COLLECTION=airobot_prod
AIROBOT_MILVUS_RESET_ON_START=false

# 功能配置
AIROBOT_HYBRID_ENABLED=true
AIROBOT_RERANK_ENABLED=true
AIROBOT_CACHE_ENABLED=true
AIROBOT_RATELIMIT_ENABLED=true
AIROBOT_RATELIMIT_PER_MINUTE=100

# API 密钥（启用认证）
AIROBOT_ADMIN_API_KEY=admin-prod-key-xxxxxxxxxx
AIROBOT_EDITOR_API_KEY=editor-prod-key-xxxxxxxxxx
AIROBOT_VIEWER_API_KEY=viewer-prod-key-xxxxxxxxxx

# 会话存储
AIROBOT_SESSION_BACKEND=postgresql

# 国际化
AIROBOT_DEFAULT_LOCALE=zh_CN
```

---

## 🔍 配置验证

### 验证配置是否正确

```powershell
# 1. 检查 .env 文件
Get-Content .env

# 2. 运行验证脚本
.\verify_integration.ps1

# 3. 启动服务并查看日志
.\start.ps1

# 4. 测试健康检查
Invoke-RestMethod http://localhost:8000/health
```

---

## 🛠️ 配置工具

### 环境变量加载顺序

1. 系统环境变量
2. `.env` 文件
3. `.env.local` 文件（优先级最高）
4. 代码中的默认值

### 创建 .env.local（本地覆盖）

```bash
# .env.local 不会被 git 追踪
# 用于本地开发时覆盖 .env 中的配置

AIROBOT_LLM_API_KEY=my-local-key
AIROBOT_LOG_LEVEL=DEBUG
```

---

## 📚 相关文档

- **数据库脚本**: `database/init_postgresql.sql`, `database/init_sqlite.sql`
- **集成指南**: `INTEGRATION_GUIDE.md`
- **快速启动**: `QUICKSTART.md`

---

## ❓ 常见问题

### Q: JWT Secret Key 必须修改吗？

**A:** 开发环境可以使用默认值，但生产环境**必须修改**为随机密钥，否则有安全风险。

### Q: 数据库连接失败怎么办？

**A:** 检查以下几点：
1. 数据库服务是否启动
2. 连接字符串是否正确
3. 用户名密码是否正确
4. 防火墙是否允许连接
5. 数据库是否已初始化

### Q: 向量数据库用哪个？

**A:** 
- 开发/小规模: **inmemory**（零配置）
- 中等规模: **SQLite**（持久化）
- 生产环境: **Milvus/Chroma**（专业向量数据库）

### Q: 如何切换模型？

**A:** 修改 `.env` 中的模型配置，重启服务即可。支持热切换备用模型。

---

**配置指南版本**: v1.0  
**最后更新**: 2026-11-16  
**维护者**: AI Robot Team
