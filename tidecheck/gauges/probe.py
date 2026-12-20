"""Probe EA Hydrology API for long tide gauge records (FORECASTS, 20 Dec 2026)."""
import urllib.request, json
H = {'User-Agent': 'FirstShift-tide-research'}
def j(u): return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=300).read())
for q in ('Portsmouth', 'Bournemouth', 'Weymouth', 'Newhaven', 'Dover', 'Plymouth'):
    d = j(f'https://environment.data.gov.uk/hydrology/id/stations?observedProperty=waterLevel&search={q}')
    for s in d['items']:
        print('==', q, s.get('label'), s.get('notation'), s.get('lat'), s.get('long'), s.get('dateOpened'), s.get('status'))
        for m in s.get('measures', []):
            mid = m['@id'] if isinstance(m, dict) else m
            print('   measure', mid)
            try:
                r = j(mid.replace('http://', 'https://') + '/readings?mineq-date=2025-01-01&maxeq-date=2025-01-01&_limit=5')
                print('     2025-01-01 sample', [(x.get('dateTime'), x.get('value')) for x in r['items'][:3]])
                r = j(mid.replace('http://', 'https://') + '/readings?mineq-date=2019-06-01&maxeq-date=2019-06-01&_limit=2')
                print('     2019-06-01 sample', [(x.get('dateTime'), x.get('value')) for x in r['items'][:2]])
            except Exception as e: print('     readings error', e)
