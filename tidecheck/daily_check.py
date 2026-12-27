"""Daily tide-times accuracy check for FirstShift Race (FORECASTS, 20 Dec 2026; Stuart chose it 14:5x).
For every area pack on the data site (branch 'site', the same data both Race apps get), the app's own high/low water method
(a copy of tidehere.js in the TOOLS test build: hourly sea level, turning points refined by a parabola, then pairs closer than
0.3 m merged) is run at each tide gauge in the area, and the times compared with predictions from the gauge's TICON-4 harmonic
constants (CC BY 4.0). Prints a short report for the 07:00 email and writes tidecheck/accuracy-latest.json.
Run: python3 tidecheck/daily_check.py [YYYY-MM-DD]   (needs gh signed in, numpy, pyTMD<3)
Caution: TICON-4 has 40 constituents; on open coasts it agrees with UKHO to about 5 to 10 min, at shallow-water ports
(Solent, Dutch coast) it is itself 20 to 30 min out, so treat those places as rough."""
import json, os, sys, subprocess, datetime as dt, statistics as st, warnings, numpy as np
warnings.filterwarnings('ignore')
try:
    from pyTMD.arguments import arguments
except Exception:
    sys.exit('needs pyTMD below version 3: pip install "pyTMD<3"')
REPO = 'stuartgreenfield/firstshift-race-forecasts'; BR = os.environ.get('TIDECHECK_BRANCH', 'site')
HERE = os.path.dirname(os.path.abspath(__file__)); CACHE = os.path.join(HERE, '.packs'); os.makedirs(CACHE, exist_ok=True)
D = dt.datetime.strptime(sys.argv[1], '%Y-%m-%d') if len(sys.argv) > 1 else dt.datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
T0 = D.replace(tzinfo=dt.timezone.utc).timestamp(); SPAN = 48   # hours checked from 00:00 UTC on the day
def gh(path, raw=False):
    try:
        cmd = ['gh', 'api'] + (['-H', 'Accept: application/vnd.github.raw'] if raw else []) + [path]
        return subprocess.run(cmd, check=True, capture_output=True).stdout
    except Exception:   # no gh: the repository is public, so the plain API works
        import urllib.request
        h = {'User-Agent': 'FirstShift-tide-check', 'Accept': 'application/vnd.github.raw' if raw else 'application/vnd.github+json'}
        return urllib.request.urlopen(urllib.request.Request('https://api.github.com/' + path, headers=h), timeout=120).read()
tree = json.loads(gh(f'repos/{REPO}/git/trees/{BR}?recursive=1'))['tree']
blobs = {t['path']: t['sha'] for t in tree if t['type'] == 'blob'}
def fetch(path):
    f = os.path.join(CACHE, blobs[path])
    if not os.path.exists(f): open(f, 'wb').write(gh(f'repos/{REPO}/git/blobs/{blobs[path]}', raw=True))
    return f
# ---- app method (tidehere.js) ----
def sample(f, a, lat, lon, k):
    y = (lat - f['lat0']) / f['dlat']; x = (lon - f['lon0']) / f['dlon']
    if y < 0 or x < 0 or y > f['ny'] - 1 or x > f['nx'] - 1: return float('nan')
    i = min(f['ny'] - 2, int(y)); j = min(f['nx'] - 2, int(x)); fy = y - i; fx = x - j; s = w = 0.0
    for di, dj, ww in ((0, 0, (1-fy)*(1-fx)), (0, 1, (1-fy)*fx), (1, 0, fy*(1-fx)), (1, 1, fy*fx)):
        if ww <= 0: continue
        r = f['rows'][i + di]; jj = j + dj
        if not r or jj < r[0] or jj > r[1]: continue
        v = a[f['h']['off'] + k * f['plane'] + r[2] + jj - r[0]]
        if v == -32768: continue
        s += v * f['h']['scale'] * ww; w += ww
    return s / w if w else float('nan')
def app_events(f, a, t0, lat, lon):
    d = [(h, m) for k, h in enumerate(f['hours']) for m in [sample(f, a, lat, lon, k)] if m == m]
    v = []
    for w in range(1, len(d) - 1):
        x, g, b = d[w-1][1], d[w][1], d[w+1][1]; y = g >= x and g > b
        if y or (g <= x and g < b):
            F = x - 2*g + b; M = max(-1, min(1, 0.5*(x-b)/F if F else 0))
            v.append(dict(hw=y, t=d[w][0] + M, h=g - 0.25*(x-b)*M))
    while True:
        k = -1; C = 0.3
        for S in range(len(v) - 1):
            q = abs(v[S]['h'] - v[S+1]['h'])
            if q < C: C = q; k = S
        if k < 0: break
        i = 1 if (k == 0 and len(v) > 2 and v[0]['hw']) else k; del v[i:i+2]
    return [('H' if e['hw'] else 'L', (t0 + 3600*e['t'] - T0) / 60) for e in v], len(d)
# ---- gauge predictions (TICON-4) ----
TG = json.load(open(os.path.join(HERE, 'ticon-areas.json')))['gauges']
tt = T0 + np.arange(-120, (SPAN + 2) * 60, 5) * 60.0; MJD = tt / 86400 + 40587.0; ARG = {}
def gauge_events(g):
    names = tuple(sorted(n for n in g['con']))
    if names not in ARG:
        ok = []
        for n in names:
            try: arguments(MJD[:2], [n], deltat=0.0, corrections='FES'); ok.append(n)
            except Exception: pass
        pu, pf, G0 = arguments(MJD, ok, deltat=0.0, corrections='FES'); ARG[names] = (ok, np.radians(G0) + pu, pf)
    ok, th, pf = ARG[names]
    A = np.array([g['con'][n][0] for n in ok]); P = np.radians([g['con'][n][1] for n in ok]); h = (pf * A * np.cos(th - P)).sum(1)
    ev = []
    for i in range(1, len(h) - 1):
        x, y, z = h[i-1], h[i], h[i+1]
        if (y >= x and y > z) or (y <= x and y < z):
            F = x - 2*y + z; m = max(-1, min(1, 0.5*(x-z)/F if F else 0)); ev.append(('H' if y > x else 'L', (tt[i] + 300*m - T0) / 60))
    return [e for e in ev if 0 <= e[1] <= SPAN * 60]
# ---- compare ----
# 27 Dec 2026 (Stuart 20:21 'yes'): where the tide is very small the water stands almost level for hours, or has two small humps, so the moment of
# high or low water means little (Port Ellen, Arklow). Places with a spring range (twice M2 + S2) under SMALL m are listed on their own line, never as faults.
SMALL = 1.0
def spring(g):
    c = {k.lower(): float(v[0]) for k, v in g['con'].items()}
    return 2 * (c.get('m2', 0) + c.get('s2', 0))
small = {}
areas = sorted({p.split('/')[0] for p in blobs if p.endswith('/pack/pack.json')})
report = dict(date=D.strftime('%Y-%m-%d'), branch=BR, areas={}); lines = []
for ar in areas:
    P = json.load(open(fetch(f'{ar}/pack/pack.json')))
    lev = [l for l in P['layers'] if l.get('kind') == 'level']
    if not lev:
        report['areas'][ar] = dict(none=True); lines.append(f'{ar}: no sea level layer, so the app shows no high or low water'); continue
    L = ([l for l in lev if l['id'] == 'nwsssh'] or lev)[0]; f = L['full']
    a = np.fromfile(fetch(f'{ar}/pack/{f["file"]}'), '<i2')
    rows = []
    for g in TG:
        app, n = app_events(f, a, P['t0'], g['lat'], g['lon'])
        if n < 24: continue
        ref = gauge_events(g); dH, dL = [], []
        for k, t in ref:
            c = [x for x in app if x[0] == k]
            if c:
                x = min(c, key=lambda x: abs(x[1] - t))
                if abs(x[1] - t) < 240: (dH if k == 'H' else dL).append(x[1] - t)
        if dH or dL: rows.append(dict(name=g['name'], lat=g['lat'], lon=g['lon'], hw=round(st.mean(dH)) if dH else None, lw=round(st.mean(dL)) if dL else None, small=spring(g) < SMALL, spring_m=round(spring(g), 2)))
    H = [abs(r['hw']) for r in rows if r['hw'] is not None]; Lw = [abs(r['lw']) for r in rows if r['lw'] is not None]
    bad = sorted([r for r in rows if not r['small'] and max(abs(r['hw'] or 0), abs(r['lw'] or 0)) > 30], key=lambda r: -max(abs(r['hw'] or 0), abs(r['lw'] or 0)))
    report['areas'][ar] = dict(layer=L['id'], grid_km=f.get('res_km'), gauges=len(rows), hw_typical=round(st.median(H)) if H else None,
                               lw_typical=round(st.median(Lw)) if Lw else None, over30=bad, all=rows)
    pretty = lambda r: r['name'].split('-')[0].replace('_', ' ').replace('tg', '').strip().title()
    for r in rows:
        if r['small']: small.setdefault(pretty(r), r)
    seen = []; worst = []
    for r in bad:
        nm = pretty(r)
        if nm in seen: continue
        seen.append(nm); worst.append(f"{nm} (HW {r['hw']:+d}, LW {r['lw']:+d})" if r['hw'] is not None and r['lw'] is not None else nm)
    lines.append(f"{ar}: {len(rows)} gauges, high water typically {report['areas'][ar]['hw_typical']} min, low water {report['areas'][ar]['lw_typical']} min; "
                 f"{len(bad)} over 30 min" + (': ' + ', '.join(worst[:6]) if worst else ''))
json.dump(report, open(os.path.join(HERE, 'accuracy-latest.json'), 'w'), indent=1)
print(f"Tide times check {report['date']} (app's own method on the {BR} data, against tide gauge predictions; minutes, typical = median):")
print('\n'.join(lines))
if small:
    v = lambda x: f'{x:+d}' if x is not None else 'none'
    print(f'Very small tides (under {SMALL:g} m at springs, so the times mean little; not faults): ' + ', '.join(f"{n} (HW {v(r['hw'])}, LW {v(r['lw'])})" for n, r in sorted(small.items())))
print('Note: gauge predictions are themselves rough (20 to 30 min) in the Solent and on the Dutch coast.')
