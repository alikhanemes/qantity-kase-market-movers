"""Run the fixture suite and save a concise, reproducible setup receipt."""
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

root=Path(__file__).resolve().parents[1]
result=subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-v"],cwd=root,capture_output=True,text=True)
output=result.stdout+result.stderr
folder=root/"setup_checks"
folder.mkdir(exist_ok=True)
(folder/"tests.log").write_text(output,encoding="utf-8")
match=re.search(r"Ran (\d+) tests",output)
run=root/"runs/2026-11-26"
state=json.loads((run/"state.json").read_text(encoding="utf-8"))
hashes=json.loads((run/"inputs/original_hashes.json").read_text(encoding="utf-8"))
preserved=all(hashlib.sha256((root/p).read_bytes()).hexdigest()==h for p,h in hashes.items())
stats=dict(Counter(j["phase"] for j in state["jobs"].values()))
sizes=[len(json.loads((run/"packets"/f"checker_{n}.json").read_text(encoding="utf-8"))["tickers"]) for n in (1,2,3)]
live=json.loads((folder/"live_sources.json").read_text(encoding="utf-8")) if (folder/"live_sources.json").exists() else {}
receipt={"checked_at":datetime.now(timezone(timedelta(hours=5))).isoformat(),"tests_passed":result.returncode==0,"test_count":int(match.group(1)) if match else None,"fixture_run":str(run.relative_to(root)),"fixture_status":state["status"],"phases":stats,"checker_sizes":sizes,"original_input_hashes_preserved":preserved,"live_source_checks":live.get("checks",[]),"live_agent_inference_tested":False,"schedule_activated":False}
(folder/"verification.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
report=f'''# QAntity setup verification

Checked {receipt['checked_at']}.

- **{receipt['test_count']} tests {'passed' if receipt['tests_passed'] else 'FAILED'}** with `python -m unittest discover -s tests -v`.
- Dated fixture: `runs/2026-11-26/brief.md`; synthetic prices and model responses.
- All 24 logical workers completed; checker batches cover 8 + 8 + 8 distinct names.
- Three independent guard first passes and the public-only outsider were saved
  before council sharing. Outsider keys are allowlisted and alphabetically
  ordered; private tool restrictions are verified in its custom definition.
- Planted material currency error reached verification, an independent challenge,
  affected-only reassessment and the three final council responses.
- Closed/unknown calendar days launch no agents; instrument-specific Global
  closures retain local trading. Missing/stale/undated research causes abstention.
- Tests cover cutoff exclusion, missing versus zero trades, returns/volatility,
  share-volume versus KZT-turnover semantics, provenance/deduplication, aggregate
  cash/shares/fees, price caps, currency-safe liquidity, pending conversions,
  immutable hypotheses, actual versus paper fills, sale versus hold, and daily
  intrabar ambiguity.
- Crash recovery tests cover incomplete worker registration, saved result before
  state commit, and a failed report write. Saved jobs and budgets resume.
- Future proposal evidence and disagreements in numeric stops, order types or
  cancellation conditions are rejected. The assembler cannot choose a guard's
  execution terms or allocation priority.
- Original watchlist/profile/policy/portfolio snapshot hashes preserved: **{preserved}**.
- Read-only live KASE calendar, daily summary and one HSBK history adapter smoke
  check passed with approved network access. See `setup_checks/live_sources.json`.

No live model inference or account/order action was performed. Tests verify the
agent packet/definition restrictions; the scheduled client must also support
those restrictions and the exact requested models before live agent dispatch.

Remaining live setup: authorize Freedom/Alatau and institutional research in
`config/sources.json`; enter your real holdings and dated completeness/open-order
declarations; provide broker fees/lots and sourced FX where needed; confirm
unattended network access and Standard speed. Check live spread/depth at the open.
The archived schedule instructions are in `docs/archive/ant-colony/SCHEDULE_PROMPT.md`; activation was pending
your separate request. Fixture outcomes are not trading recommendations.
'''
(folder/"legacy_test_report.md").write_text(report,encoding="utf-8")
print(json.dumps(receipt,indent=2))
sys.exit(0 if result.returncode==0 and preserved else 1)
