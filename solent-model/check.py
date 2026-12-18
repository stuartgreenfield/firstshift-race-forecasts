"""Compare the Solent trial with Copernicus 15-min surface currents at nine places, 28 Nov 2026 00-24 UTC.
Peaks in knots; turns = sign changes of the flow along each place's main axis; offsets ours minus Copernicus, minutes."""
import sys, json, calendar, numpy as np
sys.path.insert(0, '/home/claude/solent'); import cmems
hd = json.load(open('/home/claude/solent/run/hdr.json')); ny, nx = hd['ny'], hd['nx']
raw = np.fromfile('/home/claude/solent/run/out.bin', dtype='<i2'); nf = raw.size // (ny * nx * 3); F = raw[:nf * ny * nx * 3].reshape(nf, ny, nx, 3)
t = hd['t0'] + 86400 + np.arange(nf) * 900.0
lat = hd['lat0'] + np.arange(ny) * hd['dlat']; lon = hd['lon0'] + np.arange(nx) * hd['dlon']
P = {'Hurst Narrows': (50.703, -1.545), 'Needles Channel': (50.660, -1.590), 'West Solent off Yarmouth': (50.715, -1.495),
     'Cowes Roads, off Egypt Point': (50.770, -1.315), 'Bramble Bank': (50.788, -1.290), 'Calshot Spit': (50.808, -1.300),
     'Ryde Middle': (50.770, -1.170), "No Man's Land": (50.740, -1.095), 'Bembridge Ledge': (50.690, -1.050)}
A0, A1 = calendar.timegm((2026, 11, 28, 0, 0, 0)), calendar.timegm((2026, 11, 29, 0, 0, 0))
c = cmems.Store(cmems.CUR)
def ours(la, lo):
    jj = np.where(abs(lat - la) < 0.0014)[0]; ii = np.where(abs(lon - lo) < 0.0021)[0]
    U = F[:, jj[0]:jj[-1] + 1, ii[0]:ii[-1] + 1, 1].astype(float); V = F[:, jj[0]:jj[-1] + 1, ii[0]:ii[-1] + 1, 2].astype(float)
    U[U == -32768] = np.nan; V[V == -32768] = np.nan
    return np.nanmean(U, (1, 2)) / 1000, np.nanmean(V, (1, 2)) / 1000
def turns(tt, u, v):
    X = np.c_[u, v]; X = X[~np.isnan(X).any(1)]; w, e = np.linalg.eigh(np.cov(X.T)); ax = e[:, -1]
    a = u * ax[0] + v * ax[1]; out = []
    for k in range(len(a) - 1):
        if np.sign(a[k]) != np.sign(a[k + 1]) and np.isfinite(a[k] + a[k + 1]): out.append(tt[k] + (tt[k + 1] - tt[k]) * a[k] / (a[k] - a[k + 1]))
    return np.array(out), ax
res = []
for n, (la, lo) in P.items():
    uo, vo = ours(la, lo); m = (t >= A0) & (t <= A1)
    iy = int(np.abs(c.lat - la).argmin()); ix = int(np.abs(c.lon - lo).argmin())
    cands = sorted(((abs(dy) + abs(dx)), iy + dy, ix + dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1))
    tc = None
    for _, a_, b_ in cands:
        tc, uc = c.series('uo', [(a_, b_)], A0 - 3600, A1 + 3600); _, vc = c.series('vo', [(a_, b_)], A0 - 3600, A1 + 3600)
        if np.isfinite(uc).mean() > .9: break
    uc, vc = uc[:, 0], vc[:, 0]; mc = (tc >= A0) & (tc <= A1)
    po = np.nanmax(np.hypot(uo, vo)[m]) * 1.94384; pc = np.nanmax(np.hypot(uc, vc)[mc]) * 1.94384
    to, ax = turns(t[m], uo[m], vo[m]); tcn, _ = turns(tc[mc], uc[mc], vc[mc])
    off = [round(float((x - tcn[np.argmin(abs(tcn - x))]) / 60)) for x in to if len(tcn) and np.min(abs(tcn - x)) < 3 * 3600]
    res.append((n, round(po, 2), round(pc, 2), off)); print(f'{n:30s} ours {po:4.2f} kn  Copernicus {pc:4.2f} kn  turns ours-Cop (min) {off}', flush=True)
json.dump(res, open('/home/claude/solent/run/check.json', 'w'))
