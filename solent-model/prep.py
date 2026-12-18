"""Model inputs for the Solent trial: depths on the EMODnet grid, and Copernicus 15-min sea level and currents in a band along the open edges.
Datum: EMODnet depths are to LAT; mean sea level above LAT (Z0) taken as rising from 1.5 m at 1.75W to 2.9 m at 0.95W
(roughly Christchurch Bay to Selsey; Portsmouth MSL about 2.8 m above chart datum). An approximation for the trial."""
import sys, json, time, calendar, numpy as np, rasterio
sys.path.insert(0, '/home/claude/solent'); import cmems
T0 = calendar.timegm((2026, 11, 26, 12, 0, 0)); T1 = calendar.timegm((2026, 11, 29, 0, 0, 0)); SP = 15   # sponge width, cells
r = rasterio.open('/home/claude/solent/solent_bathy.tif'); z = r.read(1).astype('f8')[::-1]   # rows south to north
ny, nx = z.shape; lat = r.bounds.bottom + (np.arange(ny) + .5) * r.res[1]; lon = r.bounds.left + (np.arange(nx) + .5) * r.res[0]
Z0 = 1.5 + (lon - lon[0]) / (lon[-1] - lon[0]) * 1.4
h = -z + Z0[None, :]                                  # still-water depth below MSL (negative = above MSL)
# open edges: west (i=0), south (j=0), east (i=nx-1); north edge is land. Sponge cells: within SP of an open edge, and wet-ish (h>-5)
J, I = np.mgrid[0:ny, 0:nx]
dist = np.minimum(np.minimum(I, nx - 1 - I), J).astype(float)
band = (dist < SP) & (h > -5)
cells = np.argwhere(band); print('grid', ny, nx, 'sponge cells', len(cells), 'max depth', h.max())
s = cmems.Store(cmems.SSH); c = cmems.Store(cmems.CUR)
# Copernicus cells covering the band (+1 cell margin)
cy = np.unique(np.clip(np.searchsorted(s.lat, lat[np.unique(cells[:, 0])]) + np.array([[-1], [0]]), 0, len(s.lat) - 1))
cx = np.unique(np.clip(np.searchsorted(s.lon, lon[np.unique(cells[:, 1])]) + np.array([[-1], [0]]), 0, len(s.lon) - 1))
need = sorted({(int(a), int(b)) for a in cy for b in cx
               if any((abs(s.lat[a] - lat[jj]) < 0.02) and (abs(s.lon[b] - lon[ii]) < 0.04) for jj, ii in cells[::25])})
print('copernicus cells', len(need), flush=True)
t, E = s.series('zos', need, T0, T1); _, U = c.series('uo', need, T0, T1); _, V = c.series('vo', need, T0, T1)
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
json.dump(hdr, open('/home/claude/solent/run/hdr.json', 'w'))
h.astype('<f4').tofile('/home/claude/solent/run/h.bin'); cells.astype('<i4').tofile('/home/claude/solent/run/bcells.bin'); wt.astype('<f4').tofile('/home/claude/solent/run/bw.bin')
np.stack([Eb, Ub, Vb], 1).astype('<f4').tofile('/home/claude/solent/run/bdata.bin')   # [nt][3][nb]
print(hdr)
