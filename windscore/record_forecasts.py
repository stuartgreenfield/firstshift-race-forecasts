#!/usr/bin/env python3
"""Wind score, part 1: save what each wind model said at the buoys, as issued.
FirstShift Race's forecast files are overwritten with each run and keep no history, so this keeps the values
at the buoys only. Reads the public Race site. Changes nothing there.
Use: python3 -I record_forecasts.py <folder> [site]     (standard library only; needs curl)
Writes <folder>/forecasts/<UTC time>.json.gz: for each model and buoy, wind speed (m/s) and direction (true, from) by valid time."""
import array, gzip, json, math, os, random, subprocess, sys, tempfile, time
OUT = sys.argv[1]; SITE = (sys.argv[2] if len(sys.argv) > 2 else 'https://firstshift-race.pages.dev').rstrip('/')
AREAS = ['channel-area', 'northsea-area', 'celtic-area', 'fastnet', 'irishsea-area', 'biscay-area']
ST = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stations.json')))

def get(path, binary=False):
    f = tempfile.mktemp()
    try:
        r = subprocess.run(['curl', '-sf', '--compressed', '--retry', '3', '-m', '180', '-o', f, '-w', '%{content_type}', '%s/%s?x=%d' % (SITE, path, random.randrange(10**9))], capture_output=True, text=True)
        if r.returncode or 'text/html' in r.stdout: raise IOError('%s: curl %d %s' % (path, r.returncode, r.stdout))   # a missing file answers with the site's HTML page
        return open(f, 'rb').read()
    finally:
        if os.path.exists(f): os.remove(f)

def ints(b, off, n):
    a = array.array('h'); a.frombytes(b[off:off + 2 * n])
    if sys.byteorder == 'big': a.byteswap()
    return a

def sample(F, b, la, lo):
    """bilinear in u and v, as Race does; None outside the grid or where a corner is not stored"""
    y = (la - F['lat0']) / F['dlat']; x = (lo - F['lon0']) / F['dlon']; j, i = math.floor(y), math.floor(x)
    if j < 0 or i < 0 or j + 1 >= F['ny'] or i + 1 >= F['nx']: return None
    fy, fx = y - j, x - i; c = []
    for jj, wy in ((j, 1 - fy), (j + 1, fy)):
        r = F['rows'][jj]
        if not r or i < r[0] or i + 1 > r[1]: return None
        c += [(r[2] + i - r[0], wy * (1 - fx)), (r[2] + i + 1 - r[0], wy * fx)]
    U, V, pl, out = F['u'], F['v'], F['plane'], []
    lo_, hi_ = min(k for k, _ in c), max(k for k, _ in c)
    for h in range(len(F['hours'])):
        def f(K):
            a = ints(b, K['off'] + 2 * (h * pl + lo_), hi_ - lo_ + 1)
            v = [a[k - lo_] for k, _ in c]
            return None if min(v) <= -32767 else sum(q * w for q, (_, w) in zip(v, c)) * K['scale']
        u, v = f(U), f(V)
        out.append(None if u is None or v is None else [round(math.hypot(u, v), 2), round(math.degrees(math.atan2(-u, -v)) % 360)])
    return out

def main():
    rec = {'saved': int(time.time()), 'site': SITE, 'units': 'm/s, degrees true from', 'models': {}, 'errors': []}
    left = {}
    for a in AREAS:
        try: p = json.loads(get(a + '/pack/pack.json'))
        except Exception as e: rec['errors'].append(str(e)); continue
        for L in p['layers']:
            if L['kind'] not in ('wind', 'ens'): continue   # ens: the ensemble's members, e01 to e10
            F = L['full']; need = [s for s in ST if (L['id'], s['id']) not in left
                and F['lat0'] <= s['lat'] <= F['lat0'] + F['dlat'] * (F['ny'] - 1) and F['lon0'] <= s['lon'] <= F['lon0'] + F['dlon'] * (F['nx'] - 1)]
            if not need: continue
            try: b = get('%s/pack/%s' % (a, F['file']))
            except Exception as e: rec['errors'].append(str(e)); continue
            if len(b) != F['bytes']: rec['errors'].append('%s %s: %d bytes, %d expected' % (a, L['id'], len(b), F['bytes'])); continue
            for s in need:
                v = sample(F, b, s['lat'], s['lon'])
                if not v or not any(v): continue
                left[(L['id'], s['id'])] = 1
                M = rec['models'].setdefault(L['id'], {'name': L['name'], 'at': {}})
                M['at'][s['id']] = {'area': a, 'run': int(L['run_t0']), 't': [int(p['t0'] + h * 3600) for h in F['hours']], 'w': v}
    if not rec['models']: print('NOTHING SAVED', rec['errors']); return 1
    d = os.path.join(OUT, 'forecasts'); os.makedirs(d, exist_ok=True)
    f = os.path.join(d, time.strftime('%Y-%m-%dT%H%MZ', time.gmtime(rec['saved'])) + '.json.gz')
    with gzip.open(f, 'wt') as o: json.dump(rec, o, separators=(',', ':'))
    print('saved', f, os.path.getsize(f), 'bytes')
    print('  ensemble members:', sum(k[0] == 'e' and k[1:].isdigit() for k in rec['models']))
    for k, M in sorted(rec['models'].items()):
        if k[0] == 'e' and k[1:].isdigit(): continue
        r = max(x['run'] for x in M['at'].values()); print(' ', k, 'run', time.strftime('%d %b %HZ', time.gmtime(r)), 'at', len(M['at']), 'buoys')
    if rec['errors']: print('ERRORS', rec['errors'])
    return 0
if __name__ == '__main__': sys.exit(main())
