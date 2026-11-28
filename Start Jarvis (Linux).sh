#!/bin/bash
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:$PATH"
command -v claude >/dev/null || { echo "Install Claude Code first: curl -fsSL https://claude.ai/install.sh | bash, then run claude and log in."; exit 1; }
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
python -m pip install -q --disable-pip-version-check -r requirements.txt
python -m jarvis
