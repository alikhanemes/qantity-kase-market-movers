import json,pathlib
from concurrent.futures import ThreadPoolExecutor,as_completed
from cache_source import fetch,CACHE
url_status={}
for p in CACHE.glob('*.json'):
 try:
  m=json.loads(p.read_text(encoding='utf-8'));u=m.get('url','')
  if '/tv-charts/securities/history?' in u and 'from=1793059200&to=1793145600' in u:url_status[u]=m.get('status')
 except Exception:pass
urls=[u for u,s in url_status.items() if s!=200]
print('retrying only failed baseline URLs:',len(urls))
results=[]
with ThreadPoolExecutor(max_workers=4) as pool:
 futures={pool.submit(fetch,u,True):u for u in urls}
 for f in as_completed(futures):
  u=futures[f]
  try:
   b,m=f.result();results.append((m.get('status'),u))
  except Exception as e:results.append((str(e),u))
from collections import Counter
print('statuses:',dict(Counter(s for s,u in results)))
for s,u in results:
 if s!=200:print(s,u)
