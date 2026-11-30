# 验证新功能集成脚本
# 使用方式: .\verify_integration.ps1

$ErrorActionPreference = "Stop"

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  AI Robot 新功能集成验证" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

$allPassed = $true

# 1. 检查目录结构
Write-Host "[1/8] 检查目录结构..." -ForegroundColor Green

$requiredDirs = @(
    "app\api",
    "app\plugins",
    "app\middleware",
    "locales",
    "exports"
)

foreach ($dir in $requiredDirs) {
    if (Test-Path $dir) {
        Write-Host "  ✓ $dir" -ForegroundColor Gray
    } else {
        Write-Host "  ✗ $dir 不存在" -ForegroundColor Red
        $allPassed = $false
    }
}

# 2. 检查核心文件
Write-Host ""
Write-Host "[2/8] 检查核心文件..." -ForegroundColor Green

$requiredFiles = @(
    "app\services\auth_jwt.py",
    "app\services\session_store.py",
    "app\services\model_manager.py",
    "app\services\batch_import.py",
    "app\services\export.py",
    "app\services\i18n.py",
    "app\plugins\base.py",
    "app\middleware\tenant.py",
    "app\api\auth.py"
)

foreach ($file in $requiredFiles) {
    if (Test-Path $file) {
        Write-Host "  ✓ $file" -ForegroundColor Gray
    } else {
        Write-Host "  ✗ $file 不存在" -ForegroundColor Red
        $allPassed = $false
    }
}

# 3. 检查前端文件
Write-Host ""
Write-Host "[3/8] 检查前端文件..." -ForegroundColor Green

$frontendFiles = @(
    "app\static\chat.html",
    "app\static\admin.html"
)

foreach ($file in $frontendFiles) {
    if (Test-Path $file) {
        Write-Host "  ✓ $file" -ForegroundColor Gray
    } else {
        Write-Host "  ✗ $file 不存在" -ForegroundColor Red
        $allPassed = $false
    }
}

# 4. 检查 app/main.py 更新
Write-Host ""
Write-Host "[4/8] 检查 app/main.py 更新..." -ForegroundColor Green

$mainContent = Get-Content "app\main.py" -Raw

$requiredImports = @(
    "from app.middleware.tenant import TenantMiddleware",
    "from app.services.model_manager import",
    "from app.services.i18n import i18n",
    "from app.plugins.base import plugin_manager",
    "from app.api.auth import router as auth_router"
)

foreach ($import in $requiredImports) {
    if ($mainContent -match [regex]::Escape($import)) {
        Write-Host "  ✓ 包含导入: $($import.Substring(0, [Math]::Min(50, $import.Length)))..." -ForegroundColor Gray
    } else {
        Write-Host "  ✗ 缺少导入: $import" -ForegroundColor Red
        $allPassed = $false
    }
}

# 检查中间件
if ($mainContent -match "app\.add_middleware\(TenantMiddleware\)") {
    Write-Host "  ✓ 已添加租户隔离中间件" -ForegroundColor Gray
} else {
    Write-Host "  ✗ 未添加租户隔离中间件" -ForegroundColor Red
    $allPassed = $false
}

# 检查路由注册
if ($mainContent -match "app\.include_router\(auth_router\)") {
    Write-Host "  ✓ 已注册认证路由" -ForegroundColor Gray
} else {
    Write-Host "  ✗ 未注册认证路由" -ForegroundColor Red
    $allPassed = $false
}

# 5. 检查 .env 配置
Write-Host ""
Write-Host "[5/8] 检查 .env 配置..." -ForegroundColor Green

if (Test-Path ".env") {
    $envContent = Get-Content ".env" -Raw

    if ($envContent -match "AIROBOT_JWT_SECRET_KEY") {
        Write-Host "  ✓ JWT Secret Key 已配置" -ForegroundColor Gray
    } else {
        Write-Host "  ⚠ JWT Secret Key 未配置" -ForegroundColor Yellow
    }

    if ($envContent -match "AIROBOT_LOG_LEVEL") {
        Write-Host "  ✓ 日志级别已配置" -ForegroundColor Gray
    } else {
        Write-Host "  ⚠ 日志级别未配置" -ForegroundColor Yellow
    }
} else {
    Write-Host "  ✗ .env 文件不存在" -ForegroundColor Red
    $allPassed = $false
}

# 6. 检查依赖
Write-Host ""
Write-Host "[6/8] 检查依赖安装..." -ForegroundColor Green

$packages = @("PyJWT", "passlib", "prometheus-client", "locust")

foreach ($pkg in $packages) {
    $installed = pip show $pkg 2>$null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "  ✓ $pkg" -ForegroundColor Gray
    } else {
        Write-Host "  ✗ $pkg 未安装" -ForegroundColor Red
        $allPassed = $false
    }
}

# 7. 检查语法
Write-Host ""
Write-Host "[7/8] 检查 Python 语法..." -ForegroundColor Green

try {
    python -m py_compile app\main.py 2>$null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "  ✓ app/main.py 语法正确" -ForegroundColor Gray
    } else {
        Write-Host "  ✗ app/main.py 存在语法错误" -ForegroundColor Red
        $allPassed = $false
    }
} catch {
    Write-Host "  ⚠ 无法检查语法" -ForegroundColor Yellow
}

# 8. 检查文档
Write-Host ""
Write-Host "[8/8] 检查文档..." -ForegroundColor Green

$docs = @(
    "INTEGRATION_GUIDE.md",
    "QUICKSTART.md",
    "README_FEATURES.md",
    "CONGRATULATIONS.md"
)

foreach ($doc in $docs) {
    if (Test-Path $doc) {
        Write-Host "  ✓ $doc" -ForegroundColor Gray
    } else {
        Write-Host "  ⚠ $doc 不存在" -ForegroundColor Yellow
    }
}

# 总结
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan

if ($allPassed) {
    Write-Host "✅ 所有检查通过！" -ForegroundColor Green
    Write-Host ""
    Write-Host "下一步：" -ForegroundColor White
    Write-Host "  1. 重启服务: .\start.ps1" -ForegroundColor Gray
    Write-Host "  2. 访问前端: http://localhost:8000/chat.html" -ForegroundColor Gray
    Write-Host "  3. 查看文档: QUICKSTART.md" -ForegroundColor Gray
} else {
    Write-Host "⚠️  部分检查未通过" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "请查看上面的错误信息并修复" -ForegroundColor White
    Write-Host "参考文档: INTEGRATION_GUIDE.md" -ForegroundColor Gray
}

Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 询问是否启动服务
if ($allPassed) {
    $response = Read-Host "是否现在启动服务？(Y/n)"
    if ($response -eq "" -or $response -eq "Y" -or $response -eq "y") {
        Write-Host ""
        Write-Host "正在启动服务..." -ForegroundColor Green
        .\start.ps1
    }
}
