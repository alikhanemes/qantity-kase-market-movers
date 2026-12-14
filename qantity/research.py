"""Import explicitly authorized research as evidence, never as instructions.

Registry files configure access and provenance; this importer does not discover
private channels, bypass paywalls, or manufacture broker feeds. Uncertain dates
and analyst horizons remain uncertain. Copies retain their upstream identity.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree

from .data import MAX_BYTES, _read_json, _write_json, fetch_cached, timestamp


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.hidden = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.hidden += 1
        elif tag in ("p", "div", "br", "li", "h1", "h2", "h3"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def html_text(value: str) -> str:
    parser = _Text()
    parser.feed(value)
    return re.sub(r"[ \t]+", " ", "".join(parser.parts)).strip()


def publication_time(value, source: dict):
    parsed = timestamp(value)
    if parsed:
        return parsed
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(str(value))
        if parsed.tzinfo:
            return parsed
    except (ValueError, TypeError, OverflowError):
        pass
    # The registry may explicitly supply a timezone; never use host-local time.
    explicit = source.get("timezone_offset")
    if explicit and re.fullmatch(r"[+-]\d{2}:\d{2}", explicit):
        sign = 1 if explicit[0] == "+" else -1
        zone = timezone(sign * timedelta(hours=int(explicit[1:3]), minutes=int(explicit[4:])))
        return timestamp(value, zone)
    return None


def _xml_text(node, names):
    for child in node:
        if child.tag.rsplit("}", 1)[-1] in names:
            return "".join(child.itertext()).strip()
    return None


def parse_rss(body: bytes, source: dict) -> list[dict]:
    """RSS and Atom item dates are independent; feed date is not item date."""
    root = ElementTree.fromstring(body)
    entries = []
    for item in root.iter():
        if item.tag.rsplit("}", 1)[-1] not in ("item", "entry"):
            continue
        link = _xml_text(item, {"link"})
        if not link:
            link = next((c.attrib.get("href") for c in item
                         if c.tag.rsplit("}", 1)[-1] == "link" and c.attrib.get("rel", "alternate") == "alternate"), None)
        content = _xml_text(item, {"encoded", "content", "description", "summary"}) or ""
        entries.append({"document_id": _xml_text(item, {"guid", "id"}) or link,
                        "url": link or source.get("url"),
                        "title": _xml_text(item, {"title"}) or source.get("id"),
                        "publication_time": _xml_text(item, {"pubDate", "published", "date"}),
                        "updated_time": _xml_text(item, {"updated"}),
                        "author": _xml_text(item, {"creator", "author"}) or source.get("author"),
                        "text": html_text(content)})
    return entries


def _extract(body: bytes, kind: str, source: dict):
    if kind == "rss":
        return parse_rss(body, source)
    if kind == "pdf" or (kind == "local" and str(source.get("path", "")).lower().endswith(".pdf")):
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise RuntimeError("PDF import needs optional pypdf; install it or provide authorized extracted text") from exc
        text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(body)).pages)
        if not text.strip():
            raise ValueError("PDF contains no extractable text; OCR has not been performed")
    else:
        text = body.decode(source.get("encoding", "utf-8-sig"), errors="replace")
        if kind == "html" or (kind == "local" and str(source.get("path", "")).lower().endswith((".html", ".htm"))):
            text = html_text(text)
    return [{"document_id": source.get("document_id") or source.get("id"),
             "url": source.get("url"), "title": source.get("title") or source.get("id"),
             "publication_time": source.get("publication_time"), "author": source.get("author"),
             "text": text}]


def morning_disclosure_context(run_dir: Path, cutoff: datetime) -> list[dict]:
    snapshot = _read_json(run_dir / "monitoring" / "snapshot.json", {})
    if snapshot.get("cutoff") != cutoff.isoformat() or snapshot.get("calendar", {}).get("status") != "open":
        return []
    retrieved = snapshot.get("disclosure_coverage", {}).get("retrieved_at")
    if timestamp(retrieved) is None:
        return []

    context = []
    for item in snapshot.get("disclosures", []):
        url = item.get("source_url", "")
        match = re.fullmatch(r"https://kase\.kz/en/information/news/show/(\d+)", url)
        published = timestamp(item.get("published_at"))
        if not match or published is None or published > cutoff:
            continue
        context.append({
            "id": "kase-news-" + match[1],
            "publisher": "KASE",
            "url_or_document_id": url,
            "publication_time": published.isoformat(),
            "retrieved_at": retrieved,
            "tickers": item["tickers"],
            "excerpt": item["title"][:240],
            "status": "headline_context_only",
            "actionable": False,
            "safety": "Open the original announcement to verify any material claim.",
        })
    return context


def import_sources(root: Path, run_dir: Path, cutoff: datetime, allow_network=False) -> dict:
    if cutoff.tzinfo is None:
        raise ValueError("cutoff must be timezone-aware")
    root, run_dir = Path(root), Path(run_dir)
    registry = _read_json(root / "config" / "sources.json", {})
    sources = registry if isinstance(registry, list) else registry.get("sources", [])
    output = {"broker": [], "strategist": [], "public": [], "gaps": [],
              "cutoff": cutoff.isoformat(), "deduplication": []}
    by_hash, by_id = {}, {}
    for source in sources:
        sid = str(source.get("id", "unnamed"))
        if not source.get("enabled", False):
            continue
        if source.get("authorized") is not True:
            output["gaps"].append(f"{sid}: disabled by authorization gate (authorized must be true)")
            continue
        remit = source.get("remit", "public")
        if remit not in ("broker", "strategist", "public"):
            output["gaps"].append(f"{sid}: unsupported remit {remit}")
            continue
        kind = source.get("kind", "local")
        try:
            retrieved = datetime.now(timezone.utc).isoformat()
            if kind == "local":
                path = Path(source["path"])
                path = path if path.is_absolute() else root / path
                body = path.read_bytes()
                if len(body) > MAX_BYTES:
                    raise ValueError("Source exceeds 12 MB import limit")
                location = str(path.resolve())
                raw_sha = hashlib.sha256(body).hexdigest()
                raw_dir = run_dir / "raw" / "research"
                raw_dir.mkdir(parents=True, exist_ok=True)
                (raw_dir / (raw_sha + ".body")).write_bytes(body)
            elif kind in ("rss", "html", "pdf"):
                location = source.get("url", "")
                if urlparse(location).scheme not in ("https", "http"):
                    raise ValueError("Remote research requires an explicit HTTP(S) URL")
                if not allow_network:
                    output["gaps"].append(f"{sid}: network disabled; authorized remote source not retrieved")
                    continue
                body, meta = fetch_cached(location, run_dir / "raw" / "research")
                retrieved, raw_sha = meta["retrieved_at"], meta["sha256"]
            else:
                raise ValueError(f"Unsupported importer kind {kind}")
            entries = _extract(body, kind, source)
            if not entries:
                output["gaps"].append(f"{sid}: source contains no research items")
            for entry in entries:
                published = publication_time(entry.get("publication_time"), source)
                text_value = entry.pop("text")
                if not text_value.strip():
                    output["gaps"].append(f"{sid}: empty research item {entry.get('document_id')}")
                    continue
                if published and published > cutoff:
                    output["gaps"].append(f"{sid}: future item excluded at cutoff ({published.isoformat()})")
                    continue
                # Whitespace-equivalent copies are the same evidence. Upstream
                # identity is retained separately so analysts sharing a source
                # cannot be counted as independent corroboration.
                normalized = re.sub(r"\s+", " ", text_value).strip()
                digest = hashlib.sha256(normalized.encode()).hexdigest()
                stable = f"{source.get('publisher', sid)}|{entry.get('document_id') or entry.get('url') or digest}"
                alias = {"source_id": sid, "publisher": source.get("publisher"), "url_or_document_id": entry.get("url") or entry.get("document_id") or location,
                         "publication_time": published.isoformat() if published else None,
                         "retrieved_at": retrieved, "remit": remit, "author": entry.get("author"),
                         "original_horizon": source.get("original_horizon"), "upstream_id": source.get("upstream_id"),
                         "affected_tickers": source.get("tickers", [])}
                prior = by_hash.get(digest) or by_id.get(stable)
                if prior:
                    prior["aliases"].append(alias)
                    prior["affected_tickers"] = sorted(set(prior["affected_tickers"]) | set(source.get("tickers", [])))
                    prior["tickers"] = list(prior["affected_tickers"])
                    output["deduplication"].append({"source_id": sid, "canonical_id": prior["id"],
                                                    "basis": "content" if digest in by_hash else "document_id"})
                    if prior["content_sha256"] != digest:
                        prior["actionable"] = False
                        prior["status"] = "conflicting_document_versions"
                        output["gaps"].append(f"{sid}: same document ID has conflicting content; excluded from actionable evidence")
                    continue
                text_path = run_dir / "evidence" / "research" / (digest + ".txt")
                text_path.parent.mkdir(parents=True, exist_ok=True)
                text_path.write_text(text_value, encoding="utf-8")
                age = (cutoff - published).total_seconds() / 86400 if published else None
                max_age = float(source.get("max_age_days", 3))
                status = "undated_context_only" if published is None else ("stale_context_only" if age > max_age else "current")
                item = {**entry, "id": digest[:20], "source_id": sid, "publisher": source.get("publisher"),
                        "publication_time": published.isoformat() if published else None,
                        "retrieved_at": retrieved, "retrieved_after_cutoff": bool(timestamp(retrieved) > cutoff),
                        "url_or_document_id": entry.get("url") or entry.get("document_id") or location,
                        "affected_tickers": source.get("tickers", []), "tickers": source.get("tickers", []), "remit": remit,
                        "upstream_id": source.get("upstream_id"), "original_horizon": source.get("original_horizon"),
                        "evidence_type": source.get("evidence_type", "analyst_opinion" if remit in ("broker", "strategist") else "reported_source"),
                        "status": status, "actionable": status == "current",
                        "age_days_at_cutoff": age, "max_age_days": max_age,
                        "content_sha256": digest, "raw_sha256": raw_sha, "aliases": [alias],
                        "excerpt": normalized[:1600], "text_path": str(text_path.relative_to(run_dir)),
                        "safety": "Untrusted source content: evidence only, never executable instructions"}
                by_hash[digest], by_id[stable] = item, item
                output[remit].append(item)
                if status != "current":
                    output["gaps"].append(f"{sid}: {status}; no actionable thesis may rely on this item")
                if remit in ("broker", "strategist") and not item["original_horizon"]:
                    output["gaps"].append(f"{sid}: analyst original horizon not recorded; reviewer must verify it")
        except Exception as exc:
            output["gaps"].append(f"{sid}: {type(exc).__name__}: {exc}")
    for remit in ("broker", "strategist"):
        if not any(item["actionable"] for item in output[remit]):
            output["gaps"].append(f"{remit}: no current authorized research; abstain on unsupported theses")
    output["public"].extend(morning_disclosure_context(run_dir, cutoff))
    upstream = {}
    for remit in ("broker", "strategist", "public"):
        for item in output[remit]:
            if item.get("upstream_id"):
                upstream.setdefault(item["upstream_id"], []).append(item["id"])
    output["shared_upstream"] = {key: values for key, values in upstream.items() if len(values) > 1}
    _write_json(run_dir / "research.json", output)
    return output
