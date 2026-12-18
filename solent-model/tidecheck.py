"""Check model water levels at Solent ports against reference predictions (UKHO-derived, tidetimes.org.uk), 19 and 22 Dec 2026.
Compares low and high water times (minutes, model minus reference) and range (HW minus LW, metres). Copernicus 15-min sea level beside it."""
import sys, json, calendar, numpy as np
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import cmems
REF = {  # (day, kind, hh:mm, height above CD)
 'Portsmouth': [(11,'H','00:34',4.49),(11,'L','05:43',1.44),(11,'H','12:37',4.48),(11,'L','18:01',1.26),(15,'H','02:59',4.28),(15,'L','08:01',1.72),(15,'H','15:00',4.10),(15,'L','20:20',1.54),(19,'H','06:31',4.12),(19,'L','12:02',1.83),(19,'H','18:55',3.95),(22,'L','02:23',1.35),(22,'H','09:26',4.55),(22,'L','14:55',1.16),(22,'H','21:52',4.47)],
 'Southampton': [(11,'L','05:38',1.44),(11,'L','17:55',1.27),(15,'L','07:50',1.72),(15,'L','20:08',1.54),(19,'H','06:15',4.05),(19,'L','11:47',1.87),(22,'L','02:16',1.36),(22,'H','08:34',4.38),(22,'L','14:47',1.12),(22,'H','21:01',4.31)],
 'Cowes': [(11,'L','05:37',1.50),(11,'L','17:54',1.30),(15,'L','07:56',1.77),(15,'L','20:14',1.59),(19,'H','05:35',3.85),(19,'L','11:50',1.89),(19,'H','18:03',3.68),(22,'L','02:14',1.39),(22,'H','08:38',4.24),(22,'L','14:45',1.17),(22,'H','21:04',4.17)],
 'Lymington': [(11,'H','00:12',2.89),(11,'L','05:27',1.11),(11,'H','12:04',2.96),(11,'L','17:44',0.93),(15,'H','03:30',2.88),(15,'L','07:42',1.39),(15,'H','14:38',2.75),(15,'L','19:55',1.19),(19,'H','06:13',2.80),(19,'L','11:36',1.43),(19,'H','18:24',2.60),(22,'L','01:59',1.09),(22,'H','08:57',3.05),(22,'L','14:31',0.88),(22,'H','21:20',2.93)],
 'Yarmouth': [(11,'L','05:17',1.27),(11,'H','11:39',2.90),(11,'L','17:35',1.13),(15,'H','02:28',2.81),(15,'L','07:33',1.47),(15,'H','14:30',2.74),(15,'L','19:52',1.34),(19,'H','06:29',2.74),(19,'L','11:32',1.55),(19,'H','18:49',2.67),(19,'L','23:58',1.43),(22,'L','01:55',1.20),(22,'H','08:50',2.93),(22,'L','14:28',1.06),(22,'H','21:11',2.90)],
 'Ventnor': [(11,'H','00:08',3.74),(11,'L','05:17',1.41),(11,'H','12:11',3.73),(11,'L','17:35',1.29),(15,'H','02:31',3.57),(15,'L','07:33',1.59),(15,'H','14:32',3.44),(15,'L','19:52',1.47),(19,'H','06:01',3.45),(19,'L','11:32',1.65),(19,'H','18:25',3.31),(19,'L','23:58',1.55),(22,'L','01:55',1.35),(22,'H','08:58',3.78),(22,'L','14:28',1.23),(22,'H','21:25',3.72)],
 'Bembridge': [(19,'H','06:32',2.68),(19,'H','18:58',2.53)]}
RUN = sys.argv[1] if len(sys.argv) > 1 else '/home/claude/solent/run'
hd = json.load(open(RUN + '/hdr.json')); names = json.load(open(RUN + '/pts.json'))
raw = np.fromfile(RUN + '/pts_out.bin', '<f4'); n = len(names); P = raw[:raw.size // (3 * n) * 3 * n].reshape(-1, n, 3)
tm = hd['t0'] + 43200 + np.arange(P.shape[0]) * 300.0
def events(t, z, sep=2.0):
    ev = []
    for i in range(2, len(z) - 2):
        if z[i] == max(z[i-2:i+3]) and z[i] > z[i-2] : k = 'H'
        elif z[i] == min(z[i-2:i+3]) and z[i] < z[i-2]: k = 'L'
        else: continue
        a = (z[i-1] - 2*z[i] + z[i+1]) / 2; b = (z[i+1] - z[i-1]) / 2; dx = -b / (2*a) if a else 0
        ev.append((t[i] + dx * (t[1]-t[0]), z[i] - (b*b/(4*a) if a else 0), k))
    return ev
def match(ev, kind, tref, win=3*3600):
    c = [e for e in ev if e[2] == kind and abs(e[0] - tref) < win]
    return min(c, key=lambda e: abs(e[0] - tref)) if c else None
s = cmems.Store(cmems.SSH); rows = []
for port, refs in REF.items():
    k = names.index(port); z = P[:, k, 0]; evm = events(tm, z)
    j, i = np.fromfile(RUN + '/pts.bin', '<i4').reshape(-1, 2)[k]
    la = hd['lat0'] + j * hd['dlat']; lo = hd['lon0'] + i * hd['dlon']
    cand = sorted(((abs(s.lat[a]-la)/0.0135)**2 + (abs(s.lon[b]-lo)/0.0303)**2, a, b) for a in range(np.abs(s.lat-la).argmin()-3, np.abs(s.lat-la).argmin()+4) for b in range(np.abs(s.lon-lo).argmin()-3, np.abs(s.lon-lo).argmin()+4))
    for _, a, b in cand:
        tc, zc = s.series('zos', [(a, b)], tm[0], tm[-1])
        if np.isfinite(zc).mean() > 0.95: break
    tc5 = tm; zc5 = np.interp(tm, tc, zc[:, 0]); evc = events(tc5, zc5)
    for d, kd, hm, hgt in refs:
        tref = calendar.timegm((2026, 12, d, int(hm[:2]), int(hm[3:]), 0))
        em = match(evm, kd, tref); ec = match(evc, kd, tref)
        rows.append(dict(port=port, day=d, kind=kd, ref=hm, h=hgt, dm=None if not em else round((em[0]-tref)/60), dc=None if not ec else round((ec[0]-tref)/60),
                         zm=None if not em else round(em[1], 2), zc=None if not ec else round(ec[1], 2)))
# ranges: consecutive H and L pairs within each port/day
print(f"{'port':12s} {'day':>3s} {'':2s} {'ref':>5s}  {'ours min':>8s} {'Cop min':>8s}")
for r in rows: print(f"{r['port']:12s} {r['day']:>3d} {r['kind']:2s} {r['ref']:>5s}  {str(r['dm']):>8s} {str(r['dc']):>8s}")
def rng(rows, key):
    out = []
    for port in REF:
        rr = [r for r in rows if r['port'] == port]
        for a, b in zip(rr, rr[1:]):
            if a['kind'] != b['kind'] and a['day'] == b['day'] and a[key] is not None and b[key] is not None:
                ref = abs(a['h'] - b['h']); mod = abs(a[key] - b[key]); out.append((port, a['day'], round(ref, 2), round(mod, 2)))
    return out
rm, rc = rng(rows, 'zm'), rng(rows, 'zc')
print('\nrange (m): port day ref ours Copernicus')
for (p, d, ref, m_), (_, _, _, c_) in zip(rm, rc): print(f'{p:12s} {d:3d} {ref:5.2f} {m_:5.2f} {c_:5.2f}')
dm = np.array([r['dm'] for r in rows if r['dm'] is not None]); dc = np.array([r['dc'] for r in rows if r['dc'] is not None])
print(f'\ntimes, model minus reference: ours mean {dm.mean():+.0f} min, mean abs {abs(dm).mean():.0f}; Copernicus mean {dc.mean():+.0f}, mean abs {abs(dc).mean():.0f}')
er = np.array([m_ / ref for _, _, ref, m_ in rm]); ec_ = np.array([c_ / ref for (_, _, ref, _), (_, _, _, c_) in zip(rm, rc)])
print(f'range ratio model/reference: ours {er.mean():.2f}, Copernicus {ec_.mean():.2f}')
json.dump(rows, default=float, fp=open(RUN + '/tidecheck.json', 'w'))
