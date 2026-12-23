#!/bin/zsh
cd "${0:A:h}" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if curl -fsS --max-time 2 http://127.0.0.1:8765/ 2>/dev/null | grep -q '<title>Level Check</title>'; then
  exec open http://127.0.0.1:8765/
fi
exec ./level-check --demo --open
