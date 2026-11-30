-- AI Robot 数据库初始化脚本 (SQLite 版本)
-- 适用于: SQLite 3.35+
-- 创建时间: 2026-11-16
-- 说明: 轻量级版本，适合开发和小规模部署

-- ============================================================
-- 1. 租户和用户表
-- ============================================================

-- 租户表
CREATE TABLE IF NOT EXISTS tenants (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
    name TEXT NOT NULL UNIQUE,
    display_name TEXT,
    description TEXT,
    is_active INTEGER DEFAULT 1,
    max_users INTEGER DEFAULT 100,
    max_storage_mb INTEGER DEFAULT 10240,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 用户表
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
    tenant_id TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    username TEXT NOT NULL,
    full_name TEXT,
    password_hash TEXT NOT NULL,
    role TEXT DEFAULT 'user' CHECK(role IN ('admin', 'editor', 'user', 'viewer')),
    is_active INTEGER DEFAULT 1,
    last_login TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_users_tenant ON users(tenant_id);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);

-- 刷新令牌表
CREATE TABLE IF NOT EXISTS refresh_tokens (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
    user_id TEXT NOT NULL,
    token TEXT NOT NULL UNIQUE,
    expires_at TIMESTAMP NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user ON refresh_tokens(user_id);
CREATE INDEX IF NOT EXISTS idx_refresh_tokens_token ON refresh_tokens(token);

-- ============================================================
-- 2. 知识库表
-- ============================================================

-- 知识库表
CREATE TABLE IF NOT EXISTS knowledge_bases (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
    tenant_id TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT,
    chunk_count INTEGER DEFAULT 0,
    is_active INTEGER DEFAULT 1,
    created_by TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE,
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL,
    UNIQUE(tenant_id, name)
);

CREATE INDEX IF NOT EXISTS idx_kb_tenant ON knowledge_bases(tenant_id);

-- 文档表
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
    knowledge_base_id TEXT NOT NULL,
    file_name TEXT NOT NULL,
    file_path TEXT NOT NULL,
    file_size INTEGER,
    file_type TEXT,
    sha256 TEXT,
    status TEXT DEFAULT 'uploaded' CHECK(status IN ('uploaded', 'processing', 'indexed', 'failed', 'deleted')),
    chunk_count INTEGER DEFAULT 0,
    error_message TEXT,
    uploaded_by TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (knowledge_base_id) REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    FOREIGN KEY (uploaded_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_docs_kb ON documents(knowledge_base_id);
CREATE INDEX IF NOT EXISTS idx_docs_status ON documents(status);

-- ============================================================
-- 3. 会话和消息表
-- ============================================================

-- 会话表
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
    session_id TEXT NOT NULL UNIQUE,
    user_id TEXT,
    tenant_id TEXT NOT NULL,
    knowledge_base_id TEXT,
    metadata TEXT,
    message_count INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE,
    FOREIGN KEY (knowledge_base_id) REFERENCES knowledge_bases(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_tenant ON sessions(tenant_id);
CREATE INDEX IF NOT EXISTS idx_sessions_session_id ON sessions(session_id);

-- 消息表
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
    session_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('user', 'assistant', 'system')),
    content TEXT NOT NULL,
    metadata TEXT,
    tokens INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, created_at DESC);

-- ============================================================
-- 4. 批量导入任务表
-- ============================================================

CREATE TABLE IF NOT EXISTS import_tasks (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
    tenant_id TEXT NOT NULL,
    knowledge_base_id TEXT NOT NULL,
    created_by TEXT,
    status TEXT DEFAULT 'pending' CHECK(status IN ('pending', 'running', 'completed', 'failed', 'cancelled')),
    total_files INTEGER DEFAULT 0,
    processed_files INTEGER DEFAULT 0,
    failed_files INTEGER DEFAULT 0,
    total_chunks INTEGER DEFAULT 0,
    progress REAL DEFAULT 0,
    error_messages TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE,
    FOREIGN KEY (knowledge_base_id) REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_import_tasks_kb ON import_tasks(knowledge_base_id);
CREATE INDEX IF NOT EXISTS idx_import_tasks_status ON import_tasks(status);

-- ============================================================
-- 5. 插件和配置表
-- ============================================================

CREATE TABLE IF NOT EXISTS plugins (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
    name TEXT NOT NULL UNIQUE,
    display_name TEXT,
    description TEXT,
    version TEXT,
    category TEXT,
    is_enabled INTEGER DEFAULT 1,
    config TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS system_configs (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
    key TEXT NOT NULL UNIQUE,
    value TEXT,
    description TEXT,
    is_public INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================
-- 6. 审计日志表
-- ============================================================

CREATE TABLE IF NOT EXISTS audit_logs (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
    tenant_id TEXT,
    user_id TEXT,
    action TEXT NOT NULL,
    resource_type TEXT,
    resource_id TEXT,
    details TEXT,
    ip_address TEXT,
    user_agent TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_tenant ON audit_logs(tenant_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_logs(user_id, created_at DESC);

-- ============================================================
-- 7. 触发器（自动更新 updated_at）
-- ============================================================

CREATE TRIGGER IF NOT EXISTS update_tenants_updated_at
AFTER UPDATE ON tenants
BEGIN
    UPDATE tenants SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS update_users_updated_at
AFTER UPDATE ON users
BEGIN
    UPDATE users SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS update_knowledge_bases_updated_at
AFTER UPDATE ON knowledge_bases
BEGIN
    UPDATE knowledge_bases SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS update_documents_updated_at
AFTER UPDATE ON documents
BEGIN
    UPDATE documents SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS update_sessions_updated_at
AFTER UPDATE ON sessions
BEGIN
    UPDATE sessions SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

-- ============================================================
-- 8. 插入初始数据
-- ============================================================

-- 插入默认租户
INSERT OR IGNORE INTO tenants (id, name, display_name, description) VALUES
    ('tenant_default', 'default', '默认租户', '系统默认租户'),
    ('tenant_demo', 'demo_company', '演示公司', '演示用的公司租户');

-- 插入默认用户
-- 密码: admin123, alice123, bob123（已用 bcrypt 加密）
INSERT OR IGNORE INTO users (id, tenant_id, email, username, full_name, password_hash, role) VALUES
    ('user_admin', 'tenant_default',
     'admin@example.com', 'admin', '系统管理员',
     '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LvKj.KM8rGnJQVrWe', 'admin'),
    ('user_alice', 'tenant_demo',
     'alice@example.com', 'alice', 'Alice Wang',
     '$2b$12$8X8QFvF2YvzqZ9C7fJ3iF.YvQk9xE3YzM6fL4jK5hG9iN2mP1qR6u', 'editor'),
    ('user_bob', 'tenant_demo',
     'bob@example.com', 'bob', 'Bob Li',
     '$2b$12$9Y9QGwG3ZwArA0D8gK4jG.ZwRl0yF4ZAP7gM5kL6iH0jO3nQ2rS7v', 'user');

-- 插入默认知识库
INSERT OR IGNORE INTO knowledge_bases (id, tenant_id, name, description, created_by) VALUES
    ('kb_default', 'tenant_default', '默认知识库', '系统默认知识库', 'user_admin'),
    ('kb_product', 'tenant_demo', '产品手册', '产品使用手册知识库', 'user_alice'),
    ('kb_faq', 'tenant_demo', 'FAQ', '常见问题解答', 'user_alice');

-- 插入示例会话
INSERT OR IGNORE INTO sessions (id, session_id, user_id, tenant_id, knowledge_base_id, metadata) VALUES
    ('session_001', 'demo-session-001', 'user_alice', 'tenant_demo', 'kb_product',
     '{"source": "web", "device": "desktop"}'),
    ('session_002', 'demo-session-002', 'user_bob', 'tenant_demo', 'kb_faq',
     '{"source": "mobile", "device": "ios"}');

-- 插入示例消息
INSERT OR IGNORE INTO messages (session_id, role, content, metadata, tokens) VALUES
    ('session_001', 'user', '怎么申请退款？', '{"intent": "knowledge"}', 10),
    ('session_001', 'assistant', '您可以通过以下步骤申请退款：1. 登录账户 2. 进入订单页面 3. 选择需要退款的订单 4. 点击申请退款按钮',
     '{"intent": "knowledge", "sources": ["product_manual.pdf#3"]}', 45),
    ('session_001', 'user', '需要多久处理？', '{"intent": "knowledge"}', 8),
    ('session_001', 'assistant', '一般3-5个工作日内处理完成。',
     '{"intent": "knowledge"}', 20),
    ('session_002', 'user', '你好', '{"intent": "chat"}', 5),
    ('session_002', 'assistant', '您好！我是 AI 智能客服，有什么可以帮助您的吗？',
     '{"intent": "chat"}', 25);

-- 更新会话消息计数
UPDATE sessions SET message_count = (
    SELECT COUNT(*) FROM messages WHERE messages.session_id = sessions.id
);

-- 插入示例插件配置
INSERT OR IGNORE INTO plugins (name, display_name, description, version, category, is_enabled, config) VALUES
    ('weather_query', '天气查询', '查询指定城市的天气信息', '1.0.0', 'utility', 1,
     '{"api_key": "", "default_days": 1}'),
    ('calculator', '计算器', '执行数学计算', '1.0.0', 'utility', 1,
     '{"max_expression_length": 1000}');

-- 插入系统配置
INSERT OR IGNORE INTO system_configs (key, value, description, is_public) VALUES
    ('app_name', '"AI Robot"', '应用名称', 1),
    ('app_version', '"2.0.0"', '应用版本', 1),
    ('max_upload_size_mb', '20', '最大上传文件大小（MB）', 1),
    ('default_language', '"zh_CN"', '默认语言', 1),
    ('enable_registration', 'true', '是否允许用户注册', 0);

-- ============================================================
-- 9. 显示统计信息
-- ============================================================

SELECT '=== 数据库初始化完成 ===' AS info;

SELECT 'tenants' AS table_name, COUNT(*) AS count FROM tenants
UNION ALL
SELECT 'users', COUNT(*) FROM users
UNION ALL
SELECT 'knowledge_bases', COUNT(*) FROM knowledge_bases
UNION ALL
SELECT 'sessions', COUNT(*) FROM sessions
UNION ALL
SELECT 'messages', COUNT(*) FROM messages
UNION ALL
SELECT 'plugins', COUNT(*) FROM plugins
UNION ALL
SELECT 'system_configs', COUNT(*) FROM system_configs;
