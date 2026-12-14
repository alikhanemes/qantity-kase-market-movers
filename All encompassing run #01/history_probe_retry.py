from cache_source import fetch
import json, pathlib
url=next(json.loads(p.read_text(encoding='utf8'))['url'] for p in pathlib.Path('cache').glob('*.json') if json.loads(p.read_text(encoding='utf8')).get('url','').endswith('symbol=ASKQp&resolution=D&from=1793145600&to=1795651200'))
b,m=fetch(url,refresh=True)
print(json.dumps(m,ensure_ascii=False))
print(b[:1000].decode('utf8','replace'))
