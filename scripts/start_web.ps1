# Windows PowerShell 5.1 及以上。按 Ctrl+C 结束前台服务。
[CmdletBinding()]
param(
    [ValidateRange(0, 65535)][int]$Port = 8788,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$scriptDir = [IO.DirectoryInfo]::new($PSScriptRoot)
$root = $scriptDir.Parent.FullName
if ($root -notmatch '^D:\\') {
    throw '请将仓库解压到 D 盘的可写目录。'
}

function Assert-FleetDirectPath([IO.FileSystemInfo]$Item) {
    if ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw "请使用真实目录或文件，不允许链接或联接点。$($Item.FullName)"
    }
}

function Assert-FleetStorageTree([IO.FileSystemInfo]$Item) {
    Assert-FleetDirectPath $Item
    if ($Item -is [IO.DirectoryInfo]) {
        foreach ($child in $Item.EnumerateFileSystemInfos()) {
            Assert-FleetStorageTree $child
        }
    }
}

# 检查仓库祖先和所有既有写入目标，包含 SQLite 辅助文件和解释器缓存。
for ($dir = $scriptDir; $dir; $dir = $dir.Parent) {
    Assert-FleetDirectPath $dir
}
$package = Get-Item -LiteralPath (Join-Path $root 'fleet_core') -Force
Assert-FleetDirectPath $package
Assert-FleetDirectPath (Get-Item -LiteralPath (Join-Path $package.FullName '__main__.py') -Force)
foreach ($name in 'data', '.runtime') {
    foreach ($item in $scriptDir.Parent.EnumerateFileSystemInfos($name)) {
        Assert-FleetStorageTree $item
    }
}

function New-FleetWebDirectory([string]$Relative) {
    $dest = [IO.Path]::GetFullPath((Join-Path $root $Relative))
    if (-not $dest.StartsWith(($root.TrimEnd('\') + '\'), [StringComparison]::OrdinalIgnoreCase)) {
        throw "目标超出仓库。$dest"
    }
    $folder = [IO.Directory]::CreateDirectory($dest)
    Assert-FleetDirectPath $folder
    return $folder.FullName
}

Set-Location -LiteralPath $root
$runtime = New-FleetWebDirectory '.runtime'
$env:TEMP = New-FleetWebDirectory '.runtime\tmp'
$env:TMP = $env:TEMP
$env:TMPDIR = $env:TEMP
$env:SQLITE_TMPDIR = $env:TEMP
$data = New-FleetWebDirectory 'data'
$env:XDG_CACHE_HOME = Join-Path $runtime 'cache'
$env:UV_CACHE_DIR = Join-Path $runtime 'uv-cache'
$env:UV_PYTHON_INSTALL_DIR = Join-Path $runtime 'python'
$env:UV_PYTHON_BIN_DIR = Join-Path $runtime 'bin'
$env:PYTHONHOME = $null
$env:PYTHONPATH = $root
$env:PYTHONUTF8 = '1'
$env:PYTHONNOUSERSITE = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'

function Test-FleetInterpreter([string]$Path) {
    if (!$Path -or $Path -match '[\\/]WindowsApps[\\/]' -or
        !(Test-Path -LiteralPath $Path -PathType Leaf)) {
        return $false
    }
    try {
        & $Path -B -S -c 'import sys; sys.exit(sys.version_info < (3, 11))' *> $null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

$python = $null
if ($env:FLEET_PYTHON) {
    if (!(Test-FleetInterpreter $env:FLEET_PYTHON)) {
        throw 'FLEET_PYTHON 需要指向可执行的 Python 3.11 或更高版本。'
    }
    $python = (Get-Item -LiteralPath $env:FLEET_PYTHON).FullName
} else {
    $candidates = @(
        (Join-Path $root '.venv\Scripts\python.exe')
        (Join-Path $root '..\NotebookLM-Fleet-Desktop\.venv\Scripts\python.exe')
    )
    $candidates += @(Get-Command -Name python.exe, python3.exe -CommandType Application -All -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty Source)
    foreach ($candidate in $candidates) {
        if (Test-FleetInterpreter $candidate) {
            $python = $candidate
            break
        }
    }
}

$launch = @('-S', '-B', '-m', 'fleet_core', '--data-dir', $data, 'serve', '--port', "$Port")
if (!$NoBrowser) { $launch += '--open' }
Write-Host "Fleet Core 本地数据 $data"
Write-Host '按 Ctrl+C 停止网页服务。'
if ($python) {
    & $python @launch
} else {
    $uv = Get-Command -Name uv.exe -CommandType Application -ErrorAction SilentlyContinue
    if (!$uv) { throw '未找到 Python 3.11+ 或 uv。请设置 FLEET_PYTHON 后重试。' }
    Write-Host '通过 uv 使用独立解释器，首次运行可能需要下载 Python。'
    & $uv.Source run --no-config --no-env-file --no-project --isolated --python '>=3.11' -- python @launch
}
exit $LASTEXITCODE
