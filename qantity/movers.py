"""Entry point for the QAntity KASE-wide market movers brief."""

import argparse
from datetime import date, timedelta
from decimal import Decimal
import json
from pathlib import Path

from . import isolated, movers_research as research
from .calendar import retrieve_calendar
from .common import cutoff_for, now, read_json, run_lock, stamp, write_json, write_text
from .movers_feed import DAILY_URL, TABS, build_snapshot, calendar_session, compare


def last_snapshot(root, day):
    for path in sorted((root / "runs").glob("????-??-??/movers/snapshot.json"), reverse=True):
        if path.parents[1].name >= str(day):
            continue
        snapshot = read_json(path)
        if any(market["status"] == "screened" and any(row["last"] for row in market["rows"].values())
               for market in snapshot["markets"].values()):
            return snapshot
    return None


def scan(root, folder, day, capture):
    saved = read_json(folder / "screen.json")
    if saved is not None:
        return saved
    capture = read_json(folder / "capture.json", capture)
    snapshot = build_snapshot(capture, day)
    if snapshot["status"] != "verified":
        return snapshot
    with run_lock(folder):
        saved = read_json(folder / "screen.json")
        if saved is not None:
            return saved
        frozen = read_json(folder / "snapshot.json")
        if frozen is None:
            write_json(folder / "capture.json", capture, immutable=True)
            write_json(folder / "snapshot.json", snapshot, immutable=True)
        else:
            snapshot = frozen
        result = dict(compare(last_snapshot(root, day), snapshot), status="screened",
                      run_date=str(day), cutoff=cutoff_for(day).isoformat(),
                      screened_at=stamp())
        write_json(folder / "screen.json", result, immutable=True)
        return result


def run_probe(folder, day, retry):
    if research.ready(folder, day):
        return {"passed": True, "status": "already_verified"}
    probes = sorted((folder / "probe").glob("attempt-*"))
    if probes and not retry:
        frozen = read_json(probes[-1] / "probe_result.json")
        if frozen is not None:
            return frozen
    return isolated.probe(folder / "probe" / f"attempt-{1 + len(probes):03d}")


def check_evidence(folder, screen, day, path):
    existing = read_json(folder / "evidence.json")
    if path is None:
        return existing or {"sources": {}, "searches": []}
    value = research.admit_evidence(read_json(path), screen["gainers"], day)
    write_json(folder / "evidence.json", value, immutable=True)
    return value


def assessment_inputs(evidence, keys):
    key_set = set(keys)
    relevant = {sid: src for sid, src in evidence["sources"].items() if set(src["keys"]) & key_set}
    coverage = [item for item in evidence["searches"] if item["key"] in keys]
    return relevant, coverage


def run_research(folder, screen, day, phase, evidence):
    if not screen["gainers"]:
        return {"status": "no_candidates", "results": []}
    if not research.ready(folder, day):
        return {"status": "blocked", "reason": "Same-day isolated Luna canary required", "results": []}
    if phase != "plan" and not (folder / "evidence.json").exists():
        return {"status": "blocked", "reason": "Public source and search receipt required", "results": []}
    workers = folder / "workers"
    if phase == "connect":
        cards = read_json(folder / "review-results.json", {}).get("results", [])
        cards = {item["keys"][0]: item for item in cards if "error" not in item}
        movers = screen["gainers"]
        keys = [row["key"] for row in movers]
        sources, _ = assessment_inputs(evidence, keys)
        jobs = []
        if len({key for source in sources.values() for key in source["keys"]}) >= 2:
            quotes = [{field: row[field] for field in ("key", "change_pct", "deals", "session", "thin_prints")}
                      for row in movers]
            jobs.append((keys, {"movers": quotes, "research": [cards[k] for k in keys if k in cards],
                               "sources": list(sources.values())}, sources))
    else:
        jobs = []
        for mover in screen["gainers"]:
            keys = [mover["key"]]
            packet = {"move": mover, "cutoff": screen["cutoff"]}
            sources = {}
            if phase == "review":
                sources, coverage = assessment_inputs(evidence, keys)
                packet.update(sources=list(sources.values()), parent_searches=coverage)
            jobs.append((keys, packet, sources))
    results = research.dispatch(workers, phase, jobs)
    value = {"status": "completed", "phase": phase, "results": results}
    write_json(folder / f"{phase}-results.json", value)
    return value


def accept_parent(folder, screen, evidence, path):
    if path is None:
        return read_json(folder / "parent-analysis.json", {"assessments": [], "connections": []})
    raw = read_json(path)
    keys = {row["key"] for row in screen["gainers"]}
    sources = evidence["sources"]
    assessments = []
    for item in raw["assessments"]:
        key = item["key"]
        if key not in keys or any(record["keys"] == [key] for record in assessments):
            raise ValueError("Unknown or repeated parent assessment key")
        answer = dict(item, tool_calls=[], searches=[])
        assessments.append(dict(research.validate_answer(answer, "review", [key], sources), keys=[key]))
    connections = research.validate_answer(
        dict(connections=raw["connections"], tool_calls=[], searches=[]), "connect", sorted(keys), sources
    )
    result = dict(connections, assessments=assessments)
    write_json(folder / "parent-analysis.json", result, immutable=True)
    return result


def cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def report(folder, screen, evidence, parent, day):
    snapshot = read_json(folder / "snapshot.json")
    review = read_json(folder / "review-results.json", {}).get("results", [])
    checked = {item["keys"][0]: item for item in review if "error" not in item}
    parent_cards = {item["keys"][0]: item for item in parent["assessments"]}
    covered = {**parent_cards, **checked}
    report_time = stamp()
    lines = [f"# KASE Market Movers · {day}", "",
             f"Completed KASE session **{screen['session']}**. "
             f"Evidence cutoff **{screen['cutoff']}**. Report generated **{report_time}**.", ""]
    if screen["baseline_session"]:
        lines += [f"Baseline **{screen['baseline_session']}** from the **{screen['baseline_run']}** saved run.", ""]
    else:
        lines += ["This run establishes the first available price baseline.", ""]
    if screen["baseline_session"] == screen["session"]:
        lines += ["The official tables contain the same completed session as the baseline.", ""]

    lines += ["## Gains of at least 2%", ""]
    if screen["gainers"]:
        lines += ["| KASE instrument | Market | Prior → latest | Net | Deals | Turnover (mn KZT) | Note |",
                  "|---|---|---:|---:|---:|---:|---|"]
        for row in screen["gainers"]:
            issue = "Thin trading" if row["thin_prints"] else ""
            lines.append(f"| {row['ticker']} ({row['mode']}) | {TABS[row['market']][0]} | "
                         f"{row['baseline_price']} → {row['last']} | +{Decimal(row['change_pct']):.2f}% | "
                         f"{row['deals']} | {row['turnover_mln_kzt'] or '—'} | {issue} |")
        lines += ["", "## Catalyst evidence", ""]
        lines += [f"{len(checked)} Luna reviews and {len(parent_cards.keys() - checked.keys())} parent assessments "
                  f"for {len(screen['gainers'])} qualifying listings.", ""]
        if not research.ready(folder, day):
            lines += ["The isolated Luna startup check did not pass for this run.", ""]
        for row in screen["gainers"]:
            key = row["key"]
            item = covered.get(key)
            searches = [record for record in evidence["searches"] if record["key"] == key]
            if item:
                links = []
                for sid in item["source_ids"]:
                    source = evidence["sources"][sid]
                    when = source["published_at"] or "publication time unverified"
                    links.append(f"[{cell(source['title'])}](<{source['url']}>) ({when})")
                end = f" {' · '.join(links)}" if links else ""
                lines.append(f"- **{key} · {item['confidence']}.** {item['finding']} "
                             f"Check against {item['counterevidence']}{end}")
                if key in checked and key in parent_cards and parent_cards[key]["confidence"] != item["confidence"]:
                    other = parent_cards[key]
                    lines.append(f"  - Parent assessment ({other['confidence']}). {other['finding']}")
            else:
                lines.append(f"- **{key} · unresolved.** {len(searches)} public searches recorded. "
                             "No completed assessment is available.")
    elif any(record["compared"] for record in screen["coverage"].values()):
        lines.append("No comparable local price in the screened data rose by at least 2%.")
    else:
        lines.append("The available snapshots yielded no comparable price pairs for this run.")
    lines.append("")

    links = [edge for item in read_json(folder / "connect-results.json", {}).get("results", [])
             for edge in item.get("connections", [])]
    links.extend(parent["connections"])
    if screen["gainers"]:
        lines += ["## Cross-market connections", ""]
        if not links:
            lines.append("No cross-market connection reached the evidence threshold.")
        for edge in links:
            refs = [evidence["sources"][sid] for sid in edge["source_ids"]]
            citations = " · ".join(f"[{cell(s['title'])}](<{s['url']}>)" for s in refs)
            lines.append(f"- **{', '.join(edge['keys'])} · {edge['confidence']}.** "
                         f"{edge['mechanism']} Counterevidence or limits: {edge['counterevidence']} {citations}")
        lines.append("")

    lines += ["## Market coverage", "",
              "| KASE results tab | Status | Published rows | Priced | Compared | Qualified |",
              "|---|---|---:|---:|---:|---:|"]
    for key, totals in screen["coverage"].items():
        lines.append(f"| {TABS[key][0]} | {cell(totals.get('reason', totals['status']))} | "
                     f"{totals['published_rows']} | {totals['traded']} | {totals['compared']} | {totals['qualified']} |")
    lines += ["", f"Coverage counts describe published regular-deal rows in the [official KASE results]({DAILY_URL}).",
              "Repo and swap rates provide financing context.",
              "", "## KASE notice review", ""]
    lines += [f"- {item['scope']} [KASE notice or schedule]({item['url']})" for item in snapshot["notices"]["sources"]]
    content = "\n".join(lines) + "\n"
    write_text(folder / "report.md", content)
    unresolved = sum(covered.get(row["key"], {}).get("confidence", "unresolved") == "unresolved"
                     for row in screen["gainers"])
    return {"status": "published", "report": str(folder / "report.md"), "gainers": len(screen["gainers"]),
            "luna_reviews": len(checked), "unresolved": unresolved}


def cli(args):
    day = args.date or now().date()
    root = args.root.resolve()
    folder = root / "runs" / str(day) / "movers"
    if args.action == "calendar":
        receipt = read_json(args.input) if args.input else retrieve_calendar()
        receipt["rows"] = [row for row in receipt["rows"]
                           if day - timedelta(days=40) <= date.fromisoformat(row["date0"]) <= day]
        session = calendar_session(receipt, day)
        return {"status": "open" if session else "closed", "prior_session": str(session) if session else None,
                "calendar": receipt}
    if args.action == "scan":
        return scan(root, folder, day, read_json(args.input, {}) if args.input else {})
    screen = read_json(folder / "screen.json")
    if screen is None:
        return {"status": "unverified", "reason": "Screen missing for this verified trading date"}
    with run_lock(folder):
        if args.action == "probe":
            return run_probe(folder, day, args.retry)
        if args.action in ("plan", "review", "connect"):
            evidence = check_evidence(folder, screen, day, args.input)
            return run_research(folder, screen, day, args.action, evidence)
        evidence = check_evidence(folder, screen, day, args.evidence)
        parent = accept_parent(folder, screen, evidence, args.input)
        return report(folder, screen, evidence, parent, day)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("calendar", "scan", "probe", "plan", "review", "connect", "publish"))
    parser.add_argument("--date", type=date.fromisoformat, help="Astana run date, defaults to today")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--input", type=Path)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--retry", action="store_true", help="Preserve the failed probe and try a new one")
    args = parser.parse_args()
    try:
        result = cli(args)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        result = {"status": "unverified", "reason": str(exc)}
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 1 if result.get("status") == "unverified" else 0


if __name__ == "__main__":
    raise SystemExit(main())
