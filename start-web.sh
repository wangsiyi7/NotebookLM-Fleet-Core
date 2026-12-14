#!/bin/sh
# Linux 和 macOS。默认仅启动本机服务，按 Ctrl+C 停止。
set -eu
umask 077

fail() { printf '%s\n' "$1" >&2; exit 2; }
usage() { printf '%s\n' '用法  sh start-web.sh [--port 0..65535] [--open]'; }
port=8788
open_browser=0
while [ "$#" -gt 0 ]; do
    case "$1" in
        --open) open_browser=1 ;;
        --port) [ "$#" -ge 2 ] || fail '请提供端口。'; shift; port=$1 ;;
        --port=*) port=${1#*=} ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
    shift
done
case "$port" in ''|*[!0-9]*|??????*) fail '端口必须是 0 至 65535 的整数。' ;; esac
[ "$port" -le 65535 ] || fail '端口必须是 0 至 65535 的整数。'

[ ! -L "$0" ] || fail '请直接启动仓库中的脚本。'
CDPATH='' cd -P "$(dirname "$0")"
root=$(pwd -P)
case "$root" in /[cC]/*|/mnt/[cC]/*|[cC]:/*) fail '请勿将存储目录放在 C 盘。' ;; esac
[ -f "$root/fleet_core/__main__.py" ] && [ ! -L "$root/fleet_core" ] &&
    [ ! -L "$root/fleet_core/__main__.py" ] || fail '请检查仓库是否完整。'
data=$root/data
runtime=$root/.runtime
for item in "$data" "$runtime" "$data"/* "$runtime"/*; do
    [ ! -L "$item" ] || fail "存储路径不能是符号链接。$item"
done
mkdir -p "$data" "$runtime/tmp"
export TMPDIR="$runtime/tmp" TEMP="$runtime/tmp" TMP="$runtime/tmp" SQLITE_TMPDIR="$runtime/tmp"
export UV_CACHE_DIR="$runtime/uv-cache" UV_PYTHON_INSTALL_DIR="$runtime/python"
export UV_PYTHON_BIN_DIR="$runtime/bin" XDG_CACHE_HOME="$runtime/cache"
unset PYTHONHOME
export PYTHONPATH="$root" PYTHONUTF8=1 PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1

supports_python() {
    "$1" -B -S -c 'import sys; sys.exit(sys.version_info < (3, 11))' >/dev/null 2>&1
}

python=''
if [ -n "${FLEET_PYTHON:-}" ]; then
    supports_python "$FLEET_PYTHON" || fail '请将 FLEET_PYTHON 指向 Python 3.11+。'
    python=$FLEET_PYTHON
else
    for candidate in "$root/.venv/bin/python" \
            "$root/../NotebookLM-Fleet-Desktop/.venv/bin/python" python3 python; do
        if supports_python "$candidate"; then
            python=$candidate
            break
        fi
    done
fi

set -- -S -B -m fleet_core --data-dir "$data" serve --port "$port"
if [ "$open_browser" = 1 ]; then set -- "$@" --open; fi
printf 'Fleet Core 本地数据 %s\n按 Ctrl+C 停止网页服务。\n' "$data"
if [ -n "$python" ]; then exec "$python" "$@"; fi
command -v uv >/dev/null 2>&1 || fail '未找到 Python 3.11+ 或 uv。请设置 FLEET_PYTHON 后重试。'
printf '%s\n' '通过 uv 使用独立解释器，首次运行可能需要下载 Python。'
exec uv run --no-config --no-env-file --no-project --isolated --python '>=3.11' -- python "$@"
