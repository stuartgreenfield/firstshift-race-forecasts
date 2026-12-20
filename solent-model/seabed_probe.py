"""Try the free sea-bed sources from a GitHub runner and print what each returns (FORECASTS, 20 Dec 2026)."""
import urllib.request, json, collections
B = (50.50, 50.95, -2.00, -0.75)
for lay in ('seabed_substrate_250k', 'seabed_substrate_100k', 'seabed_substrate_50k_multiscale', 'seabed_substrate_1m'):
    u = ('https://drive.emodnet-geology.eu/geoserver/gtk/wfs?service=WFS&version=1.1.0&request=GetFeature&typeName=gtk:%s'
         '&outputFormat=application/json&srsName=EPSG:4326&bbox=%s,%s,%s,%s,EPSG:4326') % (lay, B[2], B[0], B[3], B[1])
    try:
        b = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'FirstShift'}), timeout=300).read(); d = json.loads(b)
        F = d.get('features', []); print('==', lay, 'features', len(F), 'bytes', len(b))
        if F:
            print(' props', {k: v for k, v in F[0]['properties'].items()})
            for key in F[0]['properties']:
                vals = collections.Counter(str(f['properties'].get(key))[:40] for f in F)
                if 1 < len(vals) < 25: print('  ', key, vals.most_common(10))
            g = F[0]['geometry']; print(' geom', g['type'], str(g['coordinates'])[:120])
    except Exception as e:
        print('==', lay, 'ERROR', e, getattr(e, 'read', lambda: b'')()[:400])
