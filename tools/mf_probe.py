"""Meteo-France API probe (FORECASTS window, 8 Dec 2026; Stuart 11:33 "B: second source", 12:38 "key added").
Read only. Checks that the secret MF_APPLICATION_ID gives a token, lists the newest AROME (0.01, France) and ARPEGE (0.1, Europe)
runs the API holds for 10 m wind, and fetches one hour of U and V over a small Solent box from each, as GRIB, to show the shape.
Never prints the Application ID or the token."""
import base64, json, os, re, sys, time, urllib.parse, urllib.request

APP = os.environ.get('MF_APPLICATION_ID', '').strip().strip('"\'').strip()
_m = re.search(r'Basic\s+([A-Za-z0-9+/=_-]+)', APP)
if _m: APP = _m.group(1)   # the whole curl line or header was pasted: keep only the Application ID after "Basic"
print('secret: after tidying,', len(APP), 'characters; dots:', APP.count('.'), '; Basic found:', bool(_m), flush=True)
TOKEN_URL = 'https://portail-api.meteofrance.fr/token'
BASE = 'https://public-api.meteofrance.fr/public'
MODELS = {
    'arome':  ('arome/1.0',  'wcs/MF-NWP-HIGHRES-AROME-001-FRANCE-WCS'),
    'arpege': ('arpege/1.0', 'wcs/MF-NWP-GLOBAL-ARPEGE-01-EUROPE-WCS'),
}
IND = {'u': 'U_COMPONENT_OF_WIND__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND', 'v': 'V_COMPONENT_OF_WIND__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND'}

HDR = {}
def token():
    if not APP: sys.exit('MF_APPLICATION_ID is not set in this run')
    if APP.count('.') == 2:   # a JWT: an API key (header apikey) or a one-hour token, not an Application ID
        try:
            pl = json.loads(base64.urlsafe_b64decode(APP.split('.')[1] + '=' * (-len(APP.split('.')[1]) % 4)))
            print('secret: a JWT; expires', time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(pl.get('exp', 0))), '; type fields:', sorted(k for k in pl if k in ('keytype', 'tokenType', 'token_type', 'scope', 'sub', 'aut')), flush=True)
        except Exception as e: print('secret: JWT shape but payload unreadable', e, flush=True)
        return APP   # a one-hour OAuth token works as Bearer until it expires (test only)
    print('secret: present,', len(APP), 'characters, base64 shape:', bool(re.fullmatch(r'[A-Za-z0-9+/=]+', APP)), flush=True)
    req = urllib.request.Request(TOKEN_URL, data=b'grant_type=client_credentials', headers={'Authorization': 'Basic ' + APP,
          'Content-Type': 'application/x-www-form-urlencoded', 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=30) as r: st, ct, b = r.status, r.headers.get('content-type'), r.read()
    except urllib.error.HTTPError as e: st, ct, b = e.code, e.headers.get('content-type'), e.read()
    try: j = json.loads(b)
    except Exception: j = None
    if not j or 'access_token' not in j:
        print('token: refused, HTTP', st, ct, (b[:200] if not (j and 'access_token' in j) else b'')); sys.exit(1)
    print('token: ok, lasts', j.get('expires_in'), 's', flush=True)
    return j['access_token']

def get(tok, path, params, binary=False):
    q = urllib.parse.urlencode(params, doseq=True)
    req = urllib.request.Request(f'{BASE}/{path}?{q}', headers=dict(HDR) if not tok else {'Authorization': 'Bearer ' + tok})
    for i in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as r: b = r.read(); return b if binary else b.decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            body = e.read()[:300]
            print('  HTTP', e.code, body, flush=True)
            if e.code in (429, 500, 502, 503, 504) and i < 3: time.sleep(5 * (i + 1)); continue
            raise
        except urllib.error.URLError as e:
            print('  connection:', e.reason, flush=True)
            if i < 3: time.sleep(5 * (i + 1)); continue
            raise

def main():
    tok = token()
    for name, (ver, ep) in MODELS.items():
        cap = get(tok, f'{ver}/{ep}/GetCapabilities', {'service': 'WCS', 'version': '2.0.1'})
        ids = re.findall(r'<wcs:CoverageId>([^<]+)</wcs:CoverageId>', cap)
        print(f'{name}: {len(ids)} coverages in GetCapabilities', flush=True)
        runs = sorted({i.split('___')[1] for i in ids if i.startswith(IND['u'] + '___')})
        print(f'{name}: runs with 10 m-type U wind: {runs[-6:]}', flush=True)
        if not runs: continue
        run = runs[-1]
        for c in ('u', 'v'):
            cid = f'{IND[c]}___{run}'
            desc = get(tok, f'{ver}/{ep}/DescribeCoverage', {'service': 'WCS', 'version': '2.0.1', 'coverageid': cid})
            heights = re.findall(r'<gmlrgrid:coefficients>([^<]+)</gmlrgrid:coefficients>', desc)
            print(f'  {cid}: axis coefficients (first 2 lists, cut): {[h[:120] for h in heights[:2]]}', flush=True)
            t0 = time.time()
            b = get(tok, f'{ver}/{ep}/GetCoverage', {'service': 'WCS', 'version': '2.0.1', 'coverageid': cid, 'format': 'application/wmo-grib',
                     'subset': ['height(10)', 'time(3600)', 'lat(50.6,50.9)', 'long(-1.6,-1.0)']}, binary=True)
            print(f'  GetCoverage {c} +1 h Solent box: {len(b)} bytes in {time.time() - t0:.1f} s, starts {b[:4]!r}', flush=True)
            try:
                import eccodes
                h = eccodes.codes_new_from_message(b)
                vals = eccodes.codes_get_values(h)
                print('   ', {k: eccodes.codes_get(h, k) for k in ('shortName', 'level', 'dataDate', 'dataTime', 'endStep', 'Ni', 'Nj',
                       'latitudeOfFirstGridPointInDegrees', 'longitudeOfFirstGridPointInDegrees', 'iDirectionIncrementInDegrees')},
                      'values', round(float(vals.min()), 2), 'to', round(float(vals.max()), 2), flush=True)
                eccodes.codes_release(h)
            except Exception as e:
                print('    could not read as GRIB:', e, flush=True)

if __name__ == '__main__':
    main()
