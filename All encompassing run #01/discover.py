import json,re,sys
from concurrent.futures import ThreadPoolExecutor
from cache_source import fetch,ROOT

def state(url):
    b,m=fetch(url)
    match=re.search(r'<script id="ng-state" type="application/json">(.*?)</script>',b.decode('utf-8'),re.S)
    return json.loads(match[1]) if match else {}

def bodies(url,endpoint):
    return [v['b'] for v in state(url).values() if isinstance(v,dict) and v.get('u')==endpoint]

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main,_=fetch('https://kase.kz/main-6W2JV6YU.js')
    urls=['https://kase.kz/'+p[2:] for p in set(re.findall(r'[.]/[^`"\s]+\.js',main.decode()))]
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(fetch,urls))
    for (b,m) in results:
        s=b.decode('utf-8',errors='replace')
        for word in ['trade-results','getSecurities','instruments/securities','getCalendar','kase-global']:
            for mat in list(re.finditer(re.escape(word),s))[:5]:
                print(m['url'],word,s[max(0,mat.start()-170):mat.end()+400])
