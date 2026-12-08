"""Microsoft Planetary Computer copy of the Met Office UKV and global 10 km models, as a free second source (FORECASTS window, 8 Dec 2026). Read only."""
import json, time, urllib.parse, urllib.request
STAC = 'https://planetarycomputer.microsoft.com/api/stac/v1'
def j(u, data=None):
    rq = urllib.request.Request(u, data=json.dumps(data).encode() if data else None, headers={'Content-Type': 'application/json'} if data else {})
    return json.load(urllib.request.urlopen(rq, timeout=60))
for coll in ('met-office-uk-deterministic-near-surface', 'met-office-global-deterministic-near-surface'):
    try:
        c = j(f'{STAC}/collections/{coll}'); print(coll, 'found; summaries keys', list((c.get('summaries') or {}).keys())[:8], flush=True)
        r = j(f'{STAC}/search', dict(collections=[coll], limit=5, sortby=[dict(field='datetime', direction='desc')]))
        for it in r.get('features', [])[:5]:
            p = it['properties']; a = it.get('assets', {})
            print(' ', it['id'][:80], {k: p.get(k) for k in ('datetime', 'forecast:reference_time', 'forecast:horizon', 'created', 'updated') if k in p}, 'assets', list(a)[:6], flush=True)
        it = r['features'][0]; k = [k for k in it['assets'] if 'wind' in k.lower()][:2] or list(it['assets'])[:1]
        href = it['assets'][k[0]]['href']; print('  asset', k[0], href[:150], flush=True)
        sas = j('https://planetarycomputer.microsoft.com/api/sas/v1/sign?href=' + urllib.parse.quote(href, safe=''))['href']
        with urllib.request.urlopen(urllib.request.Request(sas, method='HEAD'), timeout=60) as x: print('  signed HEAD', x.status, x.headers.get('Content-Length'), x.headers.get('Last-Modified'), flush=True)
    except Exception as e: print(coll, 'failed:', str(e)[:200], flush=True)
# the real code path with the Planetary Computer first (FS_MO_PC_FIRST)
import os, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for src, run in (('ukv', '2026120803'), ('mog', '2026120800')):
    data = os.path.join(ROOT, 'work', 'pc_' + src); os.makedirs(data, exist_ok=True); t = time.time()
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'fetch.py'), src], env=dict(os.environ, FS_DATA=data, FS_BOX='50.45,50.88,-2.05,-0.9', FS_HOURS='6', FS_RUN=run, FS_MO_PC_FIRST='1'), capture_output=True, text=True, timeout=900)
    print(src, run, 'from the Planetary Computer: exit', r.returncode, 'in', round(time.time() - t), 's |', (r.stdout or '')[-300:].replace('\n', ' '), '|', (r.stderr or '')[-300:].replace('\n', ' '), flush=True)
