#!/usr/bin/env bash
# THE RENDERS' BUDGET (row 953): past PULSE_RENDER_BUDGET_S a subject not yet
# done is deferred by name, not drawn, so the bake and the catalog still run
# inside the runner's limit; a subject already done at this pin is still served.
# One run.sh at the pin with no bake (seconds). history.csv is restored.
#     tools/test_render_budget.sh
set -uo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
cp history.csv /tmp/history.csv.$$; trap 'cp /tmp/history.csv.$$ history.csv; rm -f /tmp/history.csv.$$' EXIT
DATE="$(date -u +%Y-%m-%d)"; OUT="out/$DATE"; PIN="$(sed -n 's/^commit=//p' library.lock)"
# built/vase done at this pin before (a resume); plant/agave not
rm -rf "$OUT/built_vase" "$OUT/plant_agave"; mkdir -p "$OUT/built_vase"
echo ok > "$OUT/built_vase/status"; echo "$PIN" > "$OUT/render-pin"
log="$(PULSE_RENDER_BUDGET_S=0 PULSE_RESUME=1 PULSE_ONLY="built/vase plant/agave" PULSE_BACKLOG=0 PULSE_MEASURE=0 \
  PULSE_BAKE=0 PULSE_STORE=0 PULSE_SHAPE_LIBRARY=0 ./run.sh 2>&1)"
fail=0
check() { if echo "$log" | grep -qF "$2"; then echo "ok    $1"; else echo "FAIL  $1 (no line: $2)"; fail=1; fi; }
check "a subject not done is deferred past the budget, by name" "render plant/agave: deferred (past the renders' budget"
check "a subject done at this pin is served, not deferred" "render built/vase: ok (resumed"
check "the run names what it deferred" "drawn by the next run: plant/agave"
python3 -c "import json,sys; m={e['id']: e['status'] for e in json.load(open(sys.argv[1]))}; sys.exit(m != {'built/vase': 'ok', 'plant/agave': 'deferred'})" "$OUT/manifest.json" \
  && echo "ok    the manifest says deferred, and the page is made from it" || { echo "FAIL  the manifest"; fail=1; }
[ -f "$OUT/plant_agave/status" ] && { echo "FAIL  a deferred subject wrote a status (the next run would not draw it)"; fail=1; } \
  || echo "ok    a deferred subject writes no status, so the next run draws it"
exit $fail
