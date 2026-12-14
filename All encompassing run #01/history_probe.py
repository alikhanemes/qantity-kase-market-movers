import requests,datetime,json,sys
sys.stdout.reconfigure(encoding='utf8')
s=requests.Session();s.headers['User-Agent']='Mozilla/5.0'
from urllib.parse import urlencode
p={'symbol':'TQBR:HSBK','resolution':'D','from':int(datetime.datetime(2026,10,28,tzinfo=datetime.timezone.utc).timestamp()),'to':int(datetime.datetime(2026,11,26,tzinfo=datetime.timezone.utc).timestamp())}
r=s.get('https://kase.kz/tv-charts/securities/history',params=p,timeout=25);j=r.json();print(r.url,r.status_code,j.get('s'),len(j.get('t',[])));print(datetime.datetime.fromtimestamp(j['t'][0],datetime.timezone.utc).date() if j.get('t') else None,datetime.datetime.fromtimestamp(j['t'][-1],datetime.timezone.utc).date() if j.get('t') else None)
