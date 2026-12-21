#!/bin/sh
set -e
CASE=$(cd "$(dirname "$0")" && pwd)
exec python3 "$CASE/verify.py"
