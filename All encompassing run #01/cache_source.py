"""Public-source cache. Every URL has a timestamp, SHA256 and HTTP status."""
import hashlib, json, time, os
from pathlib import Path
from datetime import datetime, timezone
import requests

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / 'cache'
CACHE.mkdir(exist_ok=True)

def fetch(url, refresh=False):
    key = hashlib.sha256(url.encode()).hexdigest()[:24]
    meta_path = CACHE / (key + '.json')
    body_path = CACHE / (key + '.body')
    if meta_path.exists() and body_path.exists() and not refresh:
        meta = json.loads(meta_path.read_text(encoding='utf-8'))
        return body_path.read_bytes(), meta
    if os.environ.get('KASE_OFFLINE')=='1':
        raise RuntimeError('Offline reproduction: missing cached source '+url)
    try:
        r = requests.get(url, timeout=60, headers={'User-Agent':'KASE-universe-research/1.0 (public data; cached)'})
        data = r.content
        meta = dict(url=url, final_url=r.url, status=r.status_code, retrieved_at=datetime.now(timezone.utc).isoformat(), content_type=r.headers.get('Content-Type',''), sha256=hashlib.sha256(data).hexdigest(), bytes=len(data), file=body_path.name)
    except requests.RequestException as e:
        data = b''
        meta = dict(url=url,status=0,retrieved_at=datetime.now(timezone.utc).isoformat(),error=str(e),bytes=0,file=body_path.name)
    body_path.write_bytes(data)
    meta_path.write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
    return data,meta

if __name__ == '__main__':
    import sys
    for url in sys.argv[1:]:
        data, meta = fetch(url)
        print(json.dumps(meta,ensure_ascii=False))
