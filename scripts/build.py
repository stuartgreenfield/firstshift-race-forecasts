"""Forecast job: fetch the newest forecasts for each race area and build the packs the router downloads.
Runs on GitHub Actions every six hours; also runs on a laptop. Usage: python3 scripts/build.py [race ...]"""
import os, sys, time, json, subprocess, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
RACES = sys.argv[1:] or ['cervantes', 'fastnet', 'channel-area', 'northsea-area', 'irishsea-area', 'biscay-area', 'celtic-area', 'solent-area', 'tasman-area']
SOURCES = ['ecmwf', 'aifs', 'gfs', 'ukv', 'mog', 'icon', 'arome', 'arpege', 'nwscur', 'ibicur', 'nwsssh', 'ibissh', 'fssolc', 'nwswav', 'ecwav', 'ecmet', 'mars', 'shom', 'ens', 'glocur']
# F4 (Stuart 25 Nov 2026 15:30, "F1, F2, F6, F8 now, then F4, F5"): a run started for the models that have just landed (FS_ONLY, for example
# "gfs,icon") fetches only those; the publish step carries every other layer across from the live pack unchanged (keep_old_layers.py), so one
# model's new run reaches phones in minutes instead of waiting for a full rebuild of every model.
ONLY = [x.strip() for x in os.environ.get('FS_ONLY', '').split(',') if x.strip()]
# 8 Dec 2026 (Stuart 14:29 and 15:16 "all we can get"): two more UKV layers beside 'ukv' (now the newest 54 h run, every 3 hours):
# 'ukvl' the 03Z and 15Z runs to 120 h, for longer races; 'ukvh' the newest hourly run, to 12 h, for inshore and the start. Switched on by
# FS_UKV_EXTRA=1 (always on test branches; on main only once the app knows them: the Layers list needs each model's style).
if os.environ.get('FS_UKV_EXTRA') == '1': SOURCES = SOURCES[:4] + ['ukvl', 'ukvh'] + SOURCES[4:]
if ONLY: SOURCES = [x for x in SOURCES if x in ONLY]; print('only these models this run:', SOURCES, flush=True)
# models that cover only European waters, and the global one used instead where they do not reach (21 Nov 2026, Sydney Hobart, F114)
REGIONAL = {'ukv', 'ukvl', 'ukvh', 'icon', 'arome', 'arpege', 'nwscur', 'ibicur', 'nwsssh', 'ibissh', 'fssolc', 'nwswav', 'mars', 'shom'}; GLOBAL_ONLY = {'glocur'}

# 24 Nov 2026 (Stuart 10:02, "add server run"; 07:52, the newest runs delivered at once): hours after the run time from which a model's
# files are complete, checked on the providers' servers on 24 Nov for the 00Z run: AROME 0.01 deg all hours by 01:55 (Meteo-France bucket),
# ICON-EU all hours by 03:27 (DWD open data). Everything else keeps the 7 hours used since 12 Nov until its timing is checked.
LAG = {'arome': 3, 'icon': 4, 'gfs': 5}   # 24 Nov 19:10 (Stuart 19:06 "Go"): GFS 0.25 is expected out within 5 h of its run (to be confirmed by the new-run watcher's log); at 7 h a 16:00 build still took 06Z
def cycles(lag_h=7, n=4, step=6):
    """Latest 00/06/12/18 UTC cycles that should be published by now, newest first."""
    t = time.time() - lag_h * 3600; t -= t % (step * 3600)
    return [time.strftime('%Y%m%d%H', time.gmtime(t - step * 3600 * i)) for i in range(n)]

import landed   # F1 (Stuart 25 Nov 15:30): runs chosen by checking they have landed
def order(src, hrs, cyc):
    """The runs to try for one model, newest first: those that have landed (landed.py), then older ones as a fall-back; the old fixed
    wait (LAG) only when the model has no check or its server could not be asked."""
    skip = (lambda c: c[-2:] in ('06', '18')) if (src == 'ens' and hrs > 100) else (lambda c: False)   # the ensemble's 06Z and 18Z runs stop at 144 h
    try: got = landed.newest(src, hrs, skip=skip)
    except Exception as e: print(src, 'landed check failed:', e, flush=True); got = None
    old = [c for c in (cycles(LAG.get(src, 7), n=8 if src == 'arome' else 4, step=3 if src == 'arome' else 6) if src in LAG else cyc) if not skip(c)]   # 8 Dec 2026: AROME every 3 hours
    if not got: return old
    return got + [c for c in old if c < got[-1]]

def good(path, need_h):
    try:
        z = np.load(path); return len(z['hours']) >= 3 and float(z['hours'][-1]) >= need_h
    except Exception: return False

log = {}; recv = {}
# 21 Nov 2026: the ECMWF family fetched once for every area by fetch_shared.py (FS_SHARED); an area cuts its own piece
SHARED_DIR = os.environ.get('FS_SHARED'); SHARED_INFO = {}
if SHARED_DIR:
    try: SHARED_INFO = json.load(open(os.path.join(SHARED_DIR, 'shared.json')))
    except Exception as e: print('no shared forecasts:', e, flush=True)
def from_shared(src, box, hrs, dest):
    """Cut the shared download of one source to this area's box (0.3 degrees round it, as fetch.py does) and hours; False if it cannot."""
    d = os.path.join(SHARED_DIR or '', src); files = [f for f in os.listdir(d) if f.endswith('.npz')] if os.path.isdir(d) else []
    if src + '.npz' not in files: return False
    for f in files:
        z = dict(np.load(os.path.join(d, f)))
        if 'lat' in z and 'lon' in z:
            la, lo = z['lat'], z['lon']; iy = np.where((la >= box['s'] - .3) & (la <= box['n'] + .3))[0]; ix = np.where((lo >= box['w'] - .3) & (lo <= box['e'] + .3))[0]
            if not len(iy) or not len(ix): return False
            ny, nx = len(la), len(lo)
            for k, a in list(z.items()):
                if hasattr(a, 'ndim') and a.ndim >= 2 and a.shape[-2:] == (ny, nx): z[k] = a[..., iy[0]:iy[-1] + 1, ix[0]:ix[-1] + 1]
            z['lat'], z['lon'] = la[iy[0]:iy[-1] + 1], lo[ix[0]:ix[-1] + 1]
        if 'hours' in z and z['hours'].ndim == 1:
            hh = z['hours']; keep = hh <= hrs; n = len(hh)
            for k, a in list(z.items()):
                if k != 'hours' and hasattr(a, 'ndim') and a.ndim >= 3 and a.shape[0] == n: z[k] = a[keep]
            z['hours'] = hh[keep]
        np.savez_compressed(os.path.join(dest, f), **z)
    return True
for race in RACES:
    st = json.load(open(os.path.join(ROOT, 'static', race, 'static.json')))
    b = st['box']; data = os.path.join(ROOT, 'work', race); os.makedirs(data, exist_ok=True)
    cyc = cycles(); T0 = None
    hrs = int(st['course'].get('hours', 48)) + 6
    env = dict(os.environ, FS_DATA=data, FS_BOX=f"{b['s']},{b['n']},{b['w']},{b['e']}", FS_HOURS=str(hrs))
    # Resilience (21 Nov 2026, Stuart 09:58 "resilience of the servers to delivery up to date data quickly"): the 08:19 UTC run of 21 Nov waited
    # 50 minutes for one source (ecmet: the 00Z try timed out at 25 min, then the older 12Z took another 25), so every area published 40 minutes
    # late. Each area now has a time budget (FS_FETCH_MIN, 20 min): a source not in by then is left out this run, and the publish step keeps
    # its last good run, marked as older (keep_old_layers.py), so a slow server holds up only its own layer.
    T_END = time.time() + float(os.environ.get('FS_FETCH_MIN', '20')) * 60
    europe = b['s'] > 30 and b['w'] > -40 and b['e'] < 45
    def one(src):
        if (src in REGIONAL and not europe) or (src in GLOBAL_ONLY and europe): return
        if src == 'mars' and (b['s'] > 50.0 or b['n'] < 48.6 or b['w'] > -1.2 or b['e'] < -3.3): return   # the 250 m model only covers the western Channel
        if src == 'shom' and (b['s'] > 50.1 or b['n'] < 48.47 or b['w'] > -1.44 or b['e'] < -3.5): return   # the SHOM atlas covers the Channel Islands and Gulf of St Malo only (16 Dec 2026)
        first = None
        sh = SHARED_INFO.get(src) or {}
        if sh.get('run'):   # the shared download, if it is the run this area would take first
            want = order(src, hrs, cyc)[:1]
            t1 = time.time()
            if want and sh['run'] == want[0] and from_shared(src, b, hrs, data) and good(os.path.join(data, src + '.npz'), min(hrs, 240) - 12 if (src in ('ecmwf', 'ecmet', 'ecwav') and want[0][-2:] in ('06', '18') and hrs > 144) else 30):
                log[f'{race}:{src}'] = f"{sh['run']} shared ({sh.get('secs', '?')}s once for all areas, cut here in {time.time() - t1:.0f}s)"; recv[src] = dict(run=sh['run'], at=sh['at'], latest=sh['latest'], newest=sh['newest'])
                print(src, log[f'{race}:{src}'], flush=True); return
        if src == 'fssolc':   # 24 Dec 2026 (daily check): tide constants, not a forecast run: fetch.py writes fssolc/*.json and .bin, no fssolc.npz, so
            # good() said "too few hours" and every run was tried (and downloaded) four times. One try; "no overlap" is not a failure.
            t1 = time.time()
            try: r = subprocess.run([sys.executable, os.path.join(HERE, 'fetch.py'), src], env=env, capture_output=True, text=True, timeout=min(1500, max(60, T_END - t1)))
            except subprocess.TimeoutExpired: log[f'{race}:{src}'] = 'constants timed out'; print(src, log[f'{race}:{src}'], flush=True); return
            got = [f for f in ('fssolc.json',) if os.path.exists(os.path.join(data, 'fssolc', f))] + (['coastal'] if os.path.isdir(os.path.join(data, 'fssolc', 'coastal')) else [])
            txt = (r.stderr or r.stdout or '')
            if r.returncode == 0 and got: log[f'{race}:{src}'] = f'constants ok in {time.time() - t1:.0f}s ({", ".join(got)})'
            elif 'no overlap' in txt: log[f'{race}:{src}'] = 'not used in this area (no overlap)'
            else: log[f'{race}:{src}'] = f'constants failed (exit {r.returncode}): {txt[-200:]}'
            print(src, log[f'{race}:{src}'].replace(chr(10), ' '), flush=True); return
        cyc_s = order(src, hrs, cyc)   # F1: the newest run that has landed first (24 Nov's fixed waits only as the fall-back)
        print(src, 'runs to try', cyc_s[:4], flush=True)
        for i, c in enumerate(cyc_s):
            if first is None: first = c   # the newest run this model should have by now
            out = os.path.join(data, src + '.npz')
            if os.path.exists(out): os.remove(out)
            t1 = time.time(); left = T_END - t1
            if left < 60:
                log[f'{race}:{src}'] = f'{c} not tried: out of time (the last good run is kept)'; print(src, 'try', log[f'{race}:{src}'], flush=True); break
            try:
                r = subprocess.run([sys.executable, os.path.join(HERE, 'fetch.py'), src], env=dict(env, FS_RUN=c), capture_output=True, text=True, timeout=min(1500, left))
            except subprocess.TimeoutExpired:
                log[f'{race}:{src}'] = f'{c} timed out'; print(src, 'try', log[f'{race}:{src}'], flush=True); continue   # every failed try in the job log, not only the last (19 Nov 2026)
            need = min(hrs, 240) - 12 if (src in ('ecmwf', 'ecmet', 'ecwav') and c[-2:] in ('06', '18') and hrs > 144) else (10 if src == 'ukvh' else (12 if src in ('mars', 'shom') else 30) + 6 * i)   # F2 (ukvh: a 12 h run, 8 Dec 2026): a 06Z/18Z run counts only when joined to its full length
            if r.returncode == 0 and good(out, need):
                log[f'{race}:{src}'] = f'{c} in {time.time() - t1:.0f}s'; recv[src] = dict(run=c, at=int(time.time()), latest=(c == first), newest=first); break
            why = 'exit ' + str(r.returncode) if r.returncode else 'too few hours'
            log[f'{race}:{src}'] = f'{c} failed ({why}): {(r.stderr or r.stdout)[-200:]}'; print(src, 'try', log[f'{race}:{src}'].replace(chr(10), ' '), flush=True)
        else:   # no cycle worked: leave nothing behind, so the router simply goes without this source this time
            out = os.path.join(data, src + '.npz')
            if os.path.exists(out): os.remove(out)
        print(src, log[f'{race}:{src}'], flush=True)
    # all sources at once: the job takes about as long as the slowest source, not the sum
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(len(SOURCES)) as ex: list(ex.map(one, SOURCES))
    t0c = cyc[0]
    for c in (cyc[:3] if (not ONLY or 'ecmwf' in ONLY) else []):   # the big-picture chart, from the newest ECMWF run that has it (F4: only when ECMWF is in this run; otherwise the live one is carried across)
        try:
            r = subprocess.run([sys.executable, os.path.join(HERE, 'fetch_overview.py')], env=dict(env, FS_RUN=c, FS_BOX='', FS_OVERVIEW_BOX='' if europe else f"{b['s'] - 8},{b['n'] + 8},{b['w'] - 12},{b['e'] + 12}"), capture_output=True, text=True, timeout=900)
            ok = r.returncode == 0
        except subprocess.TimeoutExpired:
            ok = False; r = None
        log[f'{race}:overview'] = f'{c} ok' if ok else f'{c} failed: {((r.stderr or r.stdout) if r else "timed out")[-300:]}'
        print('overview', log[f'{race}:overview'], flush=True)
        if ok: break
    json.dump(recv, open(os.path.join(data, 'received.json'), 'w'))   # when each forecast reached the server
    T0e = time.mktime(time.strptime(t0c, '%Y%m%d%H')) - time.timezone
    r = subprocess.run([sys.executable, os.path.join(HERE, 'pack_live.py')], env=dict(env, FS_SITE=os.path.join(ROOT, 'site', race), FS_STATIC=os.path.join(ROOT, 'static', race), FS_T0=str(T0e)))
    if r.returncode: sys.exit(r.returncode)
    if race != 'cervantes':   # every race uses the same router page; only its pack differs
        import shutil
        for f in os.listdir(os.path.join(ROOT, 'site', 'cervantes')):
            if f.endswith(('.html', '.js', '.css', '.woff2')): shutil.copy(os.path.join(ROOT, 'site', 'cervantes', f), os.path.join(ROOT, 'site', race, f))   # .woff2: the built-in typefaces (daily check 25 Nov: 404 in every area but cervantes)
# one area per job (the forecast workflow runs the areas side by side): each writes its own part, the publish job merges them
part = os.environ.get('FS_STATUS_PART')
json.dump(dict(built=time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime()), sources=log, received=recv), open(os.path.join(ROOT, 'site', part or 'status.json'), 'w'), indent=1)
