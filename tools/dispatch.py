"""Stage 2 dispatcher (Stuart 9 Dec 2026 09:44; FORECAST-STAGE2-PLAN-2026-12-09.md): runs every family's gate in one short pass and starts
the workflow "Race forecasts by family" only for the families with something new, so each family runs when its own model lands.

During the test (branch stage2) it also writes the comparison log: every pass it reads status.json of the old job's branch 'site' and of the
families' branch (SITE_OUT, 'site-v2'), and records the first time each model's run was seen published on each. The log is the file
compare.json on the branch 'stage2-compare' (tools/compare_v2.py prints it as a table).

Env: GH_TOKEN (the workflow's GITHUB_TOKEN, Actions write, Contents write), GITHUB_REPOSITORY, GITHUB_REF_NAME, SITE_OUT,
     LOOP_MINUTES (0: one pass; more: a pass every 5 minutes for that long, then the dispatcher starts itself again), DRY (1: decide only)."""
import base64, json, os, sys, time, urllib.error, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gate, families

REPO = os.environ.get('GITHUB_REPOSITORY', 'stuartgreenfield/firstshift-race-forecasts')
REF = os.environ.get('GITHUB_REF_NAME', 'stage2')
SITE_OUT = os.environ.get('SITE_OUT', 'site-v2')
TOKEN = os.environ.get('GH_TOKEN', '')
DRY = os.environ.get('DRY') == '1'
LOG_BRANCH = 'stage2-compare'

def api(path, method='GET', body=None):
    req = urllib.request.Request('https://api.github.com/repos/' + REPO + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Authorization': 'Bearer ' + TOKEN, 'Accept': 'application/vnd.github+json', 'User-Agent': 'FirstShift-Race-forecasts'})
    with urllib.request.urlopen(req, timeout=30) as r:
        t = r.read(); return json.loads(t) if t else {}

def status_of(branch):
    try:
        j = api(f'/contents/status.json?ref={branch}')
        return json.loads(base64.b64decode(j['content']))
    except Exception as e:
        print(f'no status.json on {branch}:', str(e)[:120]); return None

def last_started():
    """When each family's newest collection (not a dry run) was started on this branch."""
    out = {}
    try:
        for r in api(f'/actions/workflows/collect-family.yml/runs?branch={REF}&per_page=100').get('workflow_runs', []):
            t = (r.get('display_title') or '').split()
            if len(t) == 2 and t[0] == 'family' and t[1] not in out:
                out[t[1]] = time.mktime(time.strptime(r['created_at'], '%Y-%m-%dT%H:%M:%SZ')) - time.timezone
    except Exception as e: print('last runs not read:', str(e)[:120])
    return out

def busy_families():
    """Families with a collection queued or running on this branch (the run name is 'family <name>')."""
    out = set()
    for st in ('queued', 'in_progress', 'waiting', 'pending', 'requested'):
        try:
            for r in api(f'/actions/workflows/collect-family.yml/runs?branch={REF}&status={st}&per_page=50').get('workflow_runs', []):
                t = (r.get('display_title') or '').split()
                if len(t) >= 2 and t[0] == 'family' and 'dry' not in t[2:3] and '(dry' not in t: out.add(t[1])   # a dry run publishes nothing: it does not hold a family back
        except Exception as e: print('runs list failed', st, str(e)[:120])
    return out

def start(workflow, inputs):
    api(f'/actions/workflows/{workflow}/dispatches', 'POST', dict(ref=REF, inputs=inputs))

def record(old, new):
    """Comparison log: first time each (model, run) was seen published on 'site' and on SITE_OUT, and the pre-route times."""
    now = int(time.time())
    try:
        f = api(f'/contents/compare.json?ref={LOG_BRANCH}'); sha = f['sha']; log = json.loads(base64.b64decode(f['content']))
    except urllib.error.HTTPError as e:
        if e.code != 404: print('compare log not read:', e); return
        sha = None; log = {'started': int(time.time())}   # runs already published on both when the log began are not compared
        try:   # first time: the log branch, from this branch's commit
            ref = api(f'/git/ref/heads/{REF}')['object']['sha']; api('/git/refs', 'POST', {'ref': f'refs/heads/{LOG_BRANCH}', 'sha': ref})
        except urllib.error.HTTPError as e2:
            if e2.code != 422: print('log branch not made:', e2); return
    except Exception as e: print('compare log not read:', e); return
    changed = False
    for name, st in (('site', old), (SITE_OUT, new)):
        if not st: continue
        for m, v in (st.get('received') or {}).items():
            if not isinstance(v, dict) or not v.get('run'): continue
            row = log.setdefault('runs', {}).setdefault(m, {}).setdefault(str(v['run']), {})
            if name not in row: row[name] = now; changed = True
        for k in ('preroutes',):
            t = st.get(k)
            if t and t not in log.setdefault(k, {}).setdefault(name, []):
                log[k][name].append(t); log[k][name] = log[k][name][-60:]; changed = True
    if not changed: return
    for m in log.get('runs', {}):   # keep the last 40 runs of each model
        rr = log['runs'][m]
        if len(rr) > 40: log['runs'][m] = dict(sorted(rr.items())[-40:])
    log['updated'] = now
    body = dict(message=f'compare log {time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(now))}', branch=LOG_BRANCH,
                content=base64.b64encode(json.dumps(log, indent=1, sort_keys=True).encode()).decode())
    if sha: body['sha'] = sha
    try: api('/contents/compare.json', 'PUT', body)
    except Exception as e: print('compare log not written:', str(e)[:160])

def one_pass():
    t0 = time.time()
    new = status_of(SITE_OUT)
    busy = busy_families(); tried = last_started()
    started = []
    for fam, models in families.FAMILIES.items():
        if fam in busy: print(f'{fam:12s} running already'); continue
        try: run, why = gate.decide_family(fam, models, new, tried=tried.get(fam))
        except Exception as e: run, why = False, 'gate failed: ' + str(e)[:160]
        print(f'{fam:12s} {"START" if run else "skip "} {why}', flush=True)
        if run and not DRY:
            try: start('collect-family.yml', dict(family=fam, why=why[:200])); started.append(fam)
            except Exception as e: print(fam, 'not started:', str(e)[:200])
    if REF != 'main' or os.environ.get('COMPARE') == '1':
        record(status_of('site'), new)
    print(f'pass done in {time.time() - t0:.0f} s; started: {", ".join(started) or "none"}', flush=True)

if __name__ == '__main__':
    loop = float(os.environ.get('LOOP_MINUTES') or 0)
    end = time.time() + loop * 60
    while True:
        print(time.strftime('--- %H:%M:%S UTC', time.gmtime()), flush=True)
        try: one_pass()
        except Exception as e: print('pass failed:', e, flush=True)
        if time.time() + 300 > end: break
        time.sleep(300 - (time.time() % 300) + 5)   # on the 5-minute marks, as the Cloudflare clock
    if loop and not DRY:
        try: start('dispatch-families.yml', dict(loop_minutes=str(int(loop)))); print('dispatcher started again for', int(loop), 'minutes')
        except Exception as e: print('dispatcher NOT started again:', e); sys.exit(1)
