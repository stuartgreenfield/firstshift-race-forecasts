"""Which runs each provider holds right now, and when each landed (FORECASTS window, 8 Dec 2026; Stuart 14:21 "check all the forecasts
... as fast as we possibly can ... research"). Read only."""
import re, time, urllib.request, xml.etree.ElementTree as ET
def ls(bucket_url, prefix, delim='/'):
    u = f'{bucket_url}/?list-type=2&prefix={prefix}&delimiter={delim}&max-keys=1000'
    with urllib.request.urlopen(u, timeout=30) as r: x = r.read().decode()
    return re.findall(r'<Prefix>([^<]+)</Prefix>', x)[1:], re.findall(r'<Key>([^<]+)</Key>.*?<LastModified>([^<]+)</LastModified>', x, re.S)
MO = 'https://met-office-atmospheric-model-data.s3-eu-west-2.amazonaws.com'
for model in ('uk-deterministic-2km', 'global-deterministic-10km', 'mogreps-g', 'mogreps-uk'):
    for d in ('20261207', '20261208'):
        try:
            p, _ = ls(MO, f'{model}/{d}')
            print(model, d, 'runs:', [x.split('/')[1][9:13] for x in p], flush=True)
        except Exception as e: print(model, d, 'list failed', str(e)[:100], flush=True)
    try:
        p, _ = ls(MO, f'{model}/20261208')
        for run in p[-3:]:
            _, keys = ls(MO, run, delim='')
            if keys:
                last = max(k[1] for k in keys); first = min(k[1] for k in keys)
                hrs = sorted({int(m.group(1)) for k, _ in keys for m in [re.search(r'PT(\d{4})H', k)] if m})
                print('  ', run, len(keys), 'files, hours', hrs[:1], 'to', hrs[-1:], 'first file', first, 'last file', last, flush=True)
    except Exception as e: print(' detail failed', str(e)[:100], flush=True)
MF = 'https://meteofrance-pnt.s3.rbx.io.cloud.ovh.net'
for run in ('2026-12-08T00:00:00Z', '2026-12-08T03:00:00Z', '2026-12-08T06:00:00Z', '2026-12-08T09:00:00Z', '2026-12-08T12:00:00Z'):
    try:
        _, keys = ls(MF, f'pnt/{run}/arome/001/SP1/', delim='')
        print('bucket arome 0.01', run, len(keys), 'files', (min(k[1] for k in keys), max(k[1] for k in keys)) if keys else '', flush=True)
    except Exception as e: print('bucket arome', run, str(e)[:80])
for r in ('00', '03', '06', '09', '12'):
    u = f'https://opendata.dwd.de/weather/nwp/v1/m/icon-eu/p/U_10M/r/2026-12-08T{r}%3A00/s/PT030H00M.grib2'
    try:
        with urllib.request.urlopen(urllib.request.Request(u, method='HEAD'), timeout=20) as x: print('icon-eu', r, 'Z +30 h:', x.status, x.headers.get('Last-Modified'))
    except Exception as e: print('icon-eu', r, 'Z +30 h:', str(e)[:60])
# 8 Dec 2026: the new watching (AROME every 3 hours; UKV and Met Office global) through the real code
import os, sys, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts')); import landed
for s in ('arome', 'ukv', 'mog', 'gfs', 'icon'): print('landed', s, landed.newest(s, 54), flush=True)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import gate
st = json.load(urllib.request.urlopen('https://raw.githubusercontent.com/stuartgreenfield/firstshift-race-forecasts/site/status.json', timeout=20))
print('published runs:', {k: v.get('run') for k, v in st.get('received', {}).items() if isinstance(v, dict) and k in ('arome', 'ukv', 'mog', 'gfs', 'icon')}, flush=True)
fake = dict(st); fake['built'] = '2026-12-08T00:00Z'   # as if nothing had been published for hours, so only the newer-run rule speaks
print('gate (newer-run rule only):', gate.decide('schedule', fake, now=time.time() + 0)[1], flush=True)
