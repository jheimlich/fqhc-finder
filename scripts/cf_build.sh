#!/usr/bin/env bash
# Build command for Cloudflare Pages:  bash scripts/cf_build.sh   (output directory: public)
set -euo pipefail
python3 scripts/build_data.py
python3 - <<'PY'
import json
m = json.load(open("public/data/meta.json"))
assert m["sites"] > 15000, f"Only {m['sites']} sites; HRSA file may be broken, refusing to publish"
print("OK:", m["sites"], "sites")
PY
python3 scripts/build_pages.py --check-files public
