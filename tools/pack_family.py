"""Stage 2 packer (Stuart 9 Dec 2026 09:44; FORECAST-STAGE2-PLAN-2026-12-09.md). Works on a checkout of the published branch as it is at
this moment (PUB), so families publish one after another and never over each other (tools/publish_lease.sh retries if another family
published first).

  python3 tools/pack_family.py family PUB NEW <family>
      NEW holds <area>/pack (packs built with only this family's models, FS_ONLY) and status-<area>.json. For each area: this family's new
      layers go in, every other model's layer is kept as published (scripts/keep_old_layers.py with FS_ONLY), a model of this family that
      failed keeps its last good run marked older. An area where this family has no layer (Meteo-France off Australia) is left untouched,
      so its pre-routes stay unmarked. Where the pack changes, the pre-routes stay, marked older (mark_older). status.json: merged as the old publish step does, plus 'families' (when each family last published).
  python3 tools/pack_family.py pre PUB PRE
      PRE holds pre-<job>/<page>/pre/ from the pre-route jobs. Routes built on the pack published now go onto their page. Since Stuart's
      choice of 9 Dec 2026 10:10 ("Keep older pre-routes, marked"), routes built on an older pack stay until newer ones arrive, with
      routes.json 'older': true and 'pack_built' (the pack now published); their 'built' stays the pack they were routed on.

  11 Dec 2026 (Stuart 15:49 and 15:54, TOOLS FIXES chat): ready-made routes (pre-routes) are switched off: "working out routes for all the
  courses based on the fact there's a standard boat is just wasting CPU time ... concentrate on getting the best forecasts and the best tides
  onto the app". Every publish now takes any pre/ folder off every page (drop_pre), and mode 'pre' refuses. The app routes for itself."""
import glob, json, os, shutil, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE); import families
KINDS = ('wind', 'tide', 'level', 'wave', 'met', 'ens')   # level: sea level (19 Dec 2026, HW1)
MAX_OLDER_H = 24   # Stuart 9 Dec 2026 11:06 ("after 24hrs"): the age limit for older pre-routes, from the pack they were routed on

def load(p, d=None):
    try: return json.load(open(p))
    except Exception: return d

CYCLE_H = {'arome': 3, 'ukv': 3, 'ukvh': 1, 'ukvl': 12, 'ens': 12}   # hours between runs; every other model 6
def _t(run):
    return int(time.mktime(time.strptime(str(run)[:10], '%Y%m%d%H')) - time.timezone)
def compute_ages(st, now=None):
    """Stuart 10 Dec 2026 08:05 (choice A, FORECAST-AGE-ADVICE-2026-12-10.md): what the route cards need, per model, from FirstShift's own
    record. status.json "ages": {model: {run, arrived, cycle_h, delay_h, next_run, next_due, behind}}:
      run       the run held (YYYYMMDDHH, UTC)
      arrived   when that run was first published here (epoch s; from "published", else "arrivals")
      cycle_h   hours between this model's runs
      delay_h   usual hours from a run's time to its arrival here (median of the last 12 runs)
      next_run  the run after the one held; next_due its usual arrival (epoch s) = next_run time + delay_h
      behind    at the moment of writing: runs after the one held whose usual arrival + 1 h has passed (0 = newest expected)
    The app can work 'behind' out again at any moment from run, cycle_h and delay_h (count k >= 1 with
    run time + k * cycle_h + delay_h + 1 h <= now), so it stays right on a phone that has been offline."""
    now = now or time.time(); out = {}
    rec = st.get('received') or {}; arr = st.get('arrivals') or {}; pub = st.get('published') or {}
    for m, v in rec.items():
        if not isinstance(v, dict) or not v.get('run'): continue
        try:
            run = str(v['run'])[:10]; rt = _t(run)
            when = {}
            for x in list(arr.get(m, [])) + list(pub.get(m, [])):   # the EARLIEST record of each run (first fetched or first published)
                if isinstance(x, list) and len(x) == 2 and x[1]:
                    r = str(x[0])[:10]; when[r] = min(when.get(r, x[1]), x[1])
            d = sorted((t - _t(r)) / 3600 for r, t in when.items() if 0 < t - _t(r) < 30 * 3600)
            delay = round(d[len(d) // 2], 1) if d else None
            cyc = CYCLE_H.get(m, 6)
            nxt = rt + cyc * 3600
            behind = 0
            if delay is not None:
                while rt + (behind + 1) * cyc * 3600 + delay * 3600 + 3600 <= now and behind < 9: behind += 1
            out[m] = dict(run=run, arrived=int(when.get(run) or v.get('at') or 0) or None, cycle_h=cyc, delay_h=delay,
                          next_run=time.strftime('%Y%m%d%H', time.gmtime(nxt)), next_due=int(nxt + delay * 3600) if delay is not None else None, behind=behind)
        except Exception as e: print('age not worked out for', m, e)
    return out

def area_runs_from_packs(pub):
    """11 Dec 2026: each area's run of each model, read from the published pack itself (layer run_t0), so the family gate never works
    from a stale record (ICON was restarted every 15 minutes while Cervantes' record said 18Z and its pack held 00Z)."""
    out = {}
    for a in sorted(os.listdir(pub)):
        j = load(os.path.join(pub, a, 'pack', 'pack.json'))
        if not j: continue
        out[a] = {l['id']: time.strftime('%Y%m%d%H', time.gmtime(l['run_t0'])) for l in j.get('layers', [])
                  if l.get('kind') in KINDS and l.get('run_t0') and not (len(l['id']) == 3 and l['id'][0] == 'e' and l['id'][1:].isdigit())}
    return out

def merge_status(pub, parts, fam=None, models=()):
    prev = load(os.path.join(pub, 'status.json'), {}) or {}
    src = dict(prev.get('sources', {})); rec = dict(prev.get('received', {}))
    for f in parts:
        j = load(f, {}) or {}
        src.update({k: v for k, v in j.get('sources', {}).items()}); rec.update(j.get('received', {}))
    arr = {}
    try:   # R29 (2 Dec 2026): when each model's runs first reached a job, twelve kept (as the old publish step)
        pa = prev.get('arrivals'); arr = {k: [x for x in v if isinstance(x, list) and len(x) == 2] for k, v in pa.items() if isinstance(v, list)} if isinstance(pa, dict) else {}
        for k, v in rec.items():
            if not isinstance(v, dict) or not v.get('run'): continue
            a = arr.get(k, []); run = str(v['run'])
            if not any(str(x[0]) == run for x in a): a.append([run, int(v.get('at') or time.time())])
            arr[k] = sorted(a, key=lambda x: str(x[0]))[-12:]
    except Exception as e: print('arrivals not updated:', e)
    now = int(time.time()); stamp = time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime(now))
    out = dict(prev, built=stamp, forecasts_built=stamp, sources=src, received=rec, arrivals=arr)
    ar = dict(prev.get('area_runs') or {})   # stage 2: the run of each model in each area's published pack (the family gate reads it)
    for f in parts:
        area = os.path.basename(f)[len('status-'):-len('.json')]
        r = (load(f, {}) or {}).get('received') or {}
        if r: ar[area] = dict(ar.get(area) or {}, **{m: v.get('run') for m, v in r.items() if isinstance(v, dict)})
    out['area_runs'] = ar
    try:   # the packs themselves are the truth (11 Dec 2026); the status parts only fill an area with no pack yet
        for a, runs in area_runs_from_packs(pub).items(): out['area_runs'][a] = runs
    except Exception as e: print('area runs not read from the packs:', e)
    if fam:
        fa = dict(prev.get('families') or {}); fa[fam] = dict(published=now, runs={m: rec[m].get('run') for m in models if isinstance(rec.get(m), dict)})
        out['families'] = fa
        pubh = dict(prev.get('published') or {})   # stage 2: when each model's run was published here (the comparison with the old job)
        for m in models:
            v = rec.get(m)
            if isinstance(v, dict) and v.get('run'):
                h = [x for x in pubh.get(m, []) if isinstance(x, list)]
                if not any(str(x[0]) == str(v['run']) for x in h): h.append([str(v['run']), now])
                pubh[m] = h[-12:]
        out['published'] = pubh
    out['ages'] = compute_ages(out)
    return out

BY_DATA = {'copernicus', 'mars'}   # 10 Dec 2026: their "run" is the clock cycle they were fetched in, so unchanged means the same bytes
def same_files(pub, new, area, layer):
    """True when every file of this layer is byte for byte the file published."""
    import filecmp
    for v in ('full', 'lite', 'atlas'):
        for k in ('file', 'runs'):
            f = (layer.get(v) or {}).get(k)
            if not f: continue
            a, b = os.path.join(new, area, 'pack', f), os.path.join(pub, area, 'pack', f)
            if not (os.path.isfile(a) and os.path.isfile(b) and filecmp.cmp(a, b, shallow=False)): return False
    return True

# 11 Dec 2026 P0 (Stuart 07:49 "A now"): the app takes the FIRST tide layer in pack.json, so every pack keeps the old job's layer order
# (scripts/pack_live.py): winds, then tides nwscur, ibicur, mars, glocur, then waves, weather, ensemble, depth last. Stage 2 had put the
# publishing family's layers first (MARS first in the Channel on 11 Dec: no tide arrows).
CANON = ['ukv', 'ukvl', 'ukvh', 'ecmwf', 'gfs', 'aifs', 'mog', 'icon', 'arome', 'arpege', 'nwscur', 'ibicur', 'mars', 'shom', 'glocur', 'nwsssh', 'ibissh', 'fssol_t1', 'fssol_t2', 'fssol_t3',
         'nwswav', 'ecwav', 'ecmet'] + [f'e{i:02d}' for i in range(1, 11)]
def _rank(i, l):
    if l.get('id') in CANON: return (0, CANON.index(l['id']), i)
    if l.get('kind') == 'depth' or l.get('id') == 'emodnet': return (2, 0, i)
    return (1, 0, i)   # anything new keeps its place before depth
def normalise_order(pk_path):
    """Put pack.json's layers in the fixed order; True if it changed (the file is then rewritten)."""
    j = load(pk_path)
    if not j or not j.get('layers'): return False
    now = [l.get('id') for l in j['layers']]
    j['layers'] = [l for i, l in sorted(enumerate(j['layers']), key=lambda t: _rank(t[0], t[1]))]
    if [l.get('id') for l in j['layers']] == now: return False
    json.dump(j, open(pk_path, 'w'), separators=(',', ':')); return True
def normalise_all(pub):
    fixed = []
    for a in sorted(os.listdir(pub)):
        p = os.path.join(pub, a, 'pack', 'pack.json')
        if os.path.isfile(p) and normalise_order(p): fixed.append(a)
    if fixed: print('layer order put right (tides nwscur, ibicur, mars first) in:', ', '.join(fixed))
    return fixed

MAIN_TIDE = ('nwscur', 'ibicur', 'glocur')   # an area's FIRST tide layer must be one of these (11 Dec 2026 P0; MARS covers only the Channel Islands)
def check_tides(pub, quiet=False):
    """Stuart 11 Dec 2026 07:58: "the app had to have tide data in all areas at all times". Refuse a publish in which any area has no tide
    layer, a first tide layer that is not a main tidal stream, or a first tide file missing. Returns the faults (empty when all is well)."""
    bad = []
    for a in sorted(os.listdir(pub)):
        p = os.path.join(pub, a, 'pack', 'pack.json'); j = load(p)
        if not j: continue
        tides = [l for l in j.get('layers', []) if l.get('kind') == 'tide']
        if not tides: bad.append(f'{a}: no tide layer'); continue
        t = tides[0]
        if t.get('id') not in MAIN_TIDE: bad.append(f'{a}: first tide layer is {t.get("id")}, not a main tidal stream'); continue
        for v in ('full', 'lite'):
            f = (t.get(v) or {}).get('file')
            if f and not os.path.isfile(os.path.join(pub, a, 'pack', f)): bad.append(f'{a}: {t["id"]} {v} file {f} missing')
    if not quiet:
        for b in bad: print('::error::TIDE CHECK:', b)
        if not bad: print('tide check: every area has a main tidal stream first')
    return bad

def pack_built(pub, page):
    pk = load(os.path.join(pub, page, 'pack', 'pack.json'), {}) or {}; return pk.get('built') or pk.get('t0')

def pre_tide_bad(ix):
    """11 Dec 2026 (TOOLS FIXES 09:50): the tide model in each pre-route key (third item of the key); a set routed on anything but a main
    tidal stream (MARS covers only the Channel Islands) is wrong outside that box and is never published or kept."""
    bad = set()
    for k in (ix.get('files') or {}):
        try: t = json.loads(k)[2]
        except Exception: continue
        if t and t not in MAIN_TIDE: bad.add(t)
    return sorted(bad)

def mark_older(pub, page):
    """Stuart 9 Dec 2026 10:10 ("Keep older pre-routes, marked"): when a page's pack changes, its pre-routes stay until new ones arrive,
    marked: 'older' true and 'pack_built' the pack now published. Their own 'built' (the pack they were routed on) is never changed, so an
    app that matches 'built' to the pack ignores them until it knows the mark (TOOLS)."""
    p = os.path.join(pub, page, 'pre', 'routes.json'); ix = load(p)
    if not ix: return
    if pre_tide_bad(ix):
        shutil.rmtree(os.path.join(pub, page, 'pre')); print(page, 'pre-routes taken off: routed with tide', ', '.join(pre_tide_bad(ix))); return
    b = pack_built(pub, page)
    if ix.get('built') == b: ix.pop('older', None); ix.pop('pack_built', None)
    else:
        try: age = time.time() - float(ix.get('built'))
        except (TypeError, ValueError): age = None
        if age is not None and age > MAX_OLDER_H * 3600:   # Stuart 9 Dec 2026 11:06: older pre-routes no longer shown after 24 hours
            shutil.rmtree(os.path.join(pub, page, 'pre')); print(page, f'older pre-routes taken off ({age / 3600:.0f} h old, limit {MAX_OLDER_H} h)'); return
        ix['older'] = True; ix['pack_built'] = b; print(page, 'pre-routes kept, marked older (routed on', ix.get('built'), ')')
    json.dump(ix, open(p, 'w'))

def drop_pre(pub):
    """11 Dec 2026 (Stuart 15:49): no ready-made routes. Take every page's pre/ folder off the published data, so no phone picks up an old one."""
    gone = []
    for d in sorted(glob.glob(os.path.join(pub, '*', 'pre'))):
        if os.path.isdir(d): shutil.rmtree(d); gone.append(os.path.basename(os.path.dirname(d)))
    if gone: print('ready-made routes switched off: pre/ taken off', ', '.join(gone))
    return gone

def do_family(pub, new, fam):
    models = families.FAMILIES[fam]
    areas = sorted(d for d in os.listdir(new) if os.path.isfile(os.path.join(new, d, 'pack', 'pack.json')))
    use = []
    for a in areas:
        j = load(os.path.join(new, a, 'pack', 'pack.json'), {})
        ids = [l['id'] for l in j.get('layers', []) if l.get('kind') in KINDS]
        if not ids:
            print(f'{a}: no {fam} layer here; the published pack (and its pre-routes) left as it is'); shutil.rmtree(os.path.join(new, a)); continue
        old = load(os.path.join(pub, a, 'pack', 'pack.json'), {}) or {}
        ot = {l['id']: l.get('run_t0') for l in old.get('layers', [])}
        if fam in BY_DATA: same = all(same_files(pub, new, a, l) for l in j.get('layers', []) if l.get('kind') in KINDS)
        else: same = all(ot.get(l['id']) == l.get('run_t0') for l in j.get('layers', []) if l.get('kind') in KINDS)
        if same:
            print(f'{a}: {fam} runs the same as published; the published pack (and its pre-routes) left as it is'); shutil.rmtree(os.path.join(new, a)); continue
        if not os.path.isfile(os.path.join(pub, a, 'pack', 'pack.json')) and not any(l.get('kind') == 'tide' and l.get('id') in MAIN_TIDE for l in j.get('layers', [])):
            # 31 Dec 2026 (NEW AREAS, the Atlantic): an area never published before comes in with its tide or current first. Without this the tide
            # check below refused the WHOLE publish, every race's new winds with it, until Copernicus happened to come round.
            print(f'{a}: a new area, held until its tide or current is published; every other area goes on'); shutil.rmtree(os.path.join(new, a)); continue
        use.append(a); print(f'{a}: new {fam} layers', ', '.join(ids))
        if 'overview' in j and not j['overview']:   # a pack built without ECMWF has overview None, which keep_old_layers would not replace:
            del j['overview']; json.dump(j, open(os.path.join(new, a, 'pack', 'pack.json'), 'w'), separators=(',', ':'))   # the published chart is kept
    reordered = normalise_all(pub)   # 11 Dec 2026: every published pack in the fixed order, whichever family publishes
    reordered = drop_pre(pub) + list(reordered or [])   # 11 Dec 2026 (Stuart 15:49): old pre/ folders off, even when nothing else is new
    if not use and not reordered:   # 10 Dec 2026: nothing new (an hourly MARS try, a run already published): publish nothing, so no pre-routes or copy follow
        print(f'nothing new from {fam}: nothing published'); sys.exit(3)
    if not use:
        st = merge_status(pub, [], None, ()); json.dump(st, open(os.path.join(pub, 'status.json'), 'w'), indent=1)
        print('nothing new from', fam, 'but old pre-routes taken off or the layer order put right: published'); return reordered
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'keep_old_layers.py'), pub, new], env=dict(os.environ, FS_ONLY=','.join(models + (['overview'] if fam == 'ecmwf' else []))))
    if r.returncode: print('keep_old_layers failed: nothing published'); sys.exit(1)
    for a in use:
        if not os.path.isfile(os.path.join(pub, a, 'pack', 'pack.json')):
            print(f'{a}: nothing published here yet; only {fam} layers go in')
        shutil.rmtree(os.path.join(pub, a, 'pack'), ignore_errors=True)
        os.makedirs(os.path.join(pub, a), exist_ok=True); shutil.copytree(os.path.join(new, a, 'pack'), os.path.join(pub, a, 'pack'))
        normalise_order(os.path.join(pub, a, 'pack', 'pack.json'))   # keep_old_layers appends what it carries: back to the fixed order
    parts = sorted(glob.glob(os.path.join(new, 'status-*.json')))
    st = merge_status(pub, parts, fam, models)
    json.dump(st, open(os.path.join(pub, 'status.json'), 'w'), indent=1)
    print('published areas:', ', '.join(use) or 'none')
    return use

def do_pre(pub, pre):
    """Routes built on the pack published now replace a page's pre-routes. Routes built on an older pack than now, but newer than the
    page's published ones, replace them too, marked older (Stuart 9 Dec 2026 10:10); older than the published ones: not used."""
    got = {}
    for d in sorted(glob.glob(os.path.join(pre, 'pre-*', '*', 'pre'))):
        page = os.path.basename(os.path.dirname(d))
        ix = load(os.path.join(d, 'routes.json'))
        if not ix: print('skipped', d); continue
        if pre_tide_bad(ix): print('not used (routed with tide', ', '.join(pre_tide_bad(ix)) + '):', d); continue
        g = got.setdefault(page, {}).setdefault(ix.get('built'), {'built': ix.get('built'), 'at': ix.get('at'), 'files': {}, 'logs': []})
        for k, f in (ix.get('files') or {}).items():
            if os.path.isfile(os.path.join(d, f)): g['files'][k] = (d, f)
        g['logs'] += glob.glob(os.path.join(d, 'log-*.json'))
    num = lambda x: float(x) if isinstance(x, (int, float)) or str(x).replace('.', '', 1).isdigit() else 0.0
    for page in sorted(os.listdir(pub)):
        if not os.path.isfile(os.path.join(pub, page, 'pack', 'pack.json')): continue
        pdir = os.path.join(pub, page, 'pre'); now_b = pack_built(pub, page)
        cand = [g for g in (got.get(page) or {}).values() if g['files']]
        g = next((x for x in cand if x['built'] == now_b), None) or max(cand, key=lambda x: num(x['built']), default=None)
        old = load(os.path.join(pdir, 'routes.json'), {}) or {}
        if g and (g['built'] == now_b or num(g['built']) > num(old.get('built'))):
            shutil.rmtree(pdir, ignore_errors=True); os.makedirs(pdir)
            for k, (d, f) in g['files'].items(): shutil.copy(os.path.join(d, f), os.path.join(pdir, f))
            for l in g['logs']: shutil.copy(l, os.path.join(pdir, os.path.basename(l)))
            json.dump({'built': g['built'], 'at': g['at'], 'files': {k: f for k, (d, f) in g['files'].items()}}, open(os.path.join(pdir, 'routes.json'), 'w'))
            print(page, len(g['files']), 'start times', '' if g['built'] == now_b else '(routed on an older pack: marked older)')
        elif g: print(page, 'routes made on a pack older than the published pre-routes: not used')
        if os.path.isdir(pdir): mark_older(pub, page)
    st = load(os.path.join(pub, 'status.json'), {}) or {}
    t = time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime()); st['preroutes'] = t; st['built'] = t   # 'built' moves on so a copy into Race takes them
    try: st['area_runs'] = area_runs_from_packs(pub)
    except Exception as e: print('area runs not read from the packs:', e)
    st['ages'] = compute_ages(st)
    json.dump(st, open(os.path.join(pub, 'status.json'), 'w'), indent=1)
    return sorted(got)

def stale_pages(pub, pages):
    """Pages whose published pre-routes are missing or were built on another pack: the pre-route run makes only these."""
    out = []
    for p in pages:
        pk = load(os.path.join(pub, p, 'pack', 'pack.json'), {}) or {}; ix = load(os.path.join(pub, p, 'pre', 'routes.json'), {}) or {}
        if pk and ix.get('built') != (pk.get('built') or pk.get('t0')): out.append(p)
    return out

if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'pre': sys.exit('ready-made routes are switched off (Stuart 11 Dec 2026 15:49): pre-routes not published')
    if mode in ('family', 'pre'):
        before = set(check_tides(sys.argv[2], quiet=True))   # the tide faults already published, if any
        if mode == 'family': do_family(sys.argv[2], sys.argv[3], sys.argv[4])
        else: do_pre(sys.argv[2], sys.argv[3])
        after = check_tides(sys.argv[2])
        new = [b for b in after if b not in before]
        # Refuse only a publish that makes the tide WORSE than what is published: a tide model that has failed for days must not stop
        # every other family's forecasts (11 Dec 2026); a fault already published is reported every time (red fresh check) instead.
        if new: print('::error::publish REFUSED (it would make the tide worse): the last good forecasts stay published'); sys.exit(1)
        if after: print('::warning::tide faults already published, not made worse by this publish:', '; '.join(after))
    elif mode == 'tidecheck': sys.exit(1 if check_tides(sys.argv[2]) else 0)
    elif mode == 'stale': print(' '.join(stale_pages(sys.argv[2], sys.argv[3:])))
    else: sys.exit('mode: family, pre or stale')
