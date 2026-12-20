"""Race forecasts: decide whether this run collects (G1, Stuart 29 Nov 2026 13:37 "A Build it now", 13:45 "A New public forecast repo";
13:33 "try to ensure they are as fresh as possible"). The same rules as Route's forecast clock and new-run watcher
(firstshift-route cloudflare/forecast-clock/worker.js), run on GitHub's own clock every 15 minutes:
  - a run started by hand always collects (a run started by the Cloudflare clock, input clock, follows the rules below);
  - nothing if this repository published in the last 20 minutes;
  - the planned collections, in the 30 minutes after 01:45, 04:45, 07:45, 13:45 and 19:45 UTC, unless already published since then;
  - otherwise, when GFS, ECMWF, AIFS, ICON-EU or AROME has a run newer than the one published whose late file is out (complete enough).
Prints the reason and writes run=1 or run=0 to $GITHUB_OUTPUT."""
import json, os, sys, time, urllib.request
REPO = 'stuartgreenfield/firstshift-race-forecasts'
def head(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, method='HEAD', headers={'User-Agent': 'FirstShift-Race-forecasts'}), timeout=15) as r: return r.status == 200
    except Exception: return False
def cyc(hours_ago, step=6):
    t = time.time() - hours_ago * 3600; t -= t % (step * 3600); return time.strftime('%Y%m%d', time.gmtime(t)), time.strftime('%H', time.gmtime(t))
def iso(d, r): return f'{d[:4]}-{d[4:6]}-{d[6:]}T{r}:00:00Z'
ecs = lambda r: 'oper' if r in ('00', '12') else 'scda'
LAST = {
  'gfs': lambda d, r: f'https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{d}/{r}/atmos/gfs.t{r}z.pgrb2.0p25.f120.idx',
  'ecmwf': lambda d, r: f'https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com/{d}/{r}z/ifs/0p25/{ecs(r)}/{d}{r}0000-90h-{ecs(r)}-fc.index',
  'aifs': lambda d, r: f'https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com/{d}/{r}z/aifs-single/0p25/oper/{d}{r}0000-90h-oper-fc.index',
  'icon': lambda d, r: f'https://opendata.dwd.de/weather/nwp/v1/m/icon-eu/p/U_10M/r/{d[:4]}-{d[4:6]}-{d[6:]}T{r}%3A00/s/PT078H00M.grib2',   # DWD's new address since 3 Dec 2026 (F1 A)
  'arome': lambda d, r: f'https://meteofrance-pnt.s3.rbx.io.cloud.ovh.net/pnt/{iso(d, r)}/arome/001/SP1/arome__001__SP1__48H__{iso(d, r)}.grib2',
}
def mo_vt(d, r, h): return time.strftime('%Y%m%dT%H00Z', time.gmtime(time.mktime(time.strptime(d + r, '%Y%m%d%H')) - time.timezone + h * 3600))
MO = 'https://met-office-atmospheric-model-data.s3-eu-west-2.amazonaws.com'
# 8 Dec 2026 (Stuart 14:21 "as fast as we possibly can"): UKV and the Met Office global model watched too; they waited for the planned collections
LAST['ukv'] = lambda d, r: f'{MO}/uk-deterministic-2km/{d}T{r}00Z/{mo_vt(d, r, 54)}-PT0054H00M-wind_speed_at_10m.nc'
LAST['mog'] = lambda d, r: f'{MO}/global-deterministic-10km/{d}T{r}00Z/{mo_vt(d, r, 54)}-PT0054H00M-wind_speed_at_10m.nc'
CM = 'https://s3.waw3-1.cloudferro.com'   # the same stores fetch.py reads (SOURCES, GLOCUR)
CMEMS = {
  'nwscur': f'{CM}/mdl-arco-time-041/arco/NWSHELF_ANALYSISFORECAST_PHY_004_013/cmems_mod_nws_phy-cur_anfc_1.5km-2D_PT1H-i_202511/timeChunked.zarr',
  'ibicur': f'{CM}/mdl-arco-time-032/arco/IBI_ANALYSISFORECAST_PHY_005_001/cmems_mod_ibi_phy_anfc_0.027deg-2D_PT1H-m_202411/timeChunked.zarr',
  'nwswav': f'{CM}/mdl-arco-time-041/arco/NWSHELF_ANALYSISFORECAST_WAV_004_014/cmems_mod_nws_wav_anfc_1.5km_PT1H-i_202511/timeChunked.zarr',
  'glocur': f'{CM}/mdl-arco-geo-015/arco/GLOBAL_ANALYSISFORECAST_PHY_001_024/cmems_mod_glo_phy_anfc_merged-uv_PT1H-i_202211/geoChunked.zarr',
}
PLANNED = [(1, 45), (4, 45), (7, 45), (13, 45), (19, 45)]
def decide(event, status, now=None):
    now = now or time.time()
    if event != 'schedule': return True, 'started by hand (' + event + ')'
    if not status: return True, 'nothing published yet'
    built = time.mktime(time.strptime(status['built'], '%Y-%m-%dT%H:%MZ')) - time.timezone
    if now - built < 20 * 60: return False, f'published {int((now - built) / 60)} min ago'
    g = time.gmtime(now); day0 = now - (g.tm_hour * 3600 + g.tm_min * 60 + g.tm_sec)
    for h, m in PLANNED:
        p = day0 + h * 3600 + m * 60
        if 0 <= now - p < 30 * 60 and built < p: return True, f'planned collection {h:02d}:{m:02d} UTC'
    have = {k: str(v.get('run')) for k, v in (status.get('received') or {}).items() if isinstance(v, dict)}
    newer = []
    for src, u in LAST.items():
        st = 3 if src in ('arome', 'ukv') else 6   # 8 Dec 2026: AROME and UKV every 3 hours
        for k in range(4 * 6 // st):
            d, r = cyc(k * st, st); run = d + r
            if have.get(src) and run <= have[src]: break
            uu = u(d, r)
            if head(uu) or (src == 'gfs' and head(uu.replace('https://noaa-gfs-bdp-pds.s3.amazonaws.com', 'https://nomads.ncep.noaa.gov/pub/data/nccf/com/gfs/prod'))): newer.append(f'{src} {run} (published {have.get(src, "none")})'); break
    # 8 Dec 2026 (Stuart 14:21 "as fast as we possibly can"): Copernicus seas and currents are rolling stores updated about once a day; a
    # store changed since our last collection of it (its .zmetadata Last-Modified) starts a collection instead of waiting for a planned one
    recv = {k: v for k, v in (status.get('received') or {}).items() if isinstance(v, dict)}
    for src, u in CMEMS.items():
        try:
            with urllib.request.urlopen(urllib.request.Request(u + '/.zmetadata', method='HEAD', headers={'User-Agent': 'FirstShift-Race-forecasts'}), timeout=15) as r:
                lm = r.headers.get('Last-Modified')
            t = time.mktime(time.strptime(lm, '%a, %d %b %Y %H:%M:%S GMT')) - time.timezone if lm else None
            at = recv.get(src, {}).get('at')
            if t and at and t > at + 300: newer.append(f'{src} updated {lm[5:22]} (collected {time.strftime("%d %b %H:%M", time.gmtime(at))})')
        except Exception as e: print('copernicus check', src, str(e)[:80])
    try:   # 8 Dec 2026 (FORECASTS window): AROME and ARPEGE runs on Meteo-France's API count as out too (mf_api.py; needs the secret)
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts')); import mf_api
        if mf_api.available():
            for m, need in (('arome', 48), ('arpege', 102)):
                rr = [x['run'] for x in mf_api.runs(m) if x.get('last_h', 0) >= need]
                if rr and (not have.get(m) or rr[0] > have[m]) and not any(n.startswith(m + ' ') for n in newer): newer.append(f'{m} {rr[0]} on the API (published {have.get(m, "none")})')
    except Exception as e: print('mf api check failed:', str(e)[:160])
    if newer: return True, 'newer runs out: ' + ', '.join(newer)
    return False, 'nothing newer than published (' + ', '.join(f'{k} {have.get(k, "none")}' for k in LAST) + ')'
# Stage 2 (Stuart 9 Dec 2026 09:44, FORECAST-STAGE2-PLAN-2026-12-09.md): the same tests for ONE model family, against the status of the
# branch that family publishes to. decide() above is unchanged: the old job keeps using it until the switch.
def _family_last(fam, models, status):
    """When this family last published (stage 2 status 'families'), else the newest 'at' of its models."""
    f = (status.get('families') or {}).get(fam) or {}
    if f.get('published'): return float(f['published'])
    ats = [float(v.get('at') or 0) for k, v in (status.get('received') or {}).items() if k in models and isinstance(v, dict)]
    return max(ats) if ats else 0.0
REGIONAL = {'ukv', 'ukvl', 'ukvh', 'icon', 'arome', 'arpege', 'nwscur', 'ibicur', 'nwsssh', 'ibissh', 'fssolc', 'nwswav', 'mars', 'shom'}   # as build.py
def area_needs():
    """{area: (hours of forecast it needs, in European waters)}, as build.py works them out; areas switched off left out."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); out = {}
    try: onoff = json.load(open(os.path.join(root, 'config', 'areas.json')))
    except Exception: onoff = {}
    for a in sorted(os.listdir(os.path.join(root, 'static'))):
        try: st = json.load(open(os.path.join(root, 'static', a, 'static.json')))
        except Exception: continue
        if onoff.get(a) == 'off': continue
        b = st['box']; out[a] = (int(st['course'].get('hours', 48)) + 6, b['s'] > 30 and b['w'] > -40 and b['e'] < 45)
    return out
def decide_family(fam, models, status, now=None, tried=None):
    now = now or time.time()
    if not status: return True, 'nothing published yet'
    last = _family_last(fam, models, status)
    if last and now - last < 10 * 60: return False, f'{fam} published {int((now - last) / 60)} min ago'
    if tried and now - tried < 10 * 60: return False, f'{fam} started {int((now - tried) / 60)} min ago'   # a try that found nothing new publishes nothing (10 Dec)
    have = {k: str(v.get('run')) for k, v in (status.get('received') or {}).items() if isinstance(v, dict)}
    # Stuart 10 Dec 2026 05:51 ("Yes"): MARS cannot be asked whether a run has landed, so once its next run is due (6 h after its run time)
    # and not yet published, the MARS family is tried every hour until it is in (about 3 minutes; the packer publishes only a new run).
    # 'tried' is when the dispatcher last started this family.
    # 10 Dec 2026: the Copernicus store check never fired in a day of running (only the planned times did), while the old job takes Copernicus
    # every hour. So Copernicus is tried every hour too; the packer publishes only if its data changed.
    # 20 Dec 2026 (research option 7, Stuart 20:56 "Ok agree get this done"): the Copernicus forecasts change once a day (NW Shelf and IBI
    # "Daily, 12:00 UTC", arriving here about 19:30 UTC), but the hourly try ran the family 32 times in 24 h (19 to 20 Dec), each with an
    # area job per area, mostly only to move the pack window. Every 6 hours keeps the window fresh (36 h of past tide are kept) and the
    # store check and planned times below still catch the new run the same evening.
    if fam == 'copernicus' and (not tried or now - tried >= 6 * 3600 - 5 * 60):
        return True, 'copernicus 6-hourly try (publishes only if the data changed)'
    if fam == 'mars':
        due = time.strftime('%Y%m%d%H', time.gmtime((now - 6 * 3600) // 21600 * 21600))
        if have.get('mars', '') < due and (not tried or now - tried >= 55 * 60):
            return True, f'mars {due} due (published {have.get("mars", "none")}): hourly try'
    g = time.gmtime(now); day0 = now - (g.tm_hour * 3600 + g.tm_min * 60 + g.tm_sec)
    # planned times as a safety net: always for MARS and Copernicus (MARS has no landed check); for the others only when the family has not
    # published for 5 hours, so a planned time does not start seven collections that find nothing new
    for h, m in PLANNED:
        p = day0 + h * 3600 + m * 60
        if 0 <= now - p < 30 * 60 and max(last, tried or 0) < p and (fam in ('mars', 'copernicus') or now - last > 5 * 3600):
            return True, f'planned collection {h:02d}:{m:02d} UTC (safety net)'
    newer = []
    # 9 Dec 2026: by each area's own forecast length (a short race needs GFS to 54 h, a long one to 240 h), with the run each area last
    # published ('area_runs', written by the packer), so a run complete only for the short races does not restart the family every
    # 10 minutes for the long ones. Where the server cannot be asked, the old test below (the late file of LAST) is used.
    asked = set()
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts')); import landed
        need = area_needs()
        ar = status.get('area_runs') or {}
        for src in [m for m in models if m in LAST]:
            groups = {}
            for area, (hrs, europe) in need.items():
                if src in REGIONAL and not europe: continue
                run = str((ar.get(area) or {}).get(src) or have.get(src) or '')
                groups.setdefault(hrs, []).append(run)
            for hrs, runs in sorted(groups.items()):
                skip = (lambda c: c[-2:] in ('06', '18')) if (src == 'ens' and hrs > 100) else (lambda c: False)
                got = landed.newest(src, hrs, skip=skip)
                if got is None: continue
                asked.add(src)
                if got and got[0] > min(runs): newer.append(f'{src} {got[0]} to {hrs} h (published {min(runs) or "none"})'); break
    except Exception as e: print('per-area landed check failed:', str(e)[:160]); asked = set()
    for src, u in LAST.items():
        if src not in models or src in asked: continue
        st = 3 if src in ('arome', 'ukv') else 6
        for k in range(4 * 6 // st):
            d, r = cyc(k * st, st); run = d + r
            if have.get(src) and run <= have[src]: break
            uu = u(d, r)
            if head(uu) or (src == 'gfs' and head(uu.replace('https://noaa-gfs-bdp-pds.s3.amazonaws.com', 'https://nomads.ncep.noaa.gov/pub/data/nccf/com/gfs/prod'))): newer.append(f'{src} {run} (published {have.get(src, "none")})'); break
    recv = {k: v for k, v in (status.get('received') or {}).items() if isinstance(v, dict)}
    for src, u in CMEMS.items():
        if src not in models: continue
        try:
            with urllib.request.urlopen(urllib.request.Request(u + '/.zmetadata', method='HEAD', headers={'User-Agent': 'FirstShift-Race-forecasts'}), timeout=15) as r:
                lm = r.headers.get('Last-Modified')
            t = time.mktime(time.strptime(lm, '%a, %d %b %Y %H:%M:%S GMT')) - time.timezone if lm else None
            at = recv.get(src, {}).get('at')
            if t and at and t > at + 300: newer.append(f'{src} updated {lm[5:22]} (collected {time.strftime("%d %b %H:%M", time.gmtime(at))})')
        except Exception as e: print('copernicus check', src, str(e)[:80])
    if 'arome' in models or 'arpege' in models:
        try:
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts')); import mf_api
            if mf_api.available():
                for m, need in (('arome', 48), ('arpege', 102)):
                    rr = [x['run'] for x in mf_api.runs(m) if x.get('last_h', 0) >= need]
                    if rr and (not have.get(m) or rr[0] > have[m]) and not any(n.startswith(m + ' ') for n in newer): newer.append(f'{m} {rr[0]} on the API (published {have.get(m, "none")})')
        except Exception as e: print('mf api check failed:', str(e)[:160])
    if newer: return True, 'newer runs out: ' + ', '.join(newer)
    return False, 'nothing newer (' + ', '.join(f'{k} {have.get(k, "none")}' for k in models if k in have) + ')'

if __name__ == '__main__':
    try:
        with urllib.request.urlopen(f'https://raw.githubusercontent.com/{REPO}/site/status.json?t={int(time.time())}', timeout=20) as r: st = json.load(r)
    except Exception as e: st = None; print('no published status:', e)
    ev = os.environ.get('GITHUB_EVENT_NAME', 'workflow_dispatch')
    if os.environ.get('CLOCK'): ev = 'schedule'   # started by the Cloudflare clock (A plus, 30 Nov): the same rules as GitHub's own schedule
    run, why = decide(ev, st)
    print(('COLLECT: ' if run else 'skip: ') + why)
    if os.environ.get('GITHUB_OUTPUT'): open(os.environ['GITHUB_OUTPUT'], 'a').write(f'run={1 if run else 0}\n')
