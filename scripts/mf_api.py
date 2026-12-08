"""Meteo-France's own API as the second source for AROME (0.01 deg, France) and ARPEGE (0.1 deg, Europe) 10 m wind.
FORECASTS window, 8 Dec 2026 (Stuart 11:33 "B: second source"; 13:06 "absolutely solid ... as quickly as possible"). Meteo-France's free
open-data bucket (meteofrance-pnt) published nothing after 7 Dec 06Z while the API, with a free account (username firstshift), still held
every run (probe of 13:06: AROME to 8 Dec 09Z, ARPEGE to 06Z). The bucket stays the first source; this module is used only when the bucket
lacks a run.
Secret MF_APPLICATION_ID (GitHub, set by Stuart): the Application ID, or the whole curl line it came in (the ID after "Basic" is taken).
Only the gate and the shared job get the secret; they write work/_shared/mf_runs.json so the area jobs know which runs the API holds.
The token lasts an hour and a new one cancels the old, so one token is kept per job in work/_shared/.mf_token and renewed on a 401.
Never prints the Application ID or the token."""
import json, os, re, threading, time, urllib.error, urllib.parse, urllib.request

TOKEN_URL = 'https://portail-api.meteofrance.fr/token'
BASE = 'https://public-api.meteofrance.fr/public'
EP = {'arome': ('arome/1.0', 'wcs/MF-NWP-HIGHRES-AROME-001-FRANCE-WCS'),
      'arpege': ('arpege/1.0', 'wcs/MF-NWP-GLOBAL-ARPEGE-01-EUROPE-WCS')}
IND = {'10u': 'U_COMPONENT_OF_WIND__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND', '10v': 'V_COMPONENT_OF_WIND__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND'}
SHARED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'work', '_shared')
TOKFILE = os.path.join(SHARED, '.mf_token'); RUNSFILE = os.path.join(SHARED, 'mf_runs.json')
_lock = threading.Lock(); _last = [0.0]; GAP = 0.7   # at most about 85 requests a minute (the subscription allows 100)

def app_id():
    a = os.environ.get('MF_APPLICATION_ID', '').strip().strip('"\'').strip()
    m = re.search(r'Basic\s+([A-Za-z0-9+/=_-]+)', a)
    return m.group(1) if m else a
def available(): return bool(app_id())

def _new_token():
    req = urllib.request.Request(TOKEN_URL, data=b'grant_type=client_credentials', headers={'Authorization': 'Basic ' + app_id(),
          'Content-Type': 'application/x-www-form-urlencoded', 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=30) as r: j = json.load(r)
    tok = j['access_token']; os.makedirs(SHARED, exist_ok=True)
    tmp = TOKFILE + '.part'; json.dump(dict(t=tok, exp=time.time() + int(j.get('expires_in', 3600)) - 120), open(tmp, 'w')); os.replace(tmp, TOKFILE)
    return tok
def _token(fresh=False):
    with _lock:
        if not fresh:
            try:
                j = json.load(open(TOKFILE))
                if j['exp'] > time.time(): return j['t']
            except Exception: pass
        return _new_token()

def _get(path, params, binary=False, tries=5):
    q = urllib.parse.urlencode(params, doseq=True); fresh = False
    for i in range(tries):
        with _lock:
            w = _last[0] + GAP - time.time()
            if w > 0: time.sleep(w)
            _last[0] = time.time()
        req = urllib.request.Request(f'{BASE}/{path}?{q}', headers={'Authorization': 'Bearer ' + _token(fresh)}); fresh = False
        try:
            with urllib.request.urlopen(req, timeout=120) as r: b = r.read(); return b if binary else b.decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            if e.code == 401: fresh = True; continue                        # token cancelled by a newer one: take a new token
            if e.code == 404: raise
            if e.code in (429, 500, 502, 503, 504) and i < tries - 1: time.sleep(4 * (i + 1)); continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):      # Meteo-France refused connections now and then (probe, 8 Dec)
            if i < tries - 1: time.sleep(4 * (i + 1)); continue
            raise

def _iso(run): return f'{run[:4]}-{run[4:6]}-{run[6:8]}T{run[8:10]}.00.00Z'

def runs(model):
    """Runs (YYYYMMDDHH, newest first) the API holds for this model's 10 m wind, with the last forecast hour each reaches."""
    ver, ep = EP[model]
    cap = _get(f'{ver}/{ep}/GetCapabilities', {'service': 'WCS', 'version': '2.0.1'})
    out = sorted({i.split('___')[1] for i in re.findall(r'<wcs:CoverageId>([^<]+)</wcs:CoverageId>', cap) if i.startswith(IND['10u'] + '___')}, reverse=True)
    res = []
    for iso in out[:4]:
        run = iso[:4] + iso[5:7] + iso[8:10] + iso[11:13]
        try:
            desc = _get(f'{ver}/{ep}/DescribeCoverage', {'service': 'WCS', 'version': '2.0.1', 'coverageid': f"{IND['10u']}___{iso}"})
            axes = re.findall(r'<gmlrgrid:coefficients>([^<]+)</gmlrgrid:coefficients>', desc)
            secs = [int(x) for a in axes for x in a.split() if x.isdigit() and int(x) % 3600 == 0 and int(x) >= 3600 * 2]
            env = re.search(r'<gml:lowerCorner>([^<]+)</gml:lowerCorner>\s*<gml:upperCorner>([^<]+)</gml:upperCorner>', desc)
            res.append(dict(run=run, last_h=max(secs) // 3600 if secs else 0, hours=sorted({s // 3600 for s in secs} | {0, 1}),
                            env=[float(x) for x in (env.group(1) + ' ' + env.group(2)).split()] if env else None))
        except Exception as e:
            res.append(dict(run=run, last_h=0, hours=[], env=None, error=str(e)[:120]))
    return res

def write_runs():
    """Called by the shared job: which AROME and ARPEGE runs the API holds, for every area job (no secret needed there)."""
    out = {}
    for m in EP:
        try: out[m] = runs(m)
        except Exception as e: out[m] = []; print('mf api: could not list', m, str(e)[:160], flush=True)
    os.makedirs(SHARED, exist_ok=True); json.dump(dict(at=int(time.time()), **out), open(RUNSFILE, 'w'))
    for m in EP: print('mf api', m, [(r['run'], r['last_h']) for r in out[m]], flush=True)
    return out

def landed(model, need_h):
    """Runs the API holds to at least need_h hours (newest first), from the shared job's list; [] if there is none."""
    try: j = json.load(open(RUNSFILE))
    except Exception: return []
    return [r['run'] for r in j.get(model, []) if r.get('last_h', 0) >= need_h]

def envelope(model, run):
    try:
        for r in json.load(open(RUNSFILE)).get(model, []):
            if r['run'] == run and r.get('env'): return r['env']   # [lat_s, lon_w, lat_n, lon_e] as Meteo-France gives it (to be checked by the test)
    except Exception: pass
    return None

def grib(model, run, short, hour, box):
    """One hour of 10 m U or V ('10u' or '10v') as a GRIB message, cut to box dict(s, n, w, e) by Meteo-France."""
    ver, ep = EP[model]
    return _get(f'{ver}/{ep}/GetCoverage', {'service': 'WCS', 'version': '2.0.1', 'coverageid': f'{IND[short]}___{_iso(run)}',
                'format': 'application/wmo-grib', 'subset': ['height(10)', f'time({hour * 3600})', f"lat({box['s']},{box['n']})", f"long({box['w']},{box['e']})"]}, binary=True)
