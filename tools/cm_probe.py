"""Copernicus stores: when each last changed, against when we last collected it (FORECASTS window, 8 Dec 2026). Read only."""
import json, os, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import gate
st = json.load(urllib.request.urlopen('https://raw.githubusercontent.com/stuartgreenfield/firstshift-race-forecasts/site/status.json', timeout=20))
for src, u in gate.CMEMS.items():
    for f in ('/.zmetadata', '/time/.zarray', '/time/0'):
        try:
            with urllib.request.urlopen(urllib.request.Request(u + f, method='HEAD'), timeout=20) as r: print(src, f, r.status, r.headers.get('Last-Modified'), flush=True)
        except Exception as e: print(src, f, str(e)[:80], flush=True)
    v = st.get('received', {}).get(src, {}); print('  collected', v.get('run'), time.strftime('%d %b %H:%M', time.gmtime(v['at'])) if v.get('at') else None, flush=True)
fake = dict(st); fake['built'] = '2026-12-08T00:00Z'
print('gate (newer-run rule only):', gate.decide('schedule', fake)[1], flush=True)
