"""Read-only probe (FORECASTS, 11 Dec 2026, Stuart 09:59): list Ifremer's MARS2D forecast models on tds1.ifremer.fr with their area, grid,
time step and forecast length, to see what else could add fine tidal streams for RORC courses and the Solent."""
import re, urllib.request, sys
import numpy as np, netCDF4
UA = {'User-Agent': 'FirstShift-Race-forecasts'}
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60) as r: return r.read().decode('utf-8', 'replace')
seen, paths, todo = set(), set(), ['https://tds1.ifremer.fr/thredds/catalog.xml']
while todo and len(seen) < 80:
    u = todo.pop(0)
    if u in seen: continue
    seen.add(u)
    try: x = get(u)
    except Exception as e: print('catalog not read', u, str(e)[:80]); continue
    for p in re.findall(r'urlPath="([^"]+)"', x):
        if re.search(r'MARS|MARC', p, re.I): paths.add(p)
    base = u.rsplit('/', 1)[0]
    for h in re.findall(r'xlink:href="([^"]+\.xml)"', x):
        if re.search(r'MARS|MARC|PREVIMER|catalog', h, re.I):
            todo.append(h if h.startswith('http') else (base + '/' + h if not h.startswith('/') else 'https://tds1.ifremer.fr' + h))
print('datasets found:', len(paths))
for p in sorted(paths): print(' ', p)
print()
for p in sorted(paths):
    if 'MARS2D' not in p and 'MARS3D' not in p: continue
    try:
        ds = netCDF4.Dataset('https://tds1.ifremer.fr/thredds/dodsC/' + p)
        la = ds.variables['latitude'][:]; lo = ds.variables['longitude'][:]
        tv = ds.variables['time']; n = tv.shape[0]
        t = netCDF4.num2date(tv[[0, n - 2, n - 1]], tv.units, only_use_cftime_datetimes=False)
        dlat = float(np.nanmedian(np.diff(np.asarray(la[:, 0] if la.ndim == 2 else la)))) if la.size > 1 else None
        dlon = float(np.nanmedian(np.diff(np.asarray(lo[0, :] if lo.ndim == 2 else lo)))) if lo.size > 1 else None
        vs = [v for v in ds.variables if v.upper() in ('U', 'V', 'XE', 'UZ', 'VZ', 'U3D', 'V3D')]
        print(f'{p}\n   lat {float(np.nanmin(la)):.3f} to {float(np.nanmax(la)):.3f}  lon {float(np.nanmin(lo)):.3f} to {float(np.nanmax(lo)):.3f}'
              f'  grid {la.shape}  step lat {dlat:.5f} deg ({dlat*111.2 if dlat else 0:.0f} m)  lon {dlon:.5f} deg'
              f'\n   time {t[0]} .. {t[-1]}  step {(t[-1]-t[-2]).total_seconds()/60:.0f} min  steps {n}  current vars {vs}')
        ds.close()
    except Exception as e: print(p, 'not read:', str(e)[:120])
