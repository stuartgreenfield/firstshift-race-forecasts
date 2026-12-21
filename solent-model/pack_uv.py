"""After a model run: hourly u, v at the ~100 m sea cells, for the tide-constant fit (FORECASTS, 19 Dec 2026).
Writes uv_part.npz: t (unix s), mask (ny, nx) of cells wet in every kept frame, u, v int16 mm/s [frame, cell], z int16 mm sea level
(20 Dec 2026, for high and low water from our own model), lat0 dlat lon0 dlon.
Usage: python3 pack_uv.py run out.npz"""
import sys, os, json, numpy as np
RUN, OUT = sys.argv[1], sys.argv[2]
HERE = os.path.dirname(os.path.abspath(__file__)); CFG = json.load(open(os.environ.get('SOLENT_CFG', os.path.join(HERE, 'config.json'))))
h = json.load(open(os.path.join(RUN, 'hdr.json'))); ny, nx = h['ny'], h['nx']
raw = np.memmap(os.path.join(RUN, 'out.bin'), dtype='<i2', mode='r'); nf = raw.size // (ny * nx * 3)
F = raw[:nf * ny * nx * 3].reshape(nf, ny, nx, 3)
dep = np.fromfile(os.path.join(RUN, 'h.bin'), '<f4').reshape(ny, nx)
t = h['t0'] + CFG['spinup_h'] * 3600.0 + np.arange(nf) * float(CFG.get('out_every_s', 3600))
keep = np.where(np.abs((t / 3600.0) - np.round(t / 3600.0)) < 1e-6)[0]   # whole hours
mask = np.ones((ny, nx), bool)
for k in keep: mask &= (dep + F[k, :, :, 0] / 1000.0) > 0.10   # wet at every hour (drying cells are left to the day files)
U = np.stack([F[k, :, :, 1][mask] for k in keep]).astype(np.int16); V = np.stack([F[k, :, :, 2][mask] for k in keep]).astype(np.int16)
Z = np.stack([F[k, :, :, 0][mask] for k in keep]).astype(np.int16)   # sea level, mm about mean sea level
np.savez_compressed(OUT, t=t[keep], mask=mask, u=U, v=V, z=Z, lat0=h['lat0'], dlat=h['dlat'], lon0=h['lon0'], dlon=h['dlon'])
print('uv part', OUT, 'hours', len(keep), 'wet cells', int(mask.sum()), 'MB %.0f' % (os.path.getsize(OUT) / 1e6))
