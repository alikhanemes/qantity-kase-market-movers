"""User-requested per-share affordability filter, applied after universe scoring."""
import json,math
from run_screen import ROOT

def policy():return json.loads((ROOT/'selection_policy.json').read_text(encoding='utf-8'))

def price_eligibility(row):
    caps=policy()['price_caps'];cap=caps.get(row['currency']);price=row.get('last_price')
    if cap is None:return False,'unsupported_currency',None
    if price is None or not math.isfinite(price) or price<=0:return False,'price_unavailable',cap
    return (True,'within_cap',cap) if price<=cap else (False,'above_price_cap',cap)

def eligible_stocks(rows):return [r for r in rows if r['scope']=='stock' and price_eligibility(r)[0]]
