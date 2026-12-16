#!/bin/sh
set -e
CASE=$(cd "$(dirname "$0")" && pwd)
exec python3 "$CASE/e2e.py"
