$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

# 尽量直接调用 yunstack 环境的 python，避免 conda run 在中文终端的编码问题。
$Python = $null
if ($env:CONDA_PREFIX -and (Test-Path (Join-Path $env:CONDA_PREFIX "python.exe"))) {
    $Python = Join-Path $env:CONDA_PREFIX "python.exe"
} elseif (Get-Command conda -ErrorAction SilentlyContinue) {
    $Envs = conda env list --json | ConvertFrom-Json
    $YunstackEnv = $Envs.envs | Where-Object { $_ -match "[\\/]envs[\\/]yunstack$" } | Select-Object -First 1
    if ($YunstackEnv) { $Python = Join-Path $YunstackEnv "python.exe" }
}
if (-not $Python) { $Python = (Get-Command python).Source }
Write-Host "使用 Python：$Python"

Write-Host "== 检查前端、课程检索资源和本地 Embedding 模型 =="
if (-not (Test-Path "frontend/dist/index.html")) {
    throw "找不到 frontend/dist/index.html。请先运行：cd frontend; npm run build"
}
if (-not (Test-Path "data/course/chunks.json")) {
    throw "找不到 data/course/chunks.json，无法包含课件检索文本。"
}
if (-not (Test-Path "data/course/chroma_db")) {
    throw "找不到 data/course/chroma_db，无法包含向量索引。"
}

# 优先使用构建环境变量；未设置时读取项目 .env 中独立的本地 Embedding 路径。
# 不读取或修改聊天模型的任何配置。
$EmbeddingModelSource = $env:DESKTOP_EMBEDDING_MODEL_SOURCE
if (-not $EmbeddingModelSource -and (Test-Path ".env")) {
    $EmbeddingLine = Get-Content -LiteralPath ".env" | Where-Object { $_ -match '^\s*LOCAL_EMBEDDING_MODEL_PATH\s*=' } | Select-Object -Last 1
    if ($EmbeddingLine) {
        $EmbeddingModelSource = ($EmbeddingLine -replace '^\s*LOCAL_EMBEDDING_MODEL_PATH\s*=\s*', '').Trim()
        $EmbeddingModelSource = $EmbeddingModelSource.Trim('"').Trim("'")
    }
}
if (-not $EmbeddingModelSource) {
    throw "未配置本地模型路径。请设置 DESKTOP_EMBEDDING_MODEL_SOURCE，或在 .env 设置 LOCAL_EMBEDDING_MODEL_PATH。"
}
if (-not [System.IO.Path]::IsPathRooted($EmbeddingModelSource)) {
    $EmbeddingModelSource = Join-Path $ProjectRoot $EmbeddingModelSource
}
$EmbeddingModelSource = (Resolve-Path -LiteralPath $EmbeddingModelSource -ErrorAction Stop).Path
if (-not (Test-Path -LiteralPath $EmbeddingModelSource -PathType Container)) {
    throw "本地 Embedding 模型路径不是文件夹：$EmbeddingModelSource"
}
$ModelWeight = @("model.safetensors", "pytorch_model.bin") | Where-Object { Test-Path -LiteralPath (Join-Path $EmbeddingModelSource $_) -PathType Leaf } | Select-Object -First 1
if (-not $ModelWeight) {
    throw "模型目录中找不到 model.safetensors 或 pytorch_model.bin：$EmbeddingModelSource"
}
$ModelSizeGB = [math]::Round(((Get-ChildItem -LiteralPath $EmbeddingModelSource -Recurse -File | Measure-Object -Property Length -Sum).Sum / 1GB), 2)
Write-Host "本地 Embedding 模型：$EmbeddingModelSource（约 $ModelSizeGB GB）"

Write-Host "== 安装 PyInstaller（若尚未安装） =="
& $Python -m pip install pyinstaller
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 安装失败。" }

Write-Host "== 准备打包资源（只复制 chunks 和 Chroma，不复制原始课件） =="
$WorkPath = Join-Path $ProjectRoot "build/pyinstaller-desktop"
$CourseStage = Join-Path $ProjectRoot "build/desktop-resources/course-data"
$ResourceRoot = Split-Path -Parent $CourseStage
if (Test-Path $WorkPath) { Remove-Item -LiteralPath $WorkPath -Recurse -Force }
if (Test-Path $ResourceRoot) { Remove-Item -LiteralPath $ResourceRoot -Recurse -Force }
if (Test-Path "dist/YunStackDesktop") { Remove-Item -LiteralPath "dist/YunStackDesktop" -Recurse -Force }
New-Item -ItemType Directory -Path $CourseStage -Force | Out-Null
Copy-Item -LiteralPath "data/course/chunks.json" -Destination $CourseStage
Copy-Item -LiteralPath "data/course/chroma_db" -Destination $CourseStage -Recurse

Write-Host "== PyInstaller onedir 构建（将包含 PyTorch，可能需要较长时间） =="
$PyInstallerArgs = @(
    "--noconfirm",
    "--onedir",
    "--name", "YunStackDesktop",
    "--distpath", "dist",
    "--workpath", $WorkPath,
    "--add-data", "frontend/dist;frontend/dist",
    "--add-data", "$CourseStage;data/course",
    "--collect-all", "chromadb",
    "--collect-all", "sentence_transformers",
    "--collect-all", "transformers",
    "--collect-all", "torch",
    "--hidden-import", "uvicorn.logging",
    "--hidden-import", "uvicorn.loops.auto",
    "--hidden-import", "uvicorn.protocols.http.auto",
    "--hidden-import", "uvicorn.protocols.websockets.auto",
    "--hidden-import", "uvicorn.lifespan.on",
    "desktop_launcher.py"
)
& $Python -m PyInstaller @PyInstallerArgs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 构建失败，请查看上方错误。" }

if (-not (Test-Path "dist/YunStackDesktop/YunStackDesktop.exe")) {
    throw "构建没有生成 dist/YunStackDesktop/YunStackDesktop.exe"
}

Write-Host "== 复制本地 Embedding 模型到桌面版目录（约 $ModelSizeGB GB） =="
$BundledModelPath = Join-Path $ProjectRoot "dist/YunStackDesktop/embed_model"
New-Item -ItemType Directory -Path $BundledModelPath -Force | Out-Null
Copy-Item -Path (Join-Path $EmbeddingModelSource "*") -Destination $BundledModelPath -Recurse -Force
if (-not (Test-Path -LiteralPath (Join-Path $BundledModelPath $ModelWeight) -PathType Leaf)) {
    throw "Embedding 模型复制后校验失败：$BundledModelPath"
}

Write-Host ""
Write-Host "构建完成：$ProjectRoot\dist\YunStackDesktop\YunStackDesktop.exe"
Write-Host "Embedding 模型已放在 dist\YunStackDesktop\embed_model。"
Write-Host "请将项目 .env 手动复制到 dist\YunStackDesktop\.env，并把 LOCAL_EMBEDDING_MODEL_PATH 设为 embed_model；不要提交或分享含密钥的 .env。"
Write-Host "首次使用向量检索时，Chroma 会复制到 dist\YunStackDesktop\data\course\chroma_db。"
Write-Host "SQLite 与日志会写入 dist\YunStackDesktop\data\。"
Write-Host "分发时必须提供整个 dist\YunStackDesktop 文件夹，不能只发 EXE。"
