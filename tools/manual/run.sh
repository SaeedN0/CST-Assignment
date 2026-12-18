#!/usr/bin/env bash
# Fresh demo database, server on :5077, then the browser pass (E2E + manual screenshots).
set -uo pipefail
cd "$(dirname "$0")/../.."
export FLASK_APP=app CMS_DEMO=1
.venv/bin/flask init-db --force >/dev/null
.venv/bin/flask seed >/dev/null
.venv/bin/flask run --port 5077 >/tmp/cms-e2e.log 2>&1 &
PID=$!
trap 'kill $PID 2>/dev/null' EXIT
for _ in $(seq 30); do curl -s -o /dev/null http://127.0.0.1:5077/login && break; sleep 0.5; done
node tools/manual/shots.js || STATUS=$?
# shrink screenshots ~70% (256-colour palette, flat UI, no visible loss): same as the prototype screenshots
python3 - <<'PY'
from pathlib import Path
from PIL import Image
for p in Path("docs/08-user-manual/img").glob("*.png"):
    Image.open(p).convert("RGB").quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(p, optimize=True)
PY
exit ${STATUS:-0}
