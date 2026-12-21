"""Model output to the Solent tide layer file (FORECASTS, 19 Dec 2026; Stuart 16:39 "lets get this built to integrate in to the test site").
Reads run/out.bin (int16 frames eta mm, u mm/s, v mm/s on the model's ~100 m grid) and run/hdr.json, and writes fssol.npz:
  u, v   int16 mm/s, [frame, lat, lon], on a 200 m grid (2 x 2 model cells averaged over the wet ones), -32768 = land or dry
  t      unix time of each frame (hourly), lat, lon cell centres, res_m 200, note.
The forecast job (scripts/fetch.py source 'fssol') takes the hours each area needs from it and packs it like the other tide layers.
Usage: python3 tolayer.py run out.npz [step_s]"""
import sys, os, json, numpy as np
RUN = sys.argv[1] if len(sys.argv) > 1 else 'run'; OUT = sys.argv[2] if len(sys.argv) > 2 else 'fssol.npz'
STEP = float(sys.argv[3]) if len(sys.argv) > 3 else 3600.0
HERE = os.path.dirname(os.path.abspath(__file__)); CFG = json.load(open(os.environ.get('SOLENT_CFG', os.path.join(HERE, 'config.json'))))
h = json.load(open(os.path.join(RUN, 'hdr.json'))); ny, nx = h['ny'], h['nx']
raw = np.memmap(os.path.join(RUN, 'out.bin'), dtype='<i2', mode='r'); nf = raw.size // (ny * nx * 3)
F = raw[:nf * ny * nx * 3].reshape(nf, ny, nx, 3)
dep = np.fromfile(os.path.join(RUN, 'h.bin'), '<f4').reshape(ny, nx) if os.path.exists(os.path.join(RUN, 'h.bin')) else None
outdt = float(CFG.get('out_every_s', 3600)); t_first = h['t0'] + CFG['spinup_h'] * 3600.0
t = t_first + np.arange(nf) * outdt
keep = np.where(np.abs(((t - t[0]) / STEP) - np.round((t - t[0]) / STEP)) < 1e-6)[0]
ny2, nx2 = ny // 2, nx // 2
lat = h['lat0'] + (np.arange(ny2) * 2 + 0.5) * h['dlat']; lon = h['lon0'] + (np.arange(nx2) * 2 + 0.5) * h['dlon']
U = np.full((len(keep), ny2, nx2), -32768, np.int16); V = U.copy()
for n, k in enumerate(keep):
    f = np.asarray(F[k, :ny2 * 2, :nx2 * 2], np.float32)
    eta, u, v = f[..., 0] / 1000.0, f[..., 1], f[..., 2]
    wet = (dep[:ny2 * 2, :nx2 * 2] + eta > 0.10) if dep is not None else ((u != 0) | (v != 0))
    w = wet.reshape(ny2, 2, nx2, 2).sum((1, 3))
    su = np.where(wet, u, 0).reshape(ny2, 2, nx2, 2).sum((1, 3)); sv = np.where(wet, v, 0).reshape(ny2, 2, nx2, 2).sum((1, 3))
    ok = w >= 2   # at least half the four cells wet
    U[n][ok] = np.round(su[ok] / w[ok]).astype(np.int16); V[n][ok] = np.round(sv[ok] / w[ok]).astype(np.int16)
np.savez_compressed(OUT, u=U, v=V, t=t[keep], lat=lat, lon=lon, res_m=200,
                    note='FirstShift Solent tide model, 200 m, tide only (edges from tide constituents), u v in mm/s')
print('fssol', OUT, 'frames', len(keep), 'from', t[keep][0], 'to', t[keep][-1], 'grid', ny2, 'x', nx2,
      'sea cells', int((U[0] != -32768).sum()), 'size MB %.1f' % (os.path.getsize(OUT) / 1e6))
