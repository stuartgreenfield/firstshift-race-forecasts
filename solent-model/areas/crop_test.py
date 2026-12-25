"""Scheme test: the frames (15 min) cut to 49.60 to 49.90N, 2.50 to 1.70W, as int16 mm and mm/s."""
import json, sys, numpy as np
h = json.load(open('run/hdr.json')); ny, nx = h['ny'], h['nx']; D = np.fromfile('run/out.bin', '<i2').reshape(-1, ny, nx, 3)
la = h['lat0'] + h['dlat'] * np.arange(ny); lo = h['lon0'] + h['dlon'] * np.arange(nx); j = (la > 49.60) & (la < 49.90); i = (lo > -2.50) & (lo < -1.70)
np.savez_compressed(sys.argv[1], D=D[:, j][:, :, i], lat=la[j], lon=lo[i], t0=h['t0'] + 12 * 3600, dt=900.0, depth=np.fromfile('run/h.bin', '<f4').reshape(ny, nx)[j][:, i]); print(D.shape)
