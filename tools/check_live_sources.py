"""Small read-only endpoint smoke check; never mixes after-cutoff data into a run."""
import json
import sys
from pathlib import Path
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from qantity.calendar import fetch_calendar
from qantity.data import fetch_cached, history_url
from qantity.common import stamp, write_json

root=Path(__file__).resolve().parents[1]
folder=root/"setup_checks"
report={"checked_at":stamp(),"purpose":"Read-only adapter smoke check; not premarket evidence","checks":[]}
try:
    calendar=fetch_calendar(folder)
    row=next(r for r in calendar["rows"] if r["date0"]=="2026-11-26")
    report["checks"].append({"source":calendar["source_url"],"retrieved_at":calendar["retrieved_at"],"result":"PASS","calendar_row":row})
except Exception as exc:
    report["checks"].append({"source":"KASE calendar","result":"FAILED","reason":str(exc)})
for url in ("https://kase.kz/api/trade-results/shares",history_url("HSBK",date(2026,11,23),date(2026,11,26))):
    try:
        body,meta=fetch_cached(url,folder/"raw")
        payload=json.loads(body)
        good = isinstance(payload,list) if "trade-results" in url else isinstance(payload,dict) and payload.get("s") in ("ok","no_data")
        report["checks"].append({"source":url,"retrieved_at":meta["retrieved_at"],"result":"PASS" if good else "SCHEMA_CHANGED"})
    except Exception as exc:
        report["checks"].append({"source":url,"result":"FAILED","reason":str(exc)})
write_json(folder/"live_sources.json",report)
print(json.dumps(report,indent=2))
