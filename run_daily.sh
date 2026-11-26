#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
source .venv/bin/activate
echo "=== $(date '+%F %T') ==="
python main.py run --sources fb-groups,fb-posts,fb-search
