import json, os, numpy as np
MIND = float(os.environ.get('SOLENT_PORT_MINDEPTH', '2.0'))   # 20 Dec: 5 m tested, port cells of 2 to 3 m gave late low waters
CFG = json.load(open(os.environ.get('SOLENT_CFG', 'config.json')))
hd = json.load(open('run/hdr.json')); ny, nx = hd['ny'], hd['nx']; h = np.fromfile('run/h.bin', '<f4').reshape(ny, nx)
lat = hd['lat0'] + np.arange(ny) * hd['dlat']; lon = hd['lon0'] + np.arange(nx) * hd['dlon']
PORTS = {'Portsmouth': (50.800, -1.112), 'Southampton': (50.893, -1.396), 'Calshot Castle': (50.818, -1.308), 'Cowes': (50.764, -1.297),
         'Lymington': (50.750, -1.525), 'Yarmouth': (50.709, -1.500), 'Hurst Point': (50.707, -1.552), 'Totland Bay': (50.682, -1.548),
         'Ryde': (50.734, -1.160), 'Bembridge': (50.693, -1.083), 'Ventnor': (50.593, -1.205), 'Lee-on-the-Solent': (50.802, -1.205)}
if 'ports' in CFG: PORTS = {k: tuple(v) for k, v in CFG['ports'].items()}   # 21 Dec 2026: other areas
out = []; names = []
for n, (la, lo) in PORTS.items():
    J, I = np.mgrid[0:ny, 0:nx]; d = (lat[J] - la) ** 2 + ((lon[I] - lo) * 0.633) ** 2; d[h < MIND] = 9  # a cell at least MIND m below MSL (default 2 m, so it never dries)
    j, i = np.unravel_index(np.argmin(d), d.shape); out.append((j, i)); names.append(n)
    print(f'{n:18s} cell {lat[j]:.4f} {lon[i]:.4f}  depth {h[j, i]:.1f} m  {np.sqrt(d[j, i]) * 111:.2f} km from the port')
np.array(out, '<i4').tofile('run/pts.bin'); json.dump(names, open('run/pts.json', 'w'))
