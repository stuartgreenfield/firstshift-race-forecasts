"""Read-only probe (FORECASTS). 11 Dec 2026: grids of Ifremer's MARS2D models. 15 Dec 2026 (Stuart 11:12 "look into the server"):
newest time in each model, its global dates, and what Ifremer's THREDDS catalogue lists for MARS (to see whether runs have stopped
everywhere or moved to another dataset name)."""
import time, re, subprocess, numpy as np, netCDF4
NAMES = ['MARC-MANW250-L1_MARS2D-FOR_FULL_TIME_SERIE', 'MARC-MANE250-L1_MARS2D-FOR_FULL_TIME_SERIE', 'MARC-FINIS250-L1_MARS2D-FOR_FULL_TIME_SERIE',
         'MARC-SUDBZH250-L1_MARS2D-FOR_FULL_TIME_SERIE', 'MARC-AQUI250-L1_MARS2D-FOR_FULL_TIME_SERIE', 'MARC-MANGA700-L1_MARS2D-FOR_FULL_TIME_SERIE',
         'MARC-ATLNE2000-L1_MARS2D-FOR_FULL_TIME_SERIE']
for p in NAMES:
    for attempt in range(4):
        try:
            ds = netCDF4.Dataset('https://tds1.ifremer.fr/thredds/dodsC/' + p)
            tv = ds.variables['time']; n = tv.shape[0]
            t = netCDF4.num2date(tv[[n - 1]], tv.units, only_use_cftime_datetimes=False)
            att = {k: str(getattr(ds, k))[:120] for k in ds.ncattrs() if re.search('date|history|time_coverage|update|run', k, re.I)}
            print(f'{p}: last time {t[-1]}  {att}', flush=True); ds.close(); break
        except Exception as e:
            if attempt == 3: print(p, 'NOT READ after 4 tries:', str(e)[:100], flush=True)
            else: time.sleep(20)
def get(u):
    return subprocess.run(['curl', '-s', '-m', '60', u], capture_output=True, text=True).stdout
top = get('https://tds1.ifremer.fr/thredds/catalog.xml')
print('\nTOP CATALOGUE: entries mentioning MARC / MARS / PREVIMER:')
for m in sorted(set(re.findall(r'(?:xlink:href|urlPath|name)="([^"]*(?:MARC|MARS|marc|mars|PREVIMER|previmer)[^"]*)"', top))): print('  ', m)
for u in set(re.findall(r'xlink:href="([^"]*(?:MARC|marc|MARS|mars)[^"]*)"', top))[:6]:
    full = u if u.startswith('http') else 'https://tds1.ifremer.fr/thredds/' + u.lstrip('/')
    sub = get(full); print('\nSUB', full)
    for m in sorted(set(re.findall(r'(?:urlPath|name|xlink:href)="([^"]*(?:MANW|MANGA|manw|manga)[^"]*)"', sub)))[:40]: print('  ', m)
    for m in re.findall(r'<date type="modified">([^<]+)</date>', sub)[:5]: print('   modified', m)
