import sys, json, calendar, time, numpy as np, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
sys.path.insert(0, '/home/claude/solent'); import cmems
hd = json.load(open('run/hdr.json')); ny, nx = hd['ny'], hd['nx']
raw = np.fromfile('run/out.bin', dtype='<i2'); nf = raw.size // (ny * nx * 3); F = raw[:nf * ny * nx * 3].reshape(nf, ny, nx, 3)
t = hd['t0'] + 86400 + np.arange(nf) * 900.0; lat = hd['lat0'] + np.arange(ny) * hd['dlat']; lon = hd['lon0'] + np.arange(nx) * hd['dlon']
# moment of strongest stream off Cowes on 28 Nov
A0 = calendar.timegm((2026, 11, 28, 0, 0, 0)); jj = np.argmin(abs(lat - 50.770)); ii = np.argmin(abs(lon + 1.315))
m = np.where((t >= A0) & (t < A0 + 86400))[0]; sp = np.hypot(F[m, jj, ii, 1], F[m, jj, ii, 2]); k = m[int(np.argmax(sp))]; T = t[k]
U = F[k, :, :, 1].astype(float); V = F[k, :, :, 2].astype(float); bad = U == -32768; U[bad] = np.nan; V[bad] = np.nan; U /= 1000; V /= 1000
c = cmems.Store(cmems.CUR); iy = np.where((c.lat >= 50.55) & (c.lat <= 50.90))[0]; ix = np.where((c.lon >= -1.75) & (c.lon <= -0.95))[0]
cells = [(a, b) for a in iy for b in ix]; tc, uc = c.series('uo', cells, T - 1, T + 1); _, vc = c.series('vo', cells, T - 1, T + 1)
UC = uc[0].reshape(len(iy), len(ix)); VC = vc[0].reshape(len(iy), len(ix))
fig, ax = plt.subplots(2, 1, figsize=(12, 11), dpi=110); kn = 1.94384; vmax = 3.5
h = np.fromfile('run/h.bin', '<f4').reshape(ny, nx); landm = h <= 0
for a_, (title, la_, lo_, uu, vv) in zip(ax, [('Copernicus NW Shelf, 1.5 km (what Race uses now)', c.lat[iy], c.lon[ix], UC, VC), ('FirstShift Solent trial, about 75 x 115 m', lat, lon, U, V)]):
    a_.contourf(lon, lat, np.where(landm, 1, np.nan), levels=[0.5, 1.5], colors=['#d9d2c3'])
    pc = a_.pcolormesh(lo_, la_, np.hypot(uu, vv) * kn, vmin=0, vmax=vmax, cmap='viridis', shading='nearest')
    s = 1 if len(lo_) < 100 else 14
    a_.quiver(lo_[::s], la_[::s], (uu * kn)[::s, ::s], (vv * kn)[::s, ::s], scale=60, width=0.0018, color='white')
    a_.set_title(title, fontsize=12); a_.set_aspect(1 / np.cos(np.radians(50.72))); a_.set_xlim(-1.75, -0.95); a_.set_ylim(50.58, 50.88)
    a_.tick_params(labelsize=8)
fig.colorbar(pc, ax=ax, shrink=0.6, label='Tidal stream, knots')
fig.suptitle('Solent tidal stream, ' + time.strftime('%a %d %b %Y %H:%M UTC', time.gmtime(T)) + ' (strongest moment off Cowes that day)', fontsize=13)
fig.savefig('/home/claude/solent/solent-trial-vs-copernicus-28nov.png', bbox_inches='tight'); print(time.strftime('%d %H:%M', time.gmtime(T)))
