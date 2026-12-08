"""Meteo-France API test (FORECASTS window, 8 Dec 2026; Stuart 11:33 "B: second source"). Read only; publishes nothing.
1. mf_api.write_runs(): the runs the API holds and each one's area. 2. fetch.py arome for a Solent box, 6 hours, through the real code path
(the open bucket has no run after 7 Dec 06Z, so the API is used). 3. fetch.py arpege for the Channel, 14 hours. 4. gate.py's decision."""
import json, os, subprocess, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import mf_api, numpy as np
print('secret present:', mf_api.available(), flush=True)
t = time.time(); out = mf_api.write_runs(); print('listed in', round(time.time() - t), 's', flush=True)
for m in out:
    for r in out[m]: print(' ', m, r['run'], 'to', r['last_h'], 'h, envelope', r.get('env'), r.get('error', ''), flush=True)
for model, box, hrs in (('arome', '50.45,50.88,-2.05,-0.9', 6), ('arpege', '48.0,51.2,-6.5,2.5', 14)):
    run = (mf_api.landed(model, 1) or [None])[0]
    if not run: print(model, 'no run on the API'); continue
    data = os.path.join(ROOT, 'work', 'probe_' + model); os.makedirs(data, exist_ok=True); t = time.time()
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'fetch.py'), model], env=dict(os.environ, FS_DATA=data, FS_BOX=box, FS_HOURS=str(hrs), FS_RUN=run), capture_output=True, text=True, timeout=900)
    print(model, run, 'exit', r.returncode, 'in', round(time.time() - t), 's |', (r.stdout or '')[-400:].replace('\n', ' '), '|', (r.stderr or '')[-400:].replace('\n', ' '), flush=True)
    try:
        z = np.load(os.path.join(data, model + '.npz'))
        print('  npz:', {k: getattr(z[k], 'shape', None) for k in z.files}, 'hours', list(z['hours'])[:16], flush=True)
        u = z['u'] if 'u' in z.files else None
        if u is not None: print('  u range', float(np.nanmin(u)), float(np.nanmax(u)), flush=True)
    except Exception as e: print('  npz not read:', e, flush=True)
r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'gate.py')], env=dict(os.environ, CLOCK='1'), capture_output=True, text=True, timeout=300)
print('gate:', (r.stdout or '').strip()[-500:], (r.stderr or '')[-300:], flush=True)
try: os.remove(mf_api.TOKFILE)
except OSError: pass

# 8 Dec 2026: GFS from NOAA's own server (NOMADS), the second source for GFS: 3 hours of the newest run through fetch.py with NOMADS first
sys.path.insert(0, os.path.join(ROOT, 'scripts')); import landed
g = landed.newest('gfs', 6) or []
print('gfs landed (Amazon or NOMADS):', g[:3], flush=True)
if g:
    data = os.path.join(ROOT, 'work', 'probe_gfs'); os.makedirs(data, exist_ok=True); t = time.time()
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'fetch.py'), 'gfs'], env=dict(os.environ, FS_DATA=data, FS_BOX='50.45,50.88,-2.05,-0.9', FS_HOURS='3', FS_RUN=g[0], FS_GFS_NOMADS_FIRST='1'), capture_output=True, text=True, timeout=600)
    print('gfs from NOMADS first', g[0], 'exit', r.returncode, 'in', round(time.time() - t), 's |', (r.stdout or '')[-300:].replace('\n', ' '), '|', (r.stderr or '')[-300:].replace('\n', ' '), flush=True)
