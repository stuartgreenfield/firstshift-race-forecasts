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
    try:   # 8 Dec 2026 (FORECASTS window): AROME and ARPEGE runs on Meteo-France's API count as out too (mf_api.py; needs the secret)
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts')); import mf_api
        if mf_api.available():
            for m, need in (('arome', 48), ('arpege', 102)):
                rr = [x['run'] for x in mf_api.runs(m) if x.get('last_h', 0) >= need]
                if rr and (not have.get(m) or rr[0] > have[m]) and not any(n.startswith(m + ' ') for n in newer): newer.append(f'{m} {rr[0]} on the API (published {have.get(m, "none")})')
    except Exception as e: print('mf api check failed:', str(e)[:160])
    if newer: return True, 'newer runs out: ' + ', '.join(newer)
    return False, 'nothing newer than published (' + ', '.join(f'{k} {have.get(k, "none")}' for k in LAST) + ')'
if __name__ == '__main__':
    try:
        with urllib.request.urlopen(f'https://raw.githubusercontent.com/{REPO}/site/status.json?t={int(time.time())}', timeout=20) as r: st = json.load(r)
    except Exception as e: st = None; print('no published status:', e)
    ev = os.environ.get('GITHUB_EVENT_NAME', 'workflow_dispatch')
    if os.environ.get('CLOCK'): ev = 'schedule'   # started by the Cloudflare clock (A plus, 30 Nov): the same rules as GitHub's own schedule
    run, why = decide(ev, st)
    print(('COLLECT: ' if run else 'skip: ') + why)
    if os.environ.get('GITHUB_OUTPUT'): open(os.environ['GITHUB_OUTPUT'], 'a').write(f'run={1 if run else 0}\n')
