"""High and low waters at tide gauges from TICON-4 constants (Hart-Davis, Dettmering, Seitz 2025, SEANOE doi:10.17882/109129, CC BY 4.0),
# pyTMD pinned below 3 (3.x moved arguments)
for checking FirstShift Race tide times against independent port predictions. FORECASTS, 20 Dec 2026.
Writes tidecheck/ticon-events.json: per gauge in the app's areas, every turning point (HW, LW, including both waters of a double high water)
between START and END (UTC), from a 5-minute harmonic prediction."""
import csv, json, os, sys, datetime as dt, collections, numpy as np, pyTMD
print('pyTMD', pyTMD.__version__)
try:
    from pyTMD.arguments import arguments
except Exception:
    from pyTMD.astro import arguments
START = dt.datetime(2026, 12, 19, 12); END = dt.datetime(2026, 12, 23, 0)
BOXES = [(43.0, 56.5, -12.6, 6.6), (-46.0, -28.0, 145.0, 160.0)]   # European areas; Tasman
if not os.path.exists('ticon4.csv'):
    import urllib.request
    open('ticon4.csv', 'wb').write(urllib.request.urlopen(urllib.request.Request('https://www.seanoe.org/data/00980/109129/data/122848.csv',
        headers={'User-Agent': 'FirstShift-Race-forecasts'}), timeout=600).read())
G = collections.OrderedDict()
for r in csv.DictReader(open('ticon4.csv', encoding='utf8', errors='replace')):
    la, lo = float(r['lat']), float(r['lon'])
    if not any(a <= la <= b and c <= lo <= d for a, b, c, d in BOXES): continue
    k = r['tide_gauge_name']
    g = G.setdefault(k, dict(name=k, lat=la, lon=lo, country=r['country'], type=r['type'], years=float(r['years_of_obs'] or 0),
                             quality=r['record_quality'], end=r['end_date'], con={}))
    g['con'][r['con'].lower()] = (float(r['amp']) / 100.0, float(r['pha']))
print('gauges in the areas', len(G))
t = np.arange(START, END, dt.timedelta(minutes=5)).astype('datetime64[s]').astype(float)
MJD = t / 86400.0 + 40587.0
skipped = collections.Counter(); out = []
cache = {}
for g in G.values():
    names = sorted(g['con'])
    key = tuple(names)
    if key not in cache:
        ok = []
        for n in names:
            try:
                pu, pf, G0 = arguments(MJD[:2], [n], deltat=0.0, corrections='FES'); ok.append(n)
            except Exception:
                skipped[n] += 1
        pu, pf, G0 = arguments(MJD, ok, deltat=0.0, corrections='FES')
        cache[key] = (ok, np.radians(G0) + pu, pf)
    ok, th, pf = cache[key]
    A = np.array([g['con'][n][0] for n in ok]); P = np.radians([g['con'][n][1] for n in ok])
    h = (pf * A * np.cos(th - P)).sum(axis=1)
    ev = []
    for i in range(1, len(h) - 1):
        x, y, z = h[i-1], h[i], h[i+1]
        hw = y >= x and y > z; lw = y <= x and y < z
        if hw or lw:
            F = x - 2*y + z; m = 0.5*(x - z)/F if F else 0.0; m = max(-1, min(1, m))
            tt = t[i] + m*300; hh = y - 0.25*(x - z)*m
            ev.append(['H' if hw else 'L', dt.datetime.utcfromtimestamp(tt).strftime('%Y-%m-%dT%H:%M'), round(hh, 3)])
    out.append(dict({k: v for k, v in g.items() if k != 'con'}, ncon=len(ok), events=ev))
print('constituents not known to pyTMD (left out):', dict(skipped))
json.dump(dict(source='TICON-4, Hart-Davis, Dettmering and Seitz (2025), SEANOE, doi:10.17882/109129, CC BY 4.0',
               start=START.isoformat(), end=END.isoformat(), gauges=out), open('tidecheck/ticon-events.json', 'w'))
# compact constants for the daily check: gauges with no flagged issues, one per place (longest record within 1 km)
keep = []
for g in sorted(G.values(), key=lambda g: -g['years']):
    if 'no obvious' not in g['quality'].lower(): continue
    if any(abs(g['lat'] - k['lat']) < 0.009 and abs(g['lon'] - k['lon']) < 0.014 for k in keep): continue
    keep.append(g)
json.dump(dict(source='TICON-4, Hart-Davis, Dettmering and Seitz (2025), SEANOE, doi:10.17882/109129, CC BY 4.0. Amplitude m, Greenwich phase lag deg.',
               gauges=[dict(name=g['name'], lat=g['lat'], lon=g['lon'], country=g['country'], years=g['years'],
                            con={k: [round(a, 4), round(p, 2)] for k, (a, p) in g['con'].items()}) for g in keep]),
          open('tidecheck/ticon-areas.json', 'w'), separators=(',', ':'))
print('gauges kept for the daily check', len(keep))
for n in ('dover-dov-gbr-bodc', 'brest-3-fra-refmar'):
    g = [o for o in out if o['name'] == n]
    if g: print(n, [e for e in g[0]['events'] if e[1].startswith('2026-12-20')])
