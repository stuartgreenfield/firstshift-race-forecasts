"""Manning roughness by sea-bed type for the Solent model (FORECASTS, 20 Dec 2026; Stuart 08:59 "can we find sea bed material data from free
sources and tune the model further?").
Source: EMODnet Geology seabed substrate, 1:250,000 (in UK waters this is the BGS DIGSBS250k map, reclassified to Folk 7 classes), with
the 1:1,000,000 layer underneath to fill any gap. WFS layers gtk:seabed_substrate_250k and gtk:seabed_substrate_1m at
drive.emodnet-geology.eu. Credit: "EMODnet Geology seabed substrate; contains British Geological Survey materials (c) UKRI".
(The EUSeaMap layer emodnet_open:eusm2023_subs_full first tried is not published under that name: HTTP 400, run 50605040891.)
Writes run/mann.bin (float32, one Manning n per model cell). Values are starting values from the literature for each class; the model run's
[manning] argument scales the whole map (argument / 0.025) for calibration.
Usage: python3 seabed.py run"""
import sys, os, json, re, urllib.request, collections, numpy as np
RUN = sys.argv[1] if len(sys.argv) > 1 else 'run'
HERE = os.path.dirname(os.path.abspath(__file__)); CFG = json.load(open(os.environ.get('SOLENT_CFG', os.path.join(HERE, 'config.json'))))
S, N, W, E = CFG['box']; h = json.load(open(os.path.join(RUN, 'hdr.json'))); ny, nx = h['ny'], h['nx']
# Manning n by Folk 7 class (starting values): mud smoothest, rock roughest
N7 = {11: 0.019, 12: 0.020, 13: 0.021, 2: 0.022, 4: 0.026, 3: 0.027, 5: 0.032}
DEFAULT = 0.025
N7[5] = N7[5] * float(CFG.get('rock_scale', 1.0))   # 26 Dec 2026: rock (class 5) alone, for an area that sets rock_scale
def get(layer):
    cache = os.path.join(HERE, CFG.get('data', 'data'), 'seabed-%s.json' % layer)
    if not os.path.exists(cache):
        url = ('https://drive.emodnet-geology.eu/geoserver/gtk/wfs?service=WFS&version=1.1.0&request=GetFeature&typeName=gtk:%s'
               '&outputFormat=application/json&srsName=EPSG:4326&bbox=%s,%s,%s,%s,EPSG:4326') % (layer, W, S, E, N)
        req = urllib.request.Request(url, headers={'User-Agent': 'FirstShift-Race-forecasts'})
        open(cache, 'wb').write(urllib.request.urlopen(req, timeout=600).read())
    F = json.load(open(cache)).get('features', [])
    cnt = collections.Counter(str(f['properties'].get('folk_7cl_txt')) for f in F); print('seabed:', layer, len(F), 'features', cnt.most_common(8))
    return [(f['geometry'], N7.get(int(f['properties'].get('folk_7cl') or 0), DEFAULT)) for f in F if f.get('geometry')]
from rasterio.features import rasterize
from rasterio.transform import from_origin
tr = from_origin(h['lon0'] - h['dlon'] / 2, h['lat0'] + (ny - 0.5) * h['dlat'], h['dlon'], h['dlat'])   # north-up raster over the model grid (lat0, lon0 are cell centres)
os.makedirs(os.path.join(HERE, 'data'), exist_ok=True)
M = np.full((ny, nx), DEFAULT, 'float32')
for layer in ('seabed_substrate_1m', 'seabed_substrate_250k'):   # finer map drawn last, on top
    sh = get(layer)
    if sh:
        R = rasterize(sh, out_shape=(ny, nx), transform=tr, fill=0, dtype='float32'); M = np.where(R > 0, R, M)
if (M == DEFAULT).all(): print('seabed: no substrate polygons over the box; Manning 0.025 everywhere')   # 21 Dec 2026: not fatal for other areas
M = M[::-1]   # back to south-up rows like the model
M.astype('<f4').tofile(os.path.join(RUN, 'mann.bin'))
vals, c = np.unique(np.round(M, 3), return_counts=True)
print('seabed: Manning n over the grid', {float(v): int(k) for v, k in zip(vals, c)})
