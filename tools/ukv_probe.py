"""UKV run lengths by run hour (FORECASTS window, 8 Dec 2026; Stuart 14:29: a shorter and a longer UKV). Read only."""
import re, urllib.request
MO = 'https://met-office-atmospheric-model-data.s3-eu-west-2.amazonaws.com'
def keys(prefix):
    out, tok = [], None
    while True:
        u = f'{MO}/?list-type=2&prefix={prefix}&max-keys=1000' + (f'&continuation-token={urllib.request.quote(tok)}' if tok else '')
        x = urllib.request.urlopen(u, timeout=60).read().decode()
        out += re.findall(r'<Key>([^<]+)</Key>\s*<LastModified>([^<]+)</LastModified>', x)
        m = re.search(r'<NextContinuationToken>([^<]+)</NextContinuationToken>', x)
        if not m: return out
        tok = m.group(1)
for run in ('20261207T1200Z', '20261207T1500Z', '20261207T1800Z', '20261207T2100Z', '20261208T0000Z', '20261208T0300Z', '20261208T0600Z', '20261208T0700Z', '20261208T0800Z', '20261208T0900Z', '20261208T1000Z', '20261208T1100Z'):
    k = [(a, t) for a, t in keys(f'uk-deterministic-2km/{run}/') if a.endswith('wind_speed_at_10m.nc')]
    hrs = sorted(int(re.search(r'PT(\d{4})H', a).group(1)) for a, _ in k)
    ts = sorted(t for _, t in k)
    print(run, 'wind files', len(k), 'to', (hrs[-1] if hrs else None), 'h; first', ts[0] if ts else '', 'last', ts[-1] if ts else '', flush=True)
