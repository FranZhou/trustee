#!/bin/sh
# 带既有失败测试的工程：完整走通六道门，并做四次负向验证。
set -e
CASE=$(cd "$(dirname "$0")" && pwd)
exec python3 "$CASE/e2e.py"
