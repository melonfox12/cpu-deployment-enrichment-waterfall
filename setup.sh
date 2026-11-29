#!/usr/bin/env bash
# One-time setup on a fresh Ubuntu 24.04 droplet (needs Python 3.11+ for pandas 3.x; 22.04 ships 3.10 and will not work). Run as root (or with sudo) from the folder this file is in.
set -euo pipefail
if [ -f /etc/os-release ] && ! grep -q 'VERSION_ID="24' /etc/os-release; then echo "WARNING: written for Ubuntu 24.04; other versions may not have Python 3.11+"; fi
apt-get update -y
apt-get install -y python3 python3-venv python3-pip tmux
python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" || { echo "Python 3.11+ required"; exit 1; }
python3 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
# Chromium plus the Linux libraries it needs (used for JavaScript-heavy practice sites)
python -m playwright install --with-deps chromium
# quick self-check on made-up fixtures, no network
(cd leadgen/waterfall && python -I tests/test_core.py | tail -1 && python -I tests/test_run.py | tail -1)
echo "Setup done. Next: cd leadgen/waterfall && tmux new -s wf && python run_parallel.py"
