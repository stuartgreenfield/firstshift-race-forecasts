"""Mean sea level above LAT (Z0) across the model area from Copernicus's own sea level, 15-min, Oct 2023 to now:
Z0 = mean(zos) - min(zos) at each Copernicus sea cell. The 3-year lowest water (tide plus surge) stands in for LAT."""
import sys, os, json, numpy as np, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import cmems
CFG = json.load(open(os.environ.get('SOLENT_CFG', os.path.join(HERE, 'config.json')))); S, N, W, E = CFG['box']
s = cmems.Store(cmems.SSH); za = s.md['zos/.zarray']; at = s.md['zos/.zattrs']; ch = za['chunks']; fill = za['fill_value']
iy = np.where((s.lat >= S - .03) & (s.lat <= N + .03))[0]; ix = np.where((s.lon >= W - .05) & (s.lon <= E + .05))[0]
last = int(np.searchsorted(s.t, time.time())); nb = last // ch[0] + 1
out = []
for by in range(iy[0] // ch[1], iy[-1] // ch[1] + 1):
    for bx in range(ix[0] // ch[2], ix[-1] // ch[2] + 1):
        blocks = []
        for tb in range(nb):
            b = cmems.get(f'{s.url}/zos/{tb}.{by}.{bx}', missing_ok=True)
            blocks.append(None if b is None else cmems.dec(b, za['dtype']).reshape(ch))
        if all(x is None for x in blocks): continue
        A = np.concatenate([x if x is not None else np.full(ch, fill, za['dtype']) for x in blocks])[:last]
        for a in range(ch[1]):
            for c in range(ch[2]):
                y, x = by * ch[1] + a, bx * ch[2] + c
                if y not in iy or x not in ix: continue
                z = A[:, a, c]; z = z[z != fill]
                if len(z) < 50000: continue
                z = z * at['scale_factor'] + at['add_offset']; out.append((s.lat[y], s.lon[x], z.mean() - z.min(), z.max() - z.min()))
        print('chunk', by, bx, len(out), flush=True)
np.save(CFG['z0'], np.array(out)); o = np.array(out)
print('cells', len(o), 'Z0 range', o[:, 2].min().round(2), o[:, 2].max().round(2))
for n, la, lo in [('Christchurch Bay', 50.70, -1.70), ('Hurst', 50.70, -1.55), ('Cowes', 50.77, -1.30), ('Portsmouth', 50.79, -1.11), ('Selsey', 50.70, -0.98), ('Ventnor', 50.58, -1.20)]:
    d = (o[:, 0] - la) ** 2 + ((o[:, 1] - lo) * 0.63) ** 2; k = d.argmin(); print(n, round(o[k, 2], 2), 'range', round(o[k, 3], 2))
