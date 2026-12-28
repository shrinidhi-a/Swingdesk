#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if /usr/bin/curl -fs --max-time 2 http://127.0.0.1:8765/api/status | /usr/bin/grep -q '"running"'; then
  open http://127.0.0.1:8765
  exit 0
fi
if [[ ! -f frontend/dist/index.html ]]; then
  npm --prefix frontend ci
  npm --prefix frontend run build
fi
echo "Keep this window open for daily research and closing checks from 3:45 PM IST. Press Control-C to stop Swingdesk."
exec python3 -m backend.server --open
