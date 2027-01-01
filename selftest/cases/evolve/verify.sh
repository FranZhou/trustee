#!/bin/sh
# 自测的 python runner 只在 scripts/ 里找脚本；用例里的检查器用 sh 包一层执行。
set -e
CASE=$(cd "$(dirname "$0")" && pwd)
exec python3 "$CASE/verify.py"
