# AI Robot 新功能一键集成脚本
# 使用方式: .\integrate.ps1

$ErrorActionPreference = "Stop"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  AI Robot 新功能一键集成" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 1. 创建必要的目录
Write-Host "[1/6] 创建必要的目录..." -ForegroundColor Green

$directories = @(
    "app\api",
    "app\plugins",
    "app\middleware",
    "locales",
    "exports",
    "sessionStore"
)

foreach ($dir in $directories) {
    if (-not (Test-Path $dir)) {
        New-Item -Path $dir -ItemType Directory -Force | Out-Null
        Write-Host "  ✓ 创建目录: $dir" -ForegroundColor Gray
    } else {
        Write-Host "  ✓ 目录已存在: $dir" -ForegroundColor Gray
    }
}

# 2. 创建 __init__.py 文件
Write-Host ""
Write-Host "[2/6] 创建 Python 包初始化文件..." -ForegroundColor Green

$initFiles = @(
    "app\api\__init__.py",
    "app\plugins\__init__.py",
    "app\middleware\__init__.py"
)

foreach ($file in $initFiles) {
    if (-not (Test-Path $file)) {
        New-Item -Path $file -ItemType File -Force | Out-Null
        Write-Host "  ✓ 创建文件: $file" -ForegroundColor Gray
    } else {
        Write-Host "  ✓ 文件已存在: $file" -ForegroundColor Gray
    }
}

# 3. 检查并更新 .env
Write-Host ""
Write-Host "[3/6] 检查 .env 配置..." -ForegroundColor Green

if (Test-Path ".env") {
    $envContent = Get-Content ".env" -Raw

    # 检查是否已添加新配置
    if ($envContent -notmatch "AIROBOT_JWT_SECRET_KEY") {
        Write-Host "  → 添加新功能配置到 .env..." -ForegroundColor Yellow

        # 生成随机 JWT Secret
        $bytes = New-Object Byte[] 32
        [Security.Cryptography.RNGCryptoServiceProvider]::Create().GetBytes($bytes)
        $jwtSecret = [Convert]::ToBase64String($bytes)

        $newConfig = @"

# ==================== 新功能配置 ====================
# 由 integrate.ps1 自动添加于 $(Get-Date -Format "yyyy-MM-dd HH:mm:ss")

# JWT 认证（已自动生成随机密钥）
AIROBOT_JWT_SECRET_KEY=$jwtSecret

# 备用模型（可选）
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
"@

        Add-Content -Path ".env" -Value $newConfig
        Write-Host "  ✓ 已添加新配置到 .env" -ForegroundColor Green
    } else {
        Write-Host "  ✓ .env 已包含新功能配置" -ForegroundColor Gray
    }
} else {
    Write-Host "  ✗ .env 文件不存在，请先创建" -ForegroundColor Red
    exit 1
}

# 4. 备份 app/main.py
Write-Host ""
Write-Host "[4/6] 备份 app/main.py..." -ForegroundColor Green

$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$backupFile = "app\main.py.backup_$timestamp"

Copy-Item "app\main.py" $backupFile
Write-Host "  ✓ 已备份到: $backupFile" -ForegroundColor Gray

# 5. 检查依赖
Write-Host ""
Write-Host "[5/6] 检查依赖..." -ForegroundColor Green

$requiredPackages = @("PyJWT", "passlib", "prometheus-client", "locust")
$missingPackages = @()

foreach ($package in $requiredPackages) {
    $installed = pip show $package 2>$null
    if ($LASTEXITCODE -ne 0) {
        $missingPackages += $package
    } else {
        Write-Host "  ✓ $package 已安装" -ForegroundColor Gray
    }
}

if ($missingPackages.Count -gt 0) {
    Write-Host "  → 缺少依赖: $($missingPackages -join ', ')" -ForegroundColor Yellow
    Write-Host "  → 请运行: pip install --index-url https://pypi.org/simple PyJWT passlib[bcrypt] prometheus-client locust" -ForegroundColor Yellow
} else {
    Write-Host "  ✓ 所有依赖已安装" -ForegroundColor Green
}

# 6. 提示手动集成步骤
Write-Host ""
Write-Host "[6/6] 集成完成！" -ForegroundColor Green
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  ⚠️  重要提示" -ForegroundColor Yellow
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "自动集成已完成以下步骤：" -ForegroundColor White
Write-Host "  ✓ 创建必要的目录结构" -ForegroundColor Gray
Write-Host "  ✓ 创建 Python 包初始化文件" -ForegroundColor Gray
Write-Host "  ✓ 更新 .env 配置文件" -ForegroundColor Gray
Write-Host "  ✓ 备份 app/main.py" -ForegroundColor Gray
Write-Host "  ✓ 检查依赖安装" -ForegroundColor Gray
Write-Host ""
Write-Host "⚠️  还需要手动完成以下步骤：" -ForegroundColor Yellow
Write-Host ""
Write-Host "1. 更新 app/main.py（参考 INTEGRATION_GUIDE.md）" -ForegroundColor White
Write-Host "   - 添加新的导入语句" -ForegroundColor Gray
Write-Host "   - 更新 FastAPI 实例化" -ForegroundColor Gray
Write-Host "   - 添加中间件和路由" -ForegroundColor Gray
Write-Host "   - 更新 lifespan 函数" -ForegroundColor Gray
Write-Host ""
Write-Host "2. 重启服务测试" -ForegroundColor White
Write-Host "   PS> .\stop.ps1" -ForegroundColor Gray
Write-Host "   PS> .\start.ps1" -ForegroundColor Gray
Write-Host ""
Write-Host "3. 访问新界面" -ForegroundColor White
Write-Host "   http://localhost:8000/chat.html   (聊天界面)" -ForegroundColor Gray
Write-Host "   http://localhost:8000/admin.html  (管理后台)" -ForegroundColor Gray
Write-Host "   http://localhost:8000/docs        (API 文档)" -ForegroundColor Gray
Write-Host ""
Write-Host "详细步骤请查看: " -NoNewline -ForegroundColor White
Write-Host "INTEGRATION_GUIDE.md" -ForegroundColor Cyan
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 询问是否打开集成指南
$response = Read-Host "是否现在打开集成指南？(Y/n)"
if ($response -eq "" -or $response -eq "Y" -or $response -eq "y") {
    Start-Process "INTEGRATION_GUIDE.md"
}

Write-Host ""
Write-Host "集成脚本执行完成！" -ForegroundColor Green
Write-Host ""
