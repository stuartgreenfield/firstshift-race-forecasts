"""Quick check of seabed.py on a runner before a model sweep (FORECASTS, 20 Dec 2026): builds a stand-in hdr.json for the 100 m grid."""
import json, os, subprocess, numpy as np
H = os.path.dirname(os.path.abspath(__file__)); c = json.load(open(os.path.join(H, 'config.json'))); S, N, W, E = c['box']
os.makedirs('/tmp/sb', exist_ok=True); d = 0.00104
json.dump({'ny': 432, 'nx': 1200, 'lat0': S + d / 2, 'lon0': W + d / 2, 'dlat': d, 'dlon': d}, open('/tmp/sb/hdr.json', 'w'))
subprocess.run(['python3', os.path.join(H, 'seabed.py'), '/tmp/sb'], check=True)
M = np.fromfile('/tmp/sb/mann.bin', '<f4').reshape(432, 1200)
for name, la, lo in [('Bramble', 50.789, -1.296), ('Hurst narrows', 50.705, -1.548), ('Cowes Roads', 50.770, -1.300), ('Nab', 50.667, -0.952), ('Poole Bay', 50.680, -1.850)]:
    print(name, M[int((la - S) / d), int((lo - W) / d)])
