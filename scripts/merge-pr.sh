#!/usr/bin/env bash
# A single owner-authorized merge of an independently reviewed revision.
set -euo pipefail
exec python3 -I "$(dirname "$0")/merge_pr.py" "$@"
