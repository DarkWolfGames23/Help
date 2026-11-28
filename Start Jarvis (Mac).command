#!/bin/bash
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:/usr/local/bin:/opt/homebrew/bin:$PATH"
if ! command -v python3 >/dev/null; then
  echo; echo "Python is not installed. Get it from https://www.python.org/downloads/ then double-click this file again."
  read -p "Press Enter to close."; exit
fi
if ! command -v claude >/dev/null; then
  echo; echo "Claude Code is not installed. Open Terminal and paste:"
  echo "    curl -fsSL https://claude.ai/install.sh | bash"
  echo "Then type  claude  and log in. Then double-click this file again."
  read -p "Press Enter to close."; exit
fi
if [ ! -d .venv ]; then
  echo "First time setup, this takes a minute..."
  python3 -m venv .venv
fi
source .venv/bin/activate
python -m pip install -q --disable-pip-version-check -r requirements.txt
python -m jarvis
