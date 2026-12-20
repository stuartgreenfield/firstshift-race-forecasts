"""Prove a pack before it is published (FORECASTS, 20 Dec 2026; research option 8, Stuart 20:56 "Ok agree get this done").
Checks every layer of a pack.json against the contract the app reads (Records/RESEARCH-FORECASTS-FAST-ACCURATE-EFFICIENT-2026-12-20.md):
fields present, byte counts, rows against plane, channel offsets, hours, scale, and a decoded value in range at a sea cell.
Usage: python3 tools/check_pack.py <pack folder> [<pack folder> ...]   (exit 1 if any pack fails)"""
import json, os, sys, time, numpy as np
LAYER = ('kind', 'id', 'name', 'full')
FORM = ('file', 'bytes', 'gz', 'lat0', 'dlat', 'ny', 'lon0', 'dlon', 'nx')
GRID = ('rows', 'plane', 'hours')   # every kind except the depth grid
RANGE = {'wind': 70.0, 'ens': 70.0, 'tide': 8.0, 'level': 15.0}
def check(folder):
    errs, warn = [], []
    P = json.load(open(os.path.join(folder, 'pack.json')))
    if 't0' not in P or not P.get('layers'): return [f'{folder}: no t0 or no layers'], warn
    now_h = (time.time() - P['t0']) / 3600
    for L in P['layers']:
        tag = f"{os.path.basename(folder.rstrip('/'))}/{L.get('id')}"
        miss = [k for k in LAYER if k not in L]
        if miss: errs.append(f'{tag}: missing {miss}'); continue
        for form in ('full', 'lite'):
            f = L.get(form)
            if f is None: continue
            t = f'{tag} {form}'
            miss = [k for k in FORM + (GRID if L['kind'] != 'depth' else ()) if k not in f]
            if miss: errs.append(f'{t}: missing {miss}'); continue
            path = os.path.join(folder, f['file'])
            if os.path.exists(path) and os.path.getsize(path) != f['bytes']: errs.append(f'{t}: file is {os.path.getsize(path)} bytes, pack says {f["bytes"]}')
            if not (0 < f['gz'] <= f['bytes'] * 1.01): errs.append(f'{t}: gz {f["gz"]} against bytes {f["bytes"]}')
            if L['kind'] == 'depth': continue
            rows_cells = sum(r[1] - r[0] + 1 for r in f['rows'] if r)
            if len(f['rows']) != f['ny']: errs.append(f'{t}: {len(f["rows"])} rows for ny {f["ny"]}')
            if rows_cells != f['plane']: errs.append(f'{t}: rows give {rows_cells} cells, plane says {f["plane"]}')
            if f['hours'] != sorted(f['hours']): errs.append(f'{t}: hours not in order')
            if L.get('consts'):
                if f.get('nplanes', 0) * f['plane'] * 2 != f['bytes']: errs.append(f'{t}: constants planes x plane x 2 != bytes')
                continue
            chans = [k for k in ('u', 'v', 'h', 'hs', 'dir', 'tp', 'z', 'gust', 'msl', 'temp', 'sst') if isinstance(f.get(k), dict)]
            if not chans and L['kind'] not in ('depth', 'met'): errs.append(f'{t}: no data channels'); continue
            for k in chans:
                c = f[k]
                if not c.get('scale'): errs.append(f'{t}: channel {k} has no scale')
                if c['off'] + 2 * c['n'] > f['bytes']: errs.append(f'{t}: channel {k} runs past the end of the file')
                if L['kind'] in ('wind', 'tide', 'level', 'wave', 'ens') and c['n'] != f['plane'] * len(f['hours']): errs.append(f'{t}: channel {k} n {c["n"]} != plane x hours')
            if L['kind'] in ('wind', 'tide') and form == 'full' and L.get('latest', True) is not False:
                if not (f['hours'][0] <= now_h + 0.01 and f['hours'][-1] >= now_h + 24): warn.append(f'{t}: hours {f["hours"][0]} to {f["hours"][-1]} do not cover now ({now_h:.1f}) plus 24 h')
            if os.path.exists(path) and L['kind'] in RANGE and 'u' in chans or (os.path.exists(path) and L['kind'] == 'level'):
                a = np.fromfile(path, '<i2'); k0 = 'h' if L['kind'] == 'level' else 'u'; c = f[k0]
                v = a[c['off'] // 2: c['off'] // 2 + f['plane']].astype(float); v = v[v != -32768] * c['scale']
                if not v.size: errs.append(f'{t}: first hour has no sea values')
                elif np.abs(v).max() > RANGE[L['kind']]: errs.append(f'{t}: first-hour {k0} up to {np.abs(v).max():.1f}, out of range')
    return errs, warn
if __name__ == '__main__':
    bad = 0
    for d in sys.argv[1:]:
        e, w = check(d)
        for x in w: print('warning', x)
        for x in e: print('FAIL', x)
        print(d, 'ok' if not e else f'{len(e)} faults'); bad += bool(e)
    sys.exit(1 if bad else 0)
