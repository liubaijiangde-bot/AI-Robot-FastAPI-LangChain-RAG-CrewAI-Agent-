-- AI Robot 数据库初始化脚本
-- 数据库: PostgreSQL 14+
-- 创建时间: 2026-11-16
-- 说明: 包含用户、会话、知识库、文档等核心表

-- ============================================================
-- 1. 创建数据库
-- ============================================================

-- 如果需要创建新数据库，取消下面的注释
-- CREATE DATABASE airobot;
-- \c airobot;

-- ============================================================
-- 2. 创建扩展
-- ============================================================

-- UUID 扩展（用于生成唯一ID）
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 全文搜索扩展
CREATE EXTENSION IF NOT EXISTS "pg_trgm";

-- ============================================================
-- 3. 用户和认证表
-- ============================================================

-- 租户表
CREATE TABLE IF NOT EXISTS tenants (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(255) NOT NULL,
    display_name VARCHAR(255),
    description TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    max_users INTEGER DEFAULT 100,
    max_storage_mb INTEGER DEFAULT 10240,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

COMMENT ON TABLE tenants IS '租户表，用于多租户隔离';

-- 用户表
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    email VARCHAR(255) NOT NULL UNIQUE,
    username VARCHAR(100) NOT NULL,
    full_name VARCHAR(255),
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(50) DEFAULT 'user' CHECK (role IN ('admin', 'editor', 'user', 'viewer')),
    is_active BOOLEAN DEFAULT TRUE,
    last_login TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

COMMENT ON TABLE users IS '用户表';
CREATE INDEX idx_users_tenant ON users(tenant_id);
CREATE INDEX idx_users_email ON users(email);

-- 刷新令牌表
CREATE TABLE IF NOT EXISTS refresh_tokens (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token VARCHAR(255) NOT NULL UNIQUE,
    expires_at TIMESTAMP NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

COMMENT ON TABLE refresh_tokens IS '刷新令牌表';
CREATE INDEX idx_refresh_tokens_user ON refresh_tokens(user_id);
CREATE INDEX idx_refresh_tokens_token ON refresh_tokens(token);

-- ============================================================
-- 4. 知识库表
-- ============================================================

-- 知识库表
CREATE TABLE IF NOT EXISTS knowledge_bases (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    chunk_count INTEGER DEFAULT 0,
    is_active BOOLEAN DEFAULT TRUE,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(tenant_id, name)
);

COMMENT ON TABLE knowledge_bases IS '知识库表';
CREATE INDEX idx_kb_tenant ON knowledge_bases(tenant_id);

-- 文档表
CREATE TABLE IF NOT EXISTS documents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    knowledge_base_id UUID NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    file_name VARCHAR(500) NOT NULL,
    file_path TEXT NOT NULL,
    file_size BIGINT,
    file_type VARCHAR(50),
    sha256 VARCHAR(64),
    status VARCHAR(50) DEFAULT 'uploaded' CHECK (status IN ('uploaded', 'processing', 'indexed', 'failed', 'deleted')),
    chunk_count INTEGER DEFAULT 0,
    error_message TEXT,
    uploaded_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

COMMENT ON TABLE documents IS '文档表';
CREATE INDEX idx_docs_kb ON documents(knowledge_base_id);
CREATE INDEX idx_docs_status ON documents(status);

-- ============================================================
-- 5. 会话和消息表
-- ============================================================

-- 会话表
CREATE TABLE IF NOT EXISTS sessions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id VARCHAR(255) NOT NULL UNIQUE,
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    knowledge_base_id UUID REFERENCES knowledge_bases(id) ON DELETE SET NULL,
    metadata JSONB,
    message_count INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

COMMENT ON TABLE sessions IS '会话表';
CREATE INDEX idx_sessions_user ON sessions(user_id);
CREATE INDEX idx_sessions_tenant ON sessions(tenant_id);
CREATE INDEX idx_sessions_session_id ON sessions(session_id);

-- 消息表
CREATE TABLE IF NOT EXISTS messages (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    role VARCHAR(50) NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content TEXT NOT NULL,
    metadata JSONB,
    tokens INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

COMMENT ON TABLE messages IS '消息表';
CREATE INDEX idx_messages_session ON messages(session_id, created_at DESC);

-- ============================================================
-- 6. 批量导入任务表
-- ============================================================

-- 批量导入任务表
CREATE TABLE IF NOT EXISTS import_tasks (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    knowledge_base_id UUID NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    status VARCHAR(50) DEFAULT 'pending' CHECK (status IN ('pending', 'running', 'completed', 'failed', 'cancelled')),
    total_files INTEGER DEFAULT 0,
    processed_files INTEGER DEFAULT 0,
    failed_files INTEGER DEFAULT 0,
    total_chunks INTEGER DEFAULT 0,
    progress DECIMAL(5,2) DEFAULT 0,
    error_messages JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMP,
    completed_at TIMESTAMP
);

COMMENT ON TABLE import_tasks IS '批量导入任务表';
CREATE INDEX idx_import_tasks_kb ON import_tasks(knowledge_base_id);
CREATE INDEX idx_import_tasks_status ON import_tasks(status);

-- ============================================================
-- 7. 插件和配置表
-- ============================================================

-- 插件表
CREATE TABLE IF NOT EXISTS plugins (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(255) NOT NULL UNIQUE,
    display_name VARCHAR(255),
    description TEXT,
    version VARCHAR(50),
    category VARCHAR(100),
    is_enabled BOOLEAN DEFAULT TRUE,
    config JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

COMMENT ON TABLE plugins IS '插件表';

-- 系统配置表
CREATE TABLE IF NOT EXISTS system_configs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    key VARCHAR(255) NOT NULL UNIQUE,
    value JSONB,
    description TEXT,
    is_public BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

COMMENT ON TABLE system_configs IS '系统配置表';

-- ============================================================
-- 8. 日志和审计表
-- ============================================================

-- 操作日志表
CREATE TABLE IF NOT EXISTS audit_logs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID REFERENCES tenants(id) ON DELETE CASCADE,
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    action VARCHAR(100) NOT NULL,
    resource_type VARCHAR(100),
    resource_id UUID,
    details JSONB,
    ip_address INET,
    user_agent TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

COMMENT ON TABLE audit_logs IS '审计日志表';
CREATE INDEX idx_audit_tenant ON audit_logs(tenant_id, created_at DESC);
CREATE INDEX idx_audit_user ON audit_logs(user_id, created_at DESC);
CREATE INDEX idx_audit_resource ON audit_logs(resource_type, resource_id);

-- API 调用统计表
CREATE TABLE IF NOT EXISTS api_statistics (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID REFERENCES tenants(id) ON DELETE CASCADE,
    endpoint VARCHAR(255) NOT NULL,
    method VARCHAR(10) NOT NULL,
    status_code INTEGER,
    duration_ms INTEGER,
    tokens_used INTEGER,
    date DATE NOT NULL,
    hour INTEGER,
    count INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

COMMENT ON TABLE api_statistics IS 'API 调用统计表';
CREATE INDEX idx_api_stats_tenant_date ON api_statistics(tenant_id, date, hour);

-- ============================================================
-- 9. 触发器函数
-- ============================================================

-- 更新 updated_at 字段的触发器函数
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- 为所有表添加 updated_at 触发器
CREATE TRIGGER update_tenants_updated_at BEFORE UPDATE ON tenants
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_users_updated_at BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_knowledge_bases_updated_at BEFORE UPDATE ON knowledge_bases
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_documents_updated_at BEFORE UPDATE ON documents
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_sessions_updated_at BEFORE UPDATE ON sessions
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_plugins_updated_at BEFORE UPDATE ON plugins
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_system_configs_updated_at BEFORE UPDATE ON system_configs
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- ============================================================
-- 10. 插入初始数据
-- ============================================================

-- 插入默认租户
INSERT INTO tenants (id, name, display_name, description) VALUES
    ('00000000-0000-0000-0000-000000000001', 'default', '默认租户', '系统默认租户'),
    ('a1b2c3d4-e5f6-4a5b-8c9d-0e1f2a3b4c5d', 'demo_company', '演示公司', '演示用的公司租户')
ON CONFLICT (id) DO NOTHING;

-- 插入默认用户（密码已用 bcrypt 加密）
-- 密码: admin123 -> $2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LvKj.KM8rGnJQVrWe
-- 密码: alice123 -> $2b$12$8X8QFvF2YvzqZ9C7fJ3iF.YvQk9xE3YzM6fL4jK5hG9iN2mP1qR6u
-- 密码: bob123   -> $2b$12$9Y9QGwG3ZwArA0D8gK4jG.ZwRl0yF4ZAP7gM5kL6iH0jO3nQ2rS7v

INSERT INTO users (id, tenant_id, email, username, full_name, password_hash, role) VALUES
    ('10000000-0000-0000-0000-000000000001', '00000000-0000-0000-0000-000000000001',
     'admin@example.com', 'admin', '系统管理员',
     '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LvKj.KM8rGnJQVrWe', 'admin'),
    ('10000000-0000-0000-0000-000000000002', 'a1b2c3d4-e5f6-4a5b-8c9d-0e1f2a3b4c5d',
     'alice@example.com', 'alice', 'Alice Wang',
     '$2b$12$8X8QFvF2YvzqZ9C7fJ3iF.YvQk9xE3YzM6fL4jK5hG9iN2mP1qR6u', 'editor'),
    ('10000000-0000-0000-0000-000000000003', 'a1b2c3d4-e5f6-4a5b-8c9d-0e1f2a3b4c5d',
     'bob@example.com', 'bob', 'Bob Li',
     '$2b$12$9Y9QGwG3ZwArA0D8gK4jG.ZwRl0yF4ZAP7gM5kL6iH0jO3nQ2rS7v', 'user')
ON CONFLICT (email) DO NOTHING;

-- 插入默认知识库
INSERT INTO knowledge_bases (id, tenant_id, name, description, created_by) VALUES
    ('20000000-0000-0000-0000-000000000001', '00000000-0000-0000-0000-000000000001',
     '默认知识库', '系统默认知识库', '10000000-0000-0000-0000-000000000001'),
    ('20000000-0000-0000-0000-000000000002', 'a1b2c3d4-e5f6-4a5b-8c9d-0e1f2a3b4c5d',
     '产品手册', '产品使用手册知识库', '10000000-0000-0000-0000-000000000002'),
    ('20000000-0000-0000-0000-000000000003', 'a1b2c3d4-e5f6-4a5b-8c9d-0e1f2a3b4c5d',
     'FAQ', '常见问题解答', '10000000-0000-0000-0000-000000000002')
ON CONFLICT DO NOTHING;

-- 插入示例会话
INSERT INTO sessions (id, session_id, user_id, tenant_id, knowledge_base_id, metadata) VALUES
    ('30000000-0000-0000-0000-000000000001', 'demo-session-001',
     '10000000-0000-0000-0000-000000000002', 'a1b2c3d4-e5f6-4a5b-8c9d-0e1f2a3b4c5d',
     '20000000-0000-0000-0000-000000000002', '{"source": "web", "device": "desktop"}'),
    ('30000000-0000-0000-0000-000000000002', 'demo-session-002',
     '10000000-0000-0000-0000-000000000003', 'a1b2c3d4-e5f6-4a5b-8c9d-0e1f2a3b4c5d',
     '20000000-0000-0000-0000-000000000003', '{"source": "mobile", "device": "ios"}')
ON CONFLICT DO NOTHING;

-- 插入示例消息
INSERT INTO messages (session_id, role, content, metadata, tokens) VALUES
    ('30000000-0000-0000-0000-000000000001', 'user', '怎么申请退款？', '{"intent": "knowledge"}', 10),
    ('30000000-0000-0000-0000-000000000001', 'assistant', '您可以通过以下步骤申请退款...',
     '{"intent": "knowledge", "sources": ["product_manual.pdf#3"], "cache_hit": false}', 45),
    ('30000000-0000-0000-0000-000000000001', 'user', '需要多久处理？', '{"intent": "knowledge"}', 8),
    ('30000000-0000-0000-0000-000000000001', 'assistant', '一般3-5个工作日内处理完成。',
     '{"intent": "knowledge", "cache_hit": false}', 20),
    ('30000000-0000-0000-0000-000000000002', 'user', '你好', '{"intent": "chat"}', 5),
    ('30000000-0000-0000-0000-000000000002', 'assistant', '您好！我是 AI 智能客服，有什么可以帮助您的吗？',
     '{"intent": "chat", "cache_hit": false}', 25)
ON CONFLICT DO NOTHING;

-- 更新会话消息计数
UPDATE sessions SET message_count = (
    SELECT COUNT(*) FROM messages WHERE messages.session_id = sessions.id
);

-- 插入示例插件配置
INSERT INTO plugins (name, display_name, description, version, category, is_enabled, config) VALUES
    ('weather_query', '天气查询', '查询指定城市的天气信息', '1.0.0', 'utility', TRUE,
     '{"api_key": "", "default_days": 1}'),
    ('calculator', '计算器', '执行数学计算', '1.0.0', 'utility', TRUE,
     '{"max_expression_length": 1000}')
ON CONFLICT (name) DO NOTHING;

-- 插入系统配置
INSERT INTO system_configs (key, value, description, is_public) VALUES
    ('app_name', '"AI Robot"', '应用名称', TRUE),
    ('app_version', '"2.0.0"', '应用版本', TRUE),
    ('max_upload_size_mb', '20', '最大上传文件大小（MB）', TRUE),
    ('default_language', '"zh_CN"', '默认语言', TRUE),
    ('enable_registration', 'true', '是否允许用户注册', FALSE),
    ('smtp_config', '{"host": "", "port": 587, "user": "", "password": ""}', 'SMTP 配置', FALSE)
ON CONFLICT (key) DO NOTHING;

-- ============================================================
-- 11. 创建视图
-- ============================================================

-- 用户统计视图
CREATE OR REPLACE VIEW user_statistics AS
SELECT
    t.id AS tenant_id,
    t.name AS tenant_name,
    COUNT(DISTINCT u.id) AS total_users,
    COUNT(DISTINCT CASE WHEN u.is_active THEN u.id END) AS active_users,
    COUNT(DISTINCT s.id) AS total_sessions,
    COUNT(DISTINCT m.id) AS total_messages
FROM tenants t
LEFT JOIN users u ON t.id = u.tenant_id
LEFT JOIN sessions s ON t.id = s.tenant_id
LEFT JOIN messages m ON s.id = m.session_id
GROUP BY t.id, t.name;

-- 知识库统计视图
CREATE OR REPLACE VIEW knowledge_base_statistics AS
SELECT
    kb.id,
    kb.tenant_id,
    kb.name,
    kb.chunk_count,
    COUNT(d.id) AS document_count,
    SUM(d.file_size) AS total_size_bytes,
    COUNT(CASE WHEN d.status = 'indexed' THEN 1 END) AS indexed_documents
FROM knowledge_bases kb
LEFT JOIN documents d ON kb.id = d.knowledge_base_id
GROUP BY kb.id, kb.tenant_id, kb.name, kb.chunk_count;

-- ============================================================
-- 完成
-- ============================================================

-- 显示表结构信息
SELECT
    schemaname,
    tablename,
    pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS size
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC;

-- 显示插入的数据统计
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
