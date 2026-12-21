"""Tide constants for the Solent layer fssolc (FORECASTS, 19 Dec 2026; Stuart 17:2x "Both with explained options in settings").
Reads the hourly u, v parts (pack_uv.py) of a ~36-day tide-only run, fits at every ~100 m sea cell
    x(t) = mean + sum_k f_k(t) [a_k cos th_k(t) + b_k sin th_k(t)],  th = astronomical argument + nodal phase (pyTMD, FES convention),
with P1 tied to K1 and K2 to S2 (equilibrium ratios 0.331 and 0.272, same phase lag), and writes the app files:
  fssolc.json   header: constituents [name, speed deg/h], per-day table (from D0, 400 days) of th at 00:00 UTC (deg) and f, parts and grids
  fssolc-100-<part>.bin, fssolc-200-<part>.bin (parts west, central, east)   int16 mm/s; per part: rows like the tide layers; planes in this order:
                mean_u, mean_v, then for each constituent a_u, b_u, a_v, b_v.
App, for cell values c: u(t) = mean_u + sum_k f_k(day) [a_u,k cos(th0_k(day) + speed_k * hours) + b_u,k sin(...)], same for v.
20 Dec 2026 (Stuart chose "Solent HW/LW from our model"): sea level fitted the same way when the parts carry z, written as a
separate layer so the stream files above stay exactly as the test app reads them:
  fssolh.json, fssolh-200.bin   int16 mm about mean sea level, whole box at 200 m; planes mean_z, then per constituent a_z, b_z
App: z(t) = mean_z + sum_k f_k(day) [a_z,k cos(th0_k(day) + speed_k * hours) + b_z,k sin(...)]  (th0, f and speeds as in fssolc.json)
Usage: python3 fitconst.py parts_dir out_dir"""
import sys, os, glob, json, calendar, numpy as np, pyTMD.constituents as C
CFG = json.load(open(os.environ["SOLENT_CFG"])) if os.environ.get("SOLENT_CFG") else {}   # 21 Dec 2026: area config (parts, prefix, name); Solent defaults without it
PD, OD = sys.argv[1], sys.argv[2]; os.makedirs(OD, exist_ok=True)
FIT = ['o1', 'k1', 'n2', 'm2', 's2', 'l2', 'mu2', 'm3', 'mn4', 'm4', 'ms4', 'm6', '2ms6', '2mn6', 'm8']
TIED = {'p1': ('k1', 0.331), 'k2': ('s2', 0.272)}
ALL = FIT + list(TIED)
parts = sorted(glob.glob(os.path.join(PD, '**', 'uv_part*.npz'), recursive=True)); print('parts', parts)
P = [np.load(p) for p in parts]
mask = P[0]['mask'].copy()
for p in P[1:]: mask &= p['mask']
ny, nx = mask.shape; g0 = P[0]
def onmask(p, key):   # values of the common mask from a part with its own mask
    idx = np.flatnonzero(p['mask'].ravel()); pos = np.searchsorted(idx, np.flatnonzero(mask.ravel()))
    return p[key][:, pos]
t = np.concatenate([p['t'] for p in P]); order = np.argsort(t); t = t[order]
_, first = np.unique(t, return_index=True); t = t[first]
print('hours', len(t), 'days %.1f' % ((t[-1] - t[0]) / 86400), 'cells', int(mask.sum()), flush=True)
def design(tt):
    mjd = tt / 86400.0 + 40587.0
    pu, pf, G = C.arguments(mjd, ALL, corrections='FES'); th = np.radians(G) + pu
    cols = [np.ones(len(tt))]
    for n in FIT:
        k = ALL.index(n); c, s = pf[:, k] * np.cos(th[:, k]), pf[:, k] * np.sin(th[:, k])
        for tn, (base, r) in TIED.items():
            if base == n: j = ALL.index(tn); c = c + r * pf[:, j] * np.cos(th[:, j]); s = s + r * pf[:, j] * np.sin(th[:, j])
        cols += [c, s]
    return np.stack(cols, 1)
A = design(t); Ap = np.linalg.pinv(A)
res = {}
HAVE_Z = all('z' in p.files for p in P)
for comp in (('u', 'v', 'z') if HAVE_Z else ('u', 'v')):
    Y = np.concatenate([onmask(p, comp).astype(np.float32) for p in P])[order][first]
    X = (Ap @ Y).astype(np.float32); res[comp] = X
    fit = A @ X; rms = np.sqrt(np.mean((Y - fit) ** 2, 0)); print(comp, 'rms residual mm/s: median %.0f, 95%% %.0f' % (np.median(rms), np.percentile(rms, 95)), flush=True)
    del Y, fit
# planes: mean_u, mean_v, then per constituent (all, tied ones scaled) a_u, b_u, a_v, b_v
def coef(comp, n):
    if n in TIED: b, r = TIED[n]; i = FIT.index(b); return r * res[comp][1 + 2 * i], r * res[comp][2 + 2 * i]
    i = FIT.index(n); return res[comp][1 + 2 * i], res[comp][2 + 2 * i]
planes = [res['u'][0], res['v'][0]]
for n in ALL: au, bu = coef('u', n); av, bv = coef('v', n); planes += [au, bu, av, bv]
Q = np.clip(np.round(np.stack(planes)), -32767, 32767).astype(np.int16)   # [plane, cell] mm/s
lat0, dlat, lon0, dlon = float(g0['lat0']), float(g0['dlat']), float(g0['lon0']), float(g0['dlon'])
cells = np.full((ny, nx), -1, np.int64); cells[mask] = np.arange(mask.sum())
def write(name, sub, la0, dla, lo0, dlo):   # sub: [plane, sy, sx] float, NaN off the sea
    sy, sx = sub.shape[1:]; ok = ~np.isnan(sub[0]); rows = []; vals = []; off = 0
    for y in range(sy):
        xs = np.flatnonzero(ok[y])
        if not len(xs): rows.append(None); continue
        x0, x1 = int(xs[0]), int(xs[-1]); rows.append([x0, x1, off]); vals.append(sub[:, y, x0:x1 + 1]); off += x1 - x0 + 1
    D = np.concatenate(vals, 1); D = np.where(np.isnan(D), -32768, np.clip(np.round(D), -32767, 32767)).astype('<i2')
    D.tofile(os.path.join(OD, name + '.bin'))
    return dict(file=name + '.bin', lat0=la0, dlat=dla, ny=int(sy), lon0=lo0, dlon=dlo, nx=int(sx), rows=rows, plane=int(off),
                bytes=int(D.nbytes), res_m=int(round(dla * 111000 / 100) * 100))
grid = np.full((Q.shape[0], ny, nx), np.nan, np.float32); grid[:, mask] = Q
lon = lon0 + np.arange(nx) * dlon
PARTS = {k: tuple(v) for k, v in CFG['parts'].items()} if 'parts' in CFG else {'west': (-9, -1.45), 'central': (-1.45, -1.15), 'east': (-1.15, 9)}
PFX = CFG.get('prefix', 'fssol'); LNAME = CFG.get('name', 'Solent')   # 21 Dec 2026: other areas   # Poole Bay to Yarmouth; Cowes and Southampton Water; Portsmouth to Selsey
files = {}
for pn, (w, e) in PARTS.items():
    xs = np.flatnonzero((lon >= w) & (lon < e))
    if not len(xs): continue
    files['100-' + pn] = write(PFX + 'c-100-' + pn, grid[:, :, xs[0]:xs[-1] + 1], lat0, dlat, float(lon[xs[0]]), dlon)
def half(sub):   # 200 m: mean of the sea cells in each 2 x 2 block (at least 2 of 4)
    npl, sy, sx = sub.shape; hy, hx = sy // 2, sx // 2; g4 = sub[:, :hy * 2, :hx * 2].reshape(npl, hy, 2, hx, 2); cnt = (~np.isnan(g4[0])).sum((1, 3))
    with np.errstate(invalid='ignore', divide='ignore'): s = np.nansum(g4, (2, 4)) / np.maximum(cnt, 1)
    return np.where(cnt >= 2, s, np.nan)
for pn, (w, e) in PARTS.items():   # each part also at 200 m (the phone file); app layers fssw, fssc, fsse: full = 100 m, lite = 200 m
    xs = np.flatnonzero((lon >= w) & (lon < e))
    if not len(xs): continue
    x0 = xs[0] - (xs[0] % 2); x1 = xs[-1] + 1 + ((xs[-1] + 1 - x0) % 2)
    files['200-' + pn] = write(PFX + 'c-200-' + pn, half(grid[:, :, x0:min(x1, nx)]), lat0 + dlat / 2, dlat * 2, float(lon[x0]) + dlon / 2, dlon * 2)
# per-day table: th at 00:00 UTC (deg, 0..360) and f, for 400 days from D0 (the 1st of the month of the run)
tm = time_first = t[0]; D0 = calendar.timegm(tuple(list(__import__('time').gmtime(t[0])[:2]) + [1, 0, 0, 0]))
days = D0 + 86400.0 * np.arange(400)
pu, pf, G = C.arguments(days / 86400.0 + 40587.0, ALL, corrections='FES'); th0 = (G + np.degrees(pu)) % 360
_, _, G1 = C.arguments(np.array([days[0], days[0] + 3600]) / 86400.0 + 40587.0, ALL, corrections='FES'); speed = (G1[1] - G1[0]) % 360
hdr = dict(id=PFX + 'c', name='FirstShift ' + LNAME + ' tide constants', units='mm/s', scale=0.001,
           note='FirstShift ' + LNAME + ' tide model, tide only; constants fitted to a %.0f-day run; P1 and K2 inferred from K1 and S2' % ((t[-1] - t[0]) / 86400),
           constituents=[[n, float(s)] for n, s in zip(ALL, speed)], planes='mean_u, mean_v, then per constituent a_u, b_u, a_v, b_v',
           d0=int(D0), th0=np.round(th0, 3).tolist(), f=np.round(pf, 4).tolist(), parts=files, run=[float(t[0]), float(t[-1])])
json.dump(hdr, open(os.path.join(OD, PFX + 'c.json'), 'w'))
for k, v in files.items(): print('file', k, v['file'], '%.1f MB' % (v['bytes'] / 1e6), v['ny'], 'x', v['nx'], 'res', v['res_m'])
if HAVE_Z:   # heights layer: mean_z, then a_z, b_z per constituent; 200 m whole box
    zpl = [res['z'][0]]
    for n in ALL: a, b = coef('z', n); zpl += [a, b]
    QZ = np.clip(np.round(np.stack(zpl)), -32767, 32767).astype(np.int16)
    gz = np.full((QZ.shape[0], ny, nx), np.nan, np.float32); gz[:, mask] = QZ
    x1 = nx - (nx % 2)
    fz = write(PFX + 'h-200', half(gz[:, :, :x1]), lat0 + dlat / 2, dlat * 2, lon0 + dlon / 2, dlon * 2)
    json.dump(dict(id=PFX + 'h', name='FirstShift ' + LNAME + ' tide heights', units='mm about mean sea level', scale=0.001,
                   note='FirstShift ' + LNAME + ' tide model, tide only, sea level; same constituents, th0, f and speeds as fssolc.json',
                   constituents=hdr['constituents'], planes='mean_z, then per constituent a_z, b_z', d0=int(D0), th0=hdr['th0'], f=hdr['f'],
                   grid=fz, run=hdr['run']), open(os.path.join(OD, PFX + 'h.json'), 'w'))
    print('file heights', fz['file'], '%.1f MB' % (fz['bytes'] / 1e6), fz['ny'], 'x', fz['nx'])
# self-check: the app formula from the header reproduces the fit at the run's own hours
def app_u(cell_planes, tt):
    out = np.full(len(tt), cell_planes[0], float); d = ((tt - D0) // 86400).astype(int); hrs = (tt - D0 - d * 86400) / 3600.0
    for k, (n, s) in enumerate(hdr['constituents']):
        ang = np.radians(np.array(hdr['th0'])[d, k] + s * hrs); fk = np.array(hdr['f'])[d, k]
        out += fk * (cell_planes[2 + 4 * k] * np.cos(ang) + cell_planes[3 + 4 * k] * np.sin(ang))
    return out
c = int(np.argmax(np.abs(Q[2:4]).sum(0)))   # a strong-stream cell
Yc = np.concatenate([onmask(p, 'u')[:, c] for p in P])[order][first].astype(float)
print('app formula check, strongest cell: rms against the model %.0f mm/s (peak %.0f mm/s)' % (np.sqrt(np.mean((app_u(Q[:, c].astype(float), t) - Yc) ** 2)), np.abs(Yc).max()))
