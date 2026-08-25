#!/usr/bin/env bash
#
# Reproduce the week-1 results from a clean checkout.
#
#     bash scripts/reproduce_week1.sh              # -> results/week1
#     bash scripts/reproduce_week1.sh results/mine # -> somewhere else
#
# Four stages: test, run, verify evidence, check the design hash. The last stage is the point of
# the script -- the design hash is a function of the frozen configuration, so if it comes out
# different from the recorded value then the design changed, whatever the numbers say.
#
# Runtime is about two minutes, almost all of it in the 1080-run campaign.

set -euo pipefail

OUT="${1:-results/week1}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"

# The package lives in src/, and there is no installed distribution, so this is not optional.
export PYTHONPATH="src${PYTHONPATH:+:$PYTHONPATH}"

# The design hash that `configs/week1.yaml` must produce. Recorded here rather than read from
# the output so that a corrupted or hand-edited result cannot vouch for itself.
EXPECTED_HASH="df307e0dac9e5f9541b6c006c333134e350541b8642742efe73b7898e12788ae"

PY="${PYTHON:-python3}"

echo "=============================================================="
echo " V2X-Guard week-1 reproduction"
echo "   repo:   $REPO"
echo "   output: $OUT"
echo "   python: $($PY --version 2>&1)"
echo "=============================================================="

echo
echo "[1/4] test suite"
"$PY" -m unittest discover -s tests -t . --quiet

echo
echo "[2/4] factorial campaign (3 detectors x 10 attacks x 3 disturbances x 12 seeds)"
"$PY" -m v2xguard.cli run --config configs/week1.yaml --out "$OUT"

echo
echo "[3/4] evidence integrity: re-hash every retained event log"
"$PY" -m v2xguard.cli verify "$OUT"

echo
echo "[4/4] design hash and headline findings"
"$PY" - "$OUT" "$EXPECTED_HASH" <<'PYCHECK'
import json
import sys
from pathlib import Path

from v2xguard.experiment.manifest import ExperimentManifest

out, expected = Path(sys.argv[1]), sys.argv[2]

# Recomputed from the frozen design rather than read out of the file. The manifest also stores
# the hash as a string, and comparing the two catches a manifest whose design was edited after
# the fact -- a stored hash can vouch for anything.
manifest = ExperimentManifest.load(out / "manifest.json")
actual = manifest.config_hash()
recorded = json.loads((out / "manifest.json").read_text(encoding="utf-8"))["config_hash"]

rows = [json.loads(l) for l in (out / "runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
report = (out / "report.md").read_text(encoding="utf-8")

print(f"  evaluation runs         {len(rows)}")
print(f"  expected design hash    {expected[:16]}...")
print(f"  recomputed design hash  {actual[:16]}...")

# The worst held-out benign false-positive rate over every detector and disturbance level,
# against the 0.01 budget the thresholds were calibrated to.
worst = 0.0
for row in rows:
    if row["attack_level"] != "benign":
        continue
    fp, tn = row.get("cls_fp") or 0, row.get("cls_tn") or 0
    if fp + tn:
        worst = max(worst, fp / (fp + tn))
print(f"  worst benign FPR        {worst:.5f}  (budget 0.01)")

for line in report.splitlines():
    if "(condition, criterion) pairs show a disagreement" in line:
        print(f"  {line.strip()}")

problems = []
if actual != expected:
    problems.append(
        f"design hash mismatch: the frozen configuration is not the one that produced the "
        f"recorded results\n      expected {expected}\n      actual   {actual}"
    )
if recorded != actual:
    problems.append(
        f"the manifest's stored config_hash ({recorded[:16]}...) does not match the hash "
        f"recomputed from its own contents ({actual[:16]}...): the manifest has been edited"
    )
if worst > 0.01:
    problems.append(f"held-out benign FPR {worst:.5f} exceeds the 0.01 calibration budget")
if any(r.get("safe_collision") for r in rows):
    # Not a failure in itself, but every committed claim assumes it, so say so loudly.
    print("  NOTE: this campaign contains collisions; the report's collision-rate caveat no "
          "longer applies and the limitations section needs revisiting.")

if problems:
    print("\nREPRODUCTION FAILED")
    for problem in problems:
        print(f"  - {problem}")
    raise SystemExit(1)

print("\nReproduction OK: design hash matches and the calibration budget held.")
print(f"Report: {out / 'report.md'}")
PYCHECK
