"""Tide constituents for the model's open edges, from Copernicus's own record (FORECASTS, 18 Dec 2026).
Stuart 18 Dec 15:17: a model for the whole year. The 15-min Copernicus record (about Aug 2024 to the latest forecast, 2.4 years)
is analysed with UTide at every Copernicus cell the edge band uses: sea level, and currents as one 2D fit. The constituents then
give the edge tide for any date (prep.py mode 'harm'), with no download per run and no AVISO login.
Output: data/harm.npz (cells, lat, lon, and per cell the UTide coefficient sets). Not committed (Copernicus-derived, rebuilt by the job).
Usage: python3 harm.py [out]"""
import sys, os, json, time, pickle, numpy as np, rasterio, utide
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import cmems
CFG = json.load(open(os.environ.get('SOLENT_CFG', os.path.join(HERE, 'config.json'))))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, 'data', 'harm.pkl')
SP = 15
r = rasterio.open(os.path.join(HERE, CFG['bathy'])); z = r.read(1).astype('f8')[::-1]
ny, nx = z.shape; lat = r.bounds.bottom + (np.arange(ny) + .5) * r.res[1]; lon = r.bounds.left + (np.arange(nx) + .5) * r.res[0]
J, I = np.mgrid[0:ny, 0:nx]; OPEN = CFG.get('open', 'wse'); dist = np.full((ny, nx), 10**9)
for k, a in (('w', I), ('e', nx - 1 - I), ('s', J), ('n', ny - 1 - J)):
    if k in OPEN: dist = np.minimum(dist, a)
band = (dist < SP) & (z < 5); cells = np.argwhere(band)          # same band as prep.py (generous: z<5 m above LAT)
s = cmems.Store(cmems.SSH); c = cmems.Store(cmems.CUR)
cy = np.unique(np.clip(np.searchsorted(s.lat, lat[np.unique(cells[:, 0])]) + np.array([[-1], [0]]), 0, len(s.lat) - 1))
cx = np.unique(np.clip(np.searchsorted(s.lon, lon[np.unique(cells[:, 1])]) + np.array([[-1], [0]]), 0, len(s.lon) - 1))
need = sorted({(int(a), int(b)) for a in cy for b in cx
               if any((abs(s.lat[a] - lat[jj]) < 0.02) and (abs(s.lon[b] - lon[ii]) < 0.04) for jj, ii in cells[::25])})
print('copernicus cells', len(need), flush=True)
T0, T1 = s.t[0], s.t[-1]
RAW = os.path.join(HERE, CFG.get('data', 'data'), 'harm_raw.npz')   # the downloaded record, kept so a refit does not download again
if os.path.exists(RAW) and list(map(tuple, np.load(RAW)['need'])) == need:
    R = np.load(RAW); t, E, U, V = R['t'], R['E'], R['U'], R['V']
else:
    t, E = s.series('zos', need, T0, T1); s.cache.clear()
    _, U = c.series('uo', need, T0, T1); _, V = c.series('vo', need, T0, T1); c.cache.clear()
    np.savez(RAW, need=np.array(need), t=t, E=E.astype('f4'), U=U.astype('f4'), V=V.astype('f4'))
E, U, V = (np.asarray(a, 'f8') for a in (E, U, V))
ok = (~np.isnan(E)).sum(0) > 50000
print('sea cells with a long record', ok.sum(), 'of', len(need), flush=True)
tm = t / 86400.0                                     # days since 1970 (UTide epoch '1970-01-01')
res = []
t_start = time.time()
for k, cell in enumerate(need):
    if not ok[k]: res.append(None); continue
    g = ~np.isnan(E[:, k]) & ~np.isnan(U[:, k]) & ~np.isnan(V[:, k])
    kw = dict(lat=float(s.lat[cell[0]]), epoch='1970-01-01', method='ols', conf_int='none', trend=False, verbose=False, constit='auto')
    ce = utide.solve(tm[g], E[g, k], **kw)
    cu = utide.solve(tm[g], U[g, k], V[g, k], **kw)
    res.append((ce, cu))
    if k % 20 == 0: print(k, len(need), '%.0f s' % (time.time() - t_start), 'n constituents', len(ce['name']), 'record days %.0f' % (g.sum() / 96), flush=True)
pickle.dump(dict(need=need, lat=[float(s.lat[a]) for a, b in need], lon=[float(s.lon[b]) for a, b in need], fits=res,
                 record=[float(T0), float(T1)]), open(OUT, 'wb'))
print('saved', OUT, 'cells fitted', sum(x is not None for x in res))
