[CmdletBinding()]
param(
  [string]$Version = "0.2.3",
  [switch]$SkipFrontend
)

$ErrorActionPreference = "Stop"

if ($Version -notmatch '^[A-Za-z0-9][A-Za-z0-9._+-]*$') {
  throw "Invalid release version"
}

$repositoryRoot = Split-Path -Parent $PSScriptRoot
$clientDir = Join-Path $repositoryRoot "client"
$serverDir = Join-Path $repositoryRoot "server"
$python = Join-Path $serverDir ".venv\Scripts\python.exe"
$buildRoot = Join-Path $repositoryRoot ".release-build"
$releaseRoot = Join-Path $repositoryRoot "release"
$releaseName = "Darkline-Windows-v$Version"
$releaseDir = Join-Path $releaseRoot $releaseName
$archivePath = Join-Path $releaseRoot "$releaseName.zip"
$seedCase = Join-Path $serverDir "data\cases\tutorial_001.json"
$seedDir = Join-Path $buildRoot "seed"

# Resolve every computed cleanup target before deleting any previous build output.
$workspacePrefix = [System.IO.Path]::GetFullPath($repositoryRoot).TrimEnd('\', '/') + [System.IO.Path]::DirectorySeparatorChar
foreach ($target in @($buildRoot, $releaseDir, $archivePath)) {
  $resolvedTarget = [System.IO.Path]::GetFullPath($target)
  if (-not $resolvedTarget.StartsWith($workspacePrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Release output must stay inside the repository: $resolvedTarget"
  }
}

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
  throw "Python virtual environment not found. Create server/.venv, then run: .\\server\\.venv\\Scripts\\python.exe -m pip install -r server\\requirements-release.txt"
}
if (-not (Test-Path -LiteralPath $seedCase -PathType Leaf)) {
  throw "The tutorial seed case is missing: $seedCase"
}

foreach ($path in @($buildRoot, $releaseDir)) {
  if (Test-Path -LiteralPath $path) {
    Remove-Item -LiteralPath $path -Recurse -Force
  }
}
if (Test-Path -LiteralPath $archivePath) {
  Remove-Item -LiteralPath $archivePath -Force
}

New-Item -ItemType Directory -Path $buildRoot -Force | Out-Null
New-Item -ItemType Directory -Path $releaseRoot -Force | Out-Null

if (-not $SkipFrontend) {
  Push-Location $clientDir
  try {
    npm ci
    if ($LASTEXITCODE -ne 0) {
      throw "npm ci failed with exit code $LASTEXITCODE. Stop any running Vite process and retry."
    }
    npm run build
    if ($LASTEXITCODE -ne 0) {
      throw "Frontend build failed with exit code $LASTEXITCODE"
    }
  } finally {
    Pop-Location
  }
}
if (-not (Test-Path -LiteralPath (Join-Path $clientDir "dist\index.html") -PathType Leaf)) {
  throw "Frontend output is missing. Run npm run build in client first."
}

$webDir = Join-Path $buildRoot "web"
Copy-Item -LiteralPath (Join-Path $clientDir "dist") -Destination $webDir -Recurse -Force
$customAudio = Join-Path $webDir "audio\custom"
if (Test-Path -LiteralPath $customAudio) {
  Remove-Item -LiteralPath $customAudio -Recurse -Force
}

& $python -m pip install -r (Join-Path $serverDir "requirements-release.txt")
if ($LASTEXITCODE -ne 0) {
  throw "Python dependency installation failed with exit code $LASTEXITCODE"
}

& $python (Join-Path $serverDir "src\release_seed.py") --server-dir $serverDir --output-dir $seedDir
if ($LASTEXITCODE -ne 0) {
  throw "Authored case seed staging failed with exit code $LASTEXITCODE"
}

$pyInstallerArgs = @(
  "--noconfirm",
  "--clean",
  "--name", "Darkline",
  "--onedir",
  "--console",
  "--paths", $serverDir,
  "--distpath", (Join-Path $buildRoot "dist"),
  "--workpath", (Join-Path $buildRoot "work"),
  "--specpath", $buildRoot,
  "--add-data", "$webDir;web",
  "--add-data", "$seedDir;seed",
  "--collect-all", "langchain",
  "--collect-all", "langchain_openai",
  "--collect-all", "langgraph",
  "--collect-all", "pydantic_settings",
  "--collect-all", "sqlalchemy",
  "--collect-all", "aiosqlite",
  "--collect-all", "sse_starlette",
  (Join-Path $serverDir "launcher.py")
)
& $python -m PyInstaller @pyInstallerArgs
if ($LASTEXITCODE -ne 0) {
  throw "PyInstaller failed with exit code $LASTEXITCODE"
}

Copy-Item -LiteralPath (Join-Path $buildRoot "dist\Darkline") -Destination $releaseDir -Recurse -Force
Copy-Item -LiteralPath (Join-Path $repositoryRoot "LICENSE") -Destination $releaseDir
Copy-Item -LiteralPath (Join-Path $repositoryRoot "docs\windows-release.md") -Destination (Join-Path $releaseDir "README-Windows.md")
$sourceRevision = git -C $repositoryRoot rev-parse HEAD
@{ version = $Version; architecture = "x86_64"; source_commit = $sourceRevision } | ConvertTo-Json |
  Set-Content -LiteralPath (Join-Path $releaseDir "build-info.json") -Encoding utf8
& $python (Join-Path $repositoryRoot "scripts\smoke-linux-release.py") (Join-Path $releaseDir "Darkline.exe")
if ($LASTEXITCODE -ne 0) {
  throw "Frozen Windows release smoke test failed with exit code $LASTEXITCODE"
}
Compress-Archive -LiteralPath $releaseDir -DestinationPath $archivePath -Force
$digest = (Get-FileHash -LiteralPath $archivePath -Algorithm SHA256).Hash.ToLowerInvariant()
"$digest  $releaseName.zip" | Set-Content -LiteralPath "$archivePath.sha256" -Encoding ascii

Write-Host "Release package created: $archivePath"
Write-Host "The package includes authored tutorial and fixed cases, but no .env, settings.json, database, player-generated cases/images, or custom audio."
