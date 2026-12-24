"""Model inputs for the Solent trial: depths on the EMODnet grid, and Copernicus 15-min sea level and currents in a band along the open edges.
Datum: EMODnet depths are to LAT; mean sea level above LAT (Z0) taken as rising from 1.5 m at 1.75W to 2.9 m at 0.95W
(roughly Christchurch Bay to Selsey; Portsmouth MSL about 2.8 m above chart datum). An approximation for the trial."""
import sys, os, json, time, calendar, numpy as np, rasterio
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import cmems
CFG = json.load(open(os.environ.get('SOLENT_CFG', os.path.join(HERE, 'config.json'))))
T0 = calendar.timegm(tuple(int(x) for x in sys.argv[1].split(',')) + (0, 0)); T1 = calendar.timegm(tuple(int(x) for x in sys.argv[2].split(',')) + (0, 0)); SP = 15   # sponge width, cells; argv: y,m,d,h start and end (UTC)
r = rasterio.open(CFG['bathy']); z = r.read(1).astype('f8')[::-1]   # rows south to north
ny, nx = z.shape; lat = r.bounds.bottom + (np.arange(ny) + .5) * r.res[1]; lon = r.bounds.left + (np.arange(nx) + .5) * r.res[0]
# Z0 (mean sea level above LAT) from Copernicus's own 2.4-year sea level (z0.py), inverse-distance to every model cell
zp = np.load(CFG['z0']); Z0 = np.empty((ny, nx))
for j0 in range(0, ny, 32):   # in bands of rows, so memory stays small however many Z0 points there are
    LA, LO = np.meshgrid(lat[j0:j0 + 32], lon, indexing='ij')
    d2 = (LA[..., None] - zp[:, 0]) ** 2 + ((LO[..., None] - zp[:, 1]) * 0.633) ** 2; nn = np.argpartition(d2, 4, -1)[..., :4]
    w = 1 / np.maximum(np.take_along_axis(d2, nn, -1), 1e-8); Z0[j0:j0 + 32] = (zp[:, 2][nn] * w).sum(-1) / w.sum(-1)
h = -z + Z0                                  # still-water depth below MSL (negative = above MSL)
# open edges: west (i=0), south (j=0), east (i=nx-1); north edge is land. Sponge cells: within SP of an open edge, and wet-ish (h>-5)
J, I = np.mgrid[0:ny, 0:nx]
OPEN = CFG.get('open', 'wse')   # 21 Dec 2026: open edges per area (w, s, e, n); the Solent's north edge is land
dist = np.full((ny, nx), 1e9)
for k, a in (('w', I), ('e', nx - 1 - I), ('s', J), ('n', ny - 1 - J)):
    if k in OPEN: dist = np.minimum(dist, a)
dist = dist.astype(float)
band = (dist < SP) & (h > -5)
if CFG.get('edge_smooth', 0):   # 22 Dec 2026: smooth the depths inside the sponge band (a sharp step at an open edge made spurious edge speeds)
    from scipy.ndimage import uniform_filter
    k = int(CFG['edge_smooth']); wet = h > 0.5; hs = uniform_filter(np.where(wet, h, 0.0), k) / np.maximum(uniform_filter(wet.astype(float), k), 1e-6)
    m = (dist < SP) & wet & (hs > 0.5); h = np.where(m, hs, h); print('edge_smooth', k, 'cells', int(m.sum()))
cells = np.argwhere(band); print('grid', ny, nx, 'sponge cells', len(cells), 'max depth', h.max())
s = cmems.Store(cmems.SSH); c = cmems.Store(cmems.CUR)
# Copernicus cells covering the band (+1 cell margin)
cy = np.unique(np.clip(np.searchsorted(s.lat, lat[np.unique(cells[:, 0])]) + np.array([[-1], [0]]), 0, len(s.lat) - 1))
cx = np.unique(np.clip(np.searchsorted(s.lon, lon[np.unique(cells[:, 1])]) + np.array([[-1], [0]]), 0, len(s.lon) - 1))
need = sorted({(int(a), int(b)) for a in cy for b in cx
               if any((abs(s.lat[a] - lat[jj]) < 0.02) and (abs(s.lon[b] - lon[ii]) < 0.04) for jj, ii in cells[::25])})
print('copernicus cells', len(need), flush=True)
MODE = sys.argv[3] if len(sys.argv) > 3 else 'full'
OUT = sys.argv[4] if len(sys.argv) > 4 else CFG.get('run', 'run')
if MODE in ('harm', 'fes'):   # tide only, any date: edges from constituents (harm.py: Copernicus record; fes.py: FES2022 heights)
    import pickle, utide
    H = pickle.load(open(os.path.join(HERE, CFG.get('harm', 'data/harm.pkl')), 'rb')); ix = {tuple(k): n for n, k in enumerate(H['need'])}
    t = np.arange(T0, T1 + 1, 900.0); tm = t / 86400.0   # UTide epoch 1970 (harm.py)
    E = np.full((len(t), len(need)), np.nan); U = E.copy(); V = E.copy()
    for k, cell in enumerate(need):
        f = H['fits'][ix[cell]] if cell in ix else None
        if f is None: continue
        E[:, k] = utide.reconstruct(tm, f[0], epoch='1970-01-01', verbose=False).h
        r2 = utide.reconstruct(tm, f[1], epoch='1970-01-01', verbose=False); U[:, k], V[:, k] = r2.u, r2.v
    if MODE == 'fes':   # heights from FES2022 about Copernicus's own mean level; currents stay from the Copernicus constituents
        import fes
        okc = ~np.isnan(E[0]); mean = np.array([H['fits'][ix[c]][0]['mean'] if c in ix and H['fits'][ix[c]] is not None else np.nan for c in need])
        F = fes.tide(np.array([s.lat[a] for a, b in need]), np.array([s.lon[b] for a, b in need]), t)
        E = np.where(okc[None] & ~np.isnan(F), F + mean[None], E)
        print('edge heights from FES2022 at', int((okc & ~np.isnan(F[0])).sum()), 'cells', flush=True)
    k_ = float(CFG.get('edge_scale', 1.0))
    if k_ != 1.0:   # 24 Dec 2026 (Stuart 09:37 "Yes tune", Lizard): the tide fed in at the edges scaled about its own mean, heights and currents
        # alike, so the stream inside grows in step. Tuned to BODC measured currents (OGL), never to chart data. Heights of this run are scaled too.
        mE = np.nanmean(E, 0, keepdims=True); E = mE + (E - mE) * k_; U = U * k_; V = V * k_
        print('edge tide scaled by', k_, flush=True)
    print('edges from constituents (%s), %d steps' % (MODE, len(t)), flush=True)
else:
    t, E = s.series('zos', need, T0, T1); _, U = c.series('uo', need, T0, T1); _, V = c.series('vo', need, T0, T1)
if MODE == 'tide':   # tide only: subtract Copernicus's detided (weather) sea level, hourly, from the 15-min total
    dsd = cmems.Store(cmems.BASE.replace('geo-041', 'geo-041') + 'cmems_mod_nws_phy-ssh_anfc_1.5km-2D-detided_PT1H-i_202611/geoChunked.zarr')
    var = [k.split('/')[0] for k in dsd.md if k.endswith('/.zarray') and k.split('/')[0] not in ('latitude', 'longitude', 'time')][0]
    td, ED = dsd.series(var, need, T0 - 3600, T1 + 3600)
    for k in range(E.shape[1]): E[:, k] -= np.interp(t, td, ED[:, k])
    print('tide only: removed', var, 'mean |weather part| %.3f m' % np.nanmean(np.abs(ED)), flush=True)
print('times', len(t), time.strftime('%d %H:%M', time.gmtime(t[0])), time.strftime('%d %H:%M', time.gmtime(t[-1])), 'nan cells', np.isnan(E[0]).sum())
P = np.array([[s.lat[a], s.lon[b]] for a, b in need]); ok = ~np.isnan(E[0])
# inverse-distance from the 4 nearest valid Copernicus cells to each sponge cell
from numpy.linalg import norm
cl = np.c_[lat[cells[:, 0]], lon[cells[:, 1]]]; Pv = P[ok]; Ev, Uv, Vv = E[:, ok], U[:, ok], V[:, ok]
sc = np.array([1.0, np.cos(np.radians(50.7))])
d = np.sqrt((((cl[:, None, :] - Pv[None, :, :]) * sc) ** 2).sum(-1)); nn = np.argsort(d, 1)[:, :4]
w = 1 / np.maximum(np.take_along_axis(d, nn, 1), 1e-4) ** 2; w /= w.sum(1, keepdims=True)
f = lambda A: np.nan_to_num((A[:, nn] * w[None]).sum(-1))
Eb, Ub, Vb = f(Ev), f(Uv), f(Vv)
wt = (1 - dist[cells[:, 0], cells[:, 1]] / SP) ** 2     # nudging strength: 1 at the edge, 0 at the inner side
hdr = dict(ny=int(ny), nx=int(nx), lat0=float(lat[0]), lon0=float(lon[0]), dlat=float(r.res[1]), dlon=float(r.res[0]), nb=int(len(cells)), nt=int(len(t)), t0=float(t[0]), dt=float(t[1] - t[0]))
json.dump(hdr, open(OUT + '/hdr.json', 'w'))
# per edge-cell time offset (s): Copernicus's tide found late on some edges (Records, 18 Dec); config gives west / south / east offsets
ow, os_, oe = CFG.get('edge_offset_s_fes', [0, 0, 0]) if MODE == 'fes' else CFG.get('edge_offset_s', [0, 1500, 1500]); off = np.where(cells[:, 1] < SP, ow, np.where(cells[:, 1] >= nx - SP, oe, os_)).astype('<f4')
ramp = np.clip((lon[cells[:, 1]] - lon[0]) / CFG.get('edge_ramp_deg', 0.30), 0, 1); off = np.where(cells[:, 1] < SP, ow, ow + (off - ow) * ramp).astype('<f4')
if MODE == 'fes' and CFG.get('fes_shift_currents', True):
    # 20 Dec 2026: FES gives heights only; the edge currents still come from the Copernicus constituents, whose tide is late on the south and
    # east edges. Shift those currents by the same correction used for Copernicus (edge_offset_s, ramped), so heights and currents agree in time.
    cw, cs, ce = CFG.get('edge_offset_s', [0, 1500, 1500]); oc = np.where(cells[:, 1] < SP, cw, np.where(cells[:, 1] >= nx - SP, ce, cs)).astype('f8')
    oc = np.where(cells[:, 1] < SP, cw, cw + (oc - cw) * ramp)
    for b in range(len(cells)):
        if oc[b]: Ub[:, b] = np.interp(t + oc[b], t, Ub[:, b]); Vb[:, b] = np.interp(t + oc[b], t, Vb[:, b])
    print('FES mode: edge currents shifted by up to %.0f s to match the FES heights' % oc.max(), flush=True)
off.tofile(OUT + '/boff.bin')
h.astype('<f4').tofile(OUT + '/h.bin'); cells.astype('<i4').tofile(OUT + '/bcells.bin'); wt.astype('<f4').tofile(OUT + '/bw.bin')
np.stack([Eb, Ub, Vb], 1).astype('<f4').tofile(OUT + '/bdata.bin')   # [nt][3][nb]
print(hdr)
