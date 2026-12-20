"""Try the free sea-bed sources from a GitHub runner and print what each returns (FORECASTS, 20 Dec 2026)."""
import urllib.request, json
B = (50.50, 50.95, -2.00, -0.75)
T = {
 'eusm wfs1.1 lonlat': 'https://ows.emodnet-seabedhabitats.eu/geoserver/emodnet_open/wfs?service=WFS&version=1.1.0&request=GetFeature&typeName=emodnet_open:eusm2023_subs_full&outputFormat=application/json&srsName=EPSG:4326&maxFeatures=3&bbox=%s,%s,%s,%s,EPSG:4326' % (B[2], B[0], B[3], B[1]),
 'eusm wfs2 nobbox': 'https://ows.emodnet-seabedhabitats.eu/geoserver/emodnet_open/wfs?service=WFS&version=2.0.0&request=GetFeature&typeNames=emodnet_open:eusm2023_subs_full&count=2&outputFormat=application/json',
 'eusm caps': 'https://ows.emodnet-seabedhabitats.eu/geoserver/emodnet_open/wfs?service=WFS&version=2.0.0&request=GetCapabilities',
 'geology caps': 'https://drive.emodnet-geology.eu/geoserver/gtk/wfs?service=WFS&version=2.0.0&request=GetCapabilities',
 'bgs page': 'https://www.bgs.ac.uk/download/offshore-seabed-sediments-250k-gis-geopackage/',
}
for k, u in T.items():
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'FirstShift-Race-forecasts'}), timeout=120); b = r.read()
        print('==', k, r.status, len(b)); t = b.decode('utf8', 'replace')
        if 'caps' in k:
            import re; names = re.findall(r'<(?:wfs:)?Name>([^<]+)</', t); print([n for n in names if 'subs' in n.lower() or 'sediment' in n.lower()][:30])
        elif 'page' in k:
            import re; print(sorted(set(re.findall(r'https?://[^"\']+(?:download|wpdmdl|\.zip|\.gpkg)[^"\']*', t)))[:15])
        else: print(t[:1500])
    except Exception as e:
        body = getattr(e, 'read', lambda: b'')()
        print('==', k, 'ERROR', e, body[:800])
