#!/bin/zsh
# One-time setup: Python environment for the tools and tests.
set -e
source ${0:A:h}/env.sh
python3 -m venv $RBP_ROOT/.venv
$RBP_ROOT/.venv/bin/pip install -q --upgrade pip
$RBP_ROOT/.venv/bin/pip install -q pillow mutagen fonttools
echo "ok: $RBP_ROOT/.venv"
