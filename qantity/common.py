from __future__ import annotations
import hashlib
import json
import os
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

TZ = timezone(timedelta(hours=5), "Astana")

def now():
    return datetime.now(TZ)

def stamp():
    return now().isoformat(timespec="seconds")

def read_json(path, default=None):
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8-sig")) if p.exists() else default

def digest(value):
    data = value if isinstance(value, bytes) else json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(data).hexdigest()

def write_text(path, text, immutable=False):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if immutable and p.exists():
        if p.read_text(encoding="utf-8") != text:
            raise ValueError(f"Refusing to rewrite saved evidence: {p}")
        return
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, p)

def write_json(path, value, immutable=False):
    text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    write_text(path, text, immutable=immutable)

@contextmanager
def run_lock(run):
    run.mkdir(parents=True, exist_ok=True)
    lock = run / ".runner.lock"
    try:
        with lock.open("x", encoding="utf-8") as file:
            file.write(stamp())
    except FileExistsError as exc:
        raise ValueError(f"Run locked: {lock}. If no runner is active, remove this exact lock file manually.") from exc
    try:
        yield
    finally:
        lock.unlink()

def cutoff_for(day):
    return datetime.fromisoformat(str(day) + "T08:00:00+05:00")

def parse_time(value):
    d = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if d.tzinfo is None:
        raise ValueError("Timestamp must include timezone")
    return d
