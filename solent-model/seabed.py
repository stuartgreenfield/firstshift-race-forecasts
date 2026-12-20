"""Manning roughness by sea-bed type for the Solent model (FORECASTS, 20 Dec 2026; Stuart 08:59 "can we find sea bed material data from free
sources and tune the model further?").
Source: EMODnet Seabed Habitats EUSeaMap 2023 seabed substrate (Folk 5 classes, built from EMODnet Geology substrate maps), CC BY 4.0, WFS
layer emodnet_open:eusm2023_subs_full. Credit: "EUSeaMap (2023) broad-scale seabed habitat map, EMODnet Seabed Habitats, CC BY 4.0".
Writes run/mann.bin (float32, one Manning n per model cell). Values are starting values from the literature for each class; the model run's
[manning] argument scales the whole map (argument / 0.025) for calibration.
Usage: python3 seabed.py run"""
import sys, os, json, re, urllib.request, collections, numpy as np
RUN = sys.argv[1] if len(sys.argv) > 1 else 'run'
HERE = os.path.dirname(os.path.abspath(__file__)); CFG = json.load(open(os.environ.get('SOLENT_CFG', os.path.join(HERE, 'config.json'))))
S, N, W, E = CFG['box']; h = json.load(open(os.path.join(RUN, 'hdr.json'))); ny, nx = h['ny'], h['nx']
# Manning n by substrate (starting values): mud smoothest, rock roughest
N_BY = [('rock', 0.032), ('boulder', 0.032), ('coarse', 0.027), ('mixed', 0.026), ('muddy sand', 0.021), ('sandy mud', 0.020),
        ('sand', 0.022), ('mud', 0.019), ('seagrass', 0.026), ('kelp', 0.030), ('mussel', 0.028), ('maerl', 0.027)]
DEFAULT = 0.025
URL = ('https://ows.emodnet-seabedhabitats.eu/geoserver/emodnet_open/wfs?service=WFS&version=2.0.0&request=GetFeature'
       '&typeNames=emodnet_open:eusm2023_subs_full&outputFormat=application/json&srsName=EPSG:4326'
       f'&bbox={S},{W},{N},{E},urn:ogc:def:crs:EPSG::4326')
cache = os.path.join(HERE, 'data', 'seabed.json')
if not os.path.exists(cache):
    req = urllib.request.Request(URL, headers={'User-Agent': 'FirstShift-Race-forecasts'})
    open(cache, 'wb').write(urllib.request.urlopen(req, timeout=600).read())
G = json.load(open(cache)); F = G.get('features', [])
keys = collections.Counter(k for f in F for k in f.get('properties', {})); print('seabed: features', len(F), 'properties', keys.most_common(8))
def label(p):   # the substrate name, whatever the field is called
    for k in ('substrate', 'Substrate', 'subs', 'folk_5cl_txt', 'folk_5cl', 'eunis2019c', 'Allcomb'):
        if p.get(k): return str(p[k])
    return ' '.join(str(v) for v in p.values() if isinstance(v, str))
def n_of(text):
    t = text.lower()
    for word, n in N_BY:
        if re.search(r'\b' + word, t): return n
    return DEFAULT
from rasterio.features import rasterize
from rasterio.transform import from_origin
tr = from_origin(h['lon0'] - h['dlon'] / 2, h['lat0'] + (ny - 0.5) * h['dlat'], h['dlon'], h['dlat'])   # north-up raster over the model grid (lat0, lon0 are cell centres)
shapes = [(f['geometry'], n_of(label(f.get('properties', {})))) for f in F if f.get('geometry')]
cnt = collections.Counter(label(f.get('properties', {}))[:40] for f in F); print('seabed: classes', cnt.most_common(10))
M = rasterize(shapes, out_shape=(ny, nx), transform=tr, fill=DEFAULT, dtype='float32')[::-1]   # back to south-up rows like the model
M.astype('<f4').tofile(os.path.join(RUN, 'mann.bin'))
vals, c = np.unique(np.round(M, 3), return_counts=True)
print('seabed: Manning n over the grid', {float(v): int(k) for v, k in zip(vals, c)})
