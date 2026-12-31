#!/bin/bash
set -euo pipefail
# The image step verifies and unpacks pinned assets outside the shared package pool.
exec python3 "$BUILDER/tools/assets.py" "$@"
