#Requires -Version 5.1
<#
.SYNOPSIS
  lean-trainer 一键初始化（Windows）：
    1. 创建 GitHub 公开仓库并推送（需要 gh CLI）
    2. 安装练习器（pip install -e .）
    3. 生成配置（指定本机 Lean 项目 / lake 位置）
    4. Lean 诊断一：lean-trainer doctor          → logs/doctor.log
    5. Lean 诊断二：import problems/core（真机校验题库） → logs/import.log

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -LeanProject C:/lean/practice

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -LeanProject C:/lean/practice -RepoName my-lean -Lake C:/Users/me/.elan/bin/lake.exe

.EXAMPLE
  # 已经建过仓库、只想重跑诊断
  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -LeanProject C:/lean/practice -SkipGitHub
#>
param(
    [Parameter(Mandatory = $true)][string]$LeanProject,
    [string]$RepoName = "lean-trainer",
    [string]$Lake = "",
    [string]$Description = "离线 Lean 4 数学形式化练习器：导入题目、本机 Lean 判题、分级提示（运行时不需要大模型）",
    [switch]$SkipGitHub,
    [switch]$SkipDiagnostics
)

$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"
# pip 的“有新版本”提示写在 stderr，PowerShell 5.1 会把它显示成红色 NativeCommandError
$env:PIP_DISABLE_PIP_VERSION_CHECK = "1"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$LogDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

$Summary = [ordered]@{}

function Step($n, $text) { Write-Host ""; Write-Host "==== [$n] $text ====" -ForegroundColor Cyan }
function Ok($text)   { Write-Host "  ✓ $text" -ForegroundColor Green }
function Warn($text) { Write-Host "  ⚠ $text" -ForegroundColor Yellow }
function Fail($text) { Write-Host "  ✗ $text" -ForegroundColor Red }
function Has($cmd)   { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

# ------------------------------------------------------------------ 1. GitHub 公开仓库
Step 1 "创建 GitHub 公开仓库并推送"
if ($SkipGitHub) {
    Warn "已按参数跳过（-SkipGitHub）"
    $Summary["GitHub"] = "跳过"
} elseif (-not (Has git)) {
    Fail "找不到 git。请先安装 Git for Windows：https://git-scm.com/download/win"
    $Summary["GitHub"] = "失败：缺少 git"
} elseif (-not (Has gh)) {
    Fail "找不到 GitHub CLI（gh）。安装：winget install --id GitHub.cli ，然后重新运行本脚本"
    $Summary["GitHub"] = "失败：缺少 gh"
} else {
    gh auth status *> $null
    if ($LASTEXITCODE -ne 0) {
        Warn "gh 还没有登录，现在启动 gh auth login（按提示在浏览器里授权）"
        gh auth login
    }
    gh auth status *> $null
    if ($LASTEXITCODE -ne 0) {
        Fail "gh 登录未完成，跳过建仓库。登录后可重新运行本脚本"
        $Summary["GitHub"] = "失败：gh 未登录"
    } else {
        if (-not (Test-Path (Join-Path $Root ".git"))) {
            git init -q -b main
            git add -A
            git commit -q -m "feat: lean-trainer 初始版本"
        }
        # 首个提交的作者是占位名；若本机配置了 git 身份且尚未推送过，改成你自己
        $author = (git log -1 --format=%an 2>$null)
        $myName = (git config user.name 2>$null)
        $hasRemote = [bool](git remote 2>$null | Select-String -SimpleMatch "origin")
        if ($author -eq "lean-trainer setup" -and $myName -and -not $hasRemote) {
            git commit -q --amend --reset-author --no-edit
            Ok "提交作者已改为：$myName"
        }
        if ($hasRemote) {
            Warn "已存在远程 origin：$(git remote get-url origin)，只执行推送"
            git push -u origin main
        } else {
            gh repo create $RepoName --public --description $Description --source . --remote origin --push
        }
        if ($LASTEXITCODE -eq 0) {
            $url = (gh repo view --json url -q .url 2>$null)
            Ok "仓库：$url"
            $Summary["GitHub"] = "成功 $url"
        } else {
            Fail "建仓库或推送失败（可能重名：换 -RepoName 再试）"
            $Summary["GitHub"] = "失败：gh repo create / push"
        }
    }
}

# ------------------------------------------------------------------ 2. Python 与安装
Step 2 "检查 Python 并安装练习器"
$Py = $null
foreach ($cand in @(@("py", "-3"), @("python"), @("python3"))) {
    if (Has $cand[0]) {
        $args0 = @()
        if ($cand.Count -gt 1) { $args0 = $cand[1..($cand.Count - 1)] }
        & $cand[0] @args0 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) { $Py = $cand; break }
    }
}
if (-not $Py) {
    Fail "需要 Python 3.11 或更高版本：https://www.python.org/downloads/ （安装时勾选 Add to PATH）"
    $Summary["安装"] = "失败：缺少 Python 3.11+"
    $SkipDiagnostics = $true
} else {
    $PyExe = $Py[0]
    $PyArgs = @()
    if ($Py.Count -gt 1) { $PyArgs = $Py[1..($Py.Count - 1)] }
    Ok "Python：$(& $PyExe @PyArgs --version)"
    & $PyExe @PyArgs -m pip install -q -e .
    if ($LASTEXITCODE -ne 0) {
        Fail "pip install 失败"
        $Summary["安装"] = "失败：pip install"
        $SkipDiagnostics = $true
    } else {
        Ok "lean-trainer 已安装"
        $Summary["安装"] = "成功"
    }
}

# 简单函数（无 param 块），$args 原样收集包括 --xxx 在内的所有参数
function LT { & $PyExe @PyArgs -m lean_trainer @args }

# ------------------------------------------------------------------ 3. 配置
if (-not $SkipDiagnostics) {
    Step 3 "生成配置（Lean 项目：$LeanProject）"
    $proj = $LeanProject -replace '\\', '/'
    if (-not (Test-Path $LeanProject)) {
        Fail "Lean 项目目录不存在：$LeanProject"
        Write-Host "  先创建：lake new practice math ; cd practice ; lake exe cache get ; lake build"
        $Summary["配置"] = "失败：Lean 项目不存在"
        $SkipDiagnostics = $true
    } else {
        $initArgs = @("init", "--lean-project", $proj, "--force")
        if ($Lake) { $initArgs += @("--lake", ($Lake -replace '\\', '/')) }
        LT @initArgs | Out-Host
        if ($LASTEXITCODE -eq 0) { $Summary["配置"] = "成功" } else { $Summary["配置"] = "失败"; $SkipDiagnostics = $true }
    }
}

# ------------------------------------------------------------------ 4/5. 两项 Lean 诊断
if ($SkipDiagnostics) {
    Warn "跳过 Lean 诊断"
} else {
    Step 4 "Lean 诊断一：doctor（lake / Lean 版本 / import Mathlib）"
    $doctorLog = Join-Path $LogDir "doctor.log"
    LT doctor 2>&1 | ForEach-Object { "$_" } | Tee-Object -FilePath $doctorLog
    $Summary["诊断一 doctor"] = $(if ($LASTEXITCODE -eq 0) { "通过" } else { "未通过（见 logs/doctor.log）" })

    $doctorOk = ($LASTEXITCODE -eq 0)

    if (-not $doctorOk) {
        Step 5 "Lean 诊断二：跳过（诊断一未通过，先按 logs/doctor.log 的提示修好 Lean 环境）"
        $Summary["诊断二 import"] = "跳过（诊断一未通过）"
    } else {
        Step 5 "Lean 诊断二：导入并真机校验自带题库（每题编译，约需数分钟）"
        $importLog = Join-Path $LogDir "import.log"
        LT import problems/core --replace 2>&1 | ForEach-Object { "$_" } | Tee-Object -FilePath $importLog
        $code = $LASTEXITCODE
        $Summary["诊断二 import"] = $(if ($code -eq 0) { "全部通过" } else { "有题目未通过（见 logs/import.log）" })
    }
}

# ------------------------------------------------------------------ 汇总
Write-Host ""
Write-Host "==== 汇总 ====" -ForegroundColor Cyan
foreach ($k in $Summary.Keys) { Write-Host ("  {0,-14} {1}" -f $k, $Summary[$k]) }
Write-Host ""
Write-Host "诊断日志在 logs\ 目录（不会提交到仓库）。把 doctor.log 和 import.log 的内容发给开发者即可修正题库。"
Write-Host "开始练习：python -m lean_trainer next   （或 lean-trainer next）"
