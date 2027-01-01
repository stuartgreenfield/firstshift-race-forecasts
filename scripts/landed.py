"""F1 (Stuart 25 Nov 2026 15:30, forecast freshness review): choose each model's run by checking that it has landed, not by a fixed wait.
For each model, the file of the last forecast hour the areas need is asked for (HTTP HEAD) on the same servers fetch.py reads; the newest
run whose last file is there is complete enough to build. Models with no check keep the old fixed wait (build.py LAG).
newest(src, need_h) -> runs (YYYYMMDDHH, newest first) that have landed, or None when this model has no check."""
import time, urllib.request
from concurrent.futures import ThreadPoolExecutor

ECMWF_S3 = 'https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com'
MO = 'https://met-office-atmospheric-model-data.s3-eu-west-2.amazonaws.com'

def _up3(h): return int(-(-h // 3) * 3)
def _up6(h): return int(-(-h // 6) * 6)
def _ec(h, r):   # ECMWF steps: hourly to 90, 3-hourly to 144, 6-hourly beyond; 06Z and 18Z end at 144
    h = min(h, 144 if r in ('06', '18') else (360 if h > 246 else 240))   # 31 Dec 2026: an area that asks for more than ten days (the Atlantic, 366 h) waits for the last hour, 360; the others as before
    return h if h <= 90 else (_up3(h) if h <= 144 else _up6(h))
def _iso(d, r): return f'{d[:4]}-{d[4:6]}-{d[6:]}T{r}:00:00Z'

def url(src, d, r, need):
    if src == 'gfs':
        h = min(need, 360 if need > 246 else 240); h = h if h <= 120 else _up3(h)
        return f'https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{d}/{r}/atmos/gfs.t{r}z.pgrb2.0p25.f{h:03d}.idx'
    if src in ('ecmwf', 'ecmet'):
        return f'{ECMWF_S3}/{d}/{r}z/ifs/0p25/oper/{d}{r}0000-{_ec(need, r)}h-oper-fc.index'
    if src == 'ecwav':
        return f'{ECMWF_S3}/{d}/{r}z/ifs/0p25/wave/{d}{r}0000-{_ec(need, r)}h-wave-fc.index'
    if src == 'aifs':
        return f'{ECMWF_S3}/{d}/{r}z/aifs-single/0p25/oper/{d}{r}0000-{_up6(min(need, 360 if need > 246 else 240))}h-oper-fc.index'
    if src == 'icon':
        h = min(need, 120); h = h if h <= 78 else _up3(h)
        return f'https://opendata.dwd.de/weather/nwp/v1/m/icon-eu/p/U_10M/r/{d[:4]}-{d[4:6]}-{d[6:]}T{r}%3A00/s/PT{h:03d}H00M.grib2'   # DWD's new address since 3 Dec 2026 (F1 A)
    if src == 'arome':   # the last package of the 0.01 deg run
        return f'https://meteofrance-pnt.s3.rbx.io.cloud.ovh.net/pnt/{_iso(d, r)}/arome/001/SP1/arome__001__SP1__48H__{_iso(d, r)}.grib2'
    if src == 'mog':   # 8 Dec 2026: Met Office global 10 km, watched too (it landed about 5.5 h after its run, we took it at about 7.8 h)
        h = min(need, 54); vt = time.strftime('%Y%m%dT%H00Z', time.gmtime(time.mktime(time.strptime(d + r, '%Y%m%d%H')) - time.timezone + h * 3600))
        return f'{MO}/global-deterministic-10km/{d}T{r}00Z/{vt}-PT{h:04d}H00M-wind_speed_at_10m.nc'
    if src in ('ukv', 'ukvl', 'ukvh'):
        h = min(need, {'ukv': 54, 'ukvl': 120, 'ukvh': 12}[src]); h = h if h <= 54 else -(-h // 3) * 3; vt = time.strftime('%Y%m%dT%H00Z', time.gmtime(time.mktime(time.strptime(d + r, '%Y%m%d%H')) - time.timezone + h * 3600))
        return f'{MO}/uk-deterministic-2km/{d}T{r}00Z/{vt}-PT{h:04d}H00M-wind_speed_at_10m.nc'
    return None

def _there(u):
    if u.startswith('https://noaa-gfs-bdp-pds.s3.amazonaws.com'):   # 8 Dec 2026: GFS counts as landed on Amazon or on NOAA's own server
        a = _there1(u)
        return True if a else (_there1('https://nomads.ncep.noaa.gov/pub/data/nccf/com/gfs/prod' + u[len('https://noaa-gfs-bdp-pds.s3.amazonaws.com'):]) or a)
    return _there1(u)
def _there1(u):
    for _ in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, method='HEAD', headers={'User-Agent': 'FirstShift-forecast'}), timeout=12) as r: return r.status == 200
        except urllib.error.HTTPError as e:
            if e.code in (403, 404): return False
        except Exception: pass
    return None   # could not tell

STEP = {'arome': 3, 'ukv': 3, 'ukvh': 1, 'ukvl': 12}   # 8 Dec 2026: UKV to 54 h every 3 hours; UKV hourly to 12 h; UKV long 03Z and 15Z only (OFFSET)
OFFSET = {'ukvl': 3}   # 8 Dec 2026 (Stuart 14:21 "every 3 hours"): AROME runs every 3 hours (00, 03, ... 21Z), each to 51 h; the others every 6
def recent(n=6, now=None, step=6, offset=0):
    t = (now or time.time()) - 3600 - offset * 3600; t -= t % (step * 3600); t += offset * 3600   # no run is out within an hour of its run time
    return [time.strftime('%Y%m%d%H', time.gmtime(t - step * 3600 * i)) for i in range(n)]

def _api(src, need_h):
    """8 Dec 2026 (FORECASTS window): AROME and ARPEGE runs that Meteo-France's API holds (mf_api.py, listed by the shared job)."""
    if src not in ('arome', 'arpege'): return []
    try:
        import mf_api; return mf_api.landed(src, min(need_h, 48 if src == 'arome' else 102))
    except Exception: return []

def newest(src, need_h, n=6, skip=lambda c: False):
    api = _api(src, need_h)
    if url(src, '20260101', '00', need_h) is None: return sorted(set(api), reverse=True) or None
    st = STEP.get(src, 6); runs = [c for c in recent(max(2, n * 6 // st), step=st, offset=OFFSET.get(src, 0)) if not skip(c)]
    with ThreadPoolExecutor(len(runs) or 1) as ex: got = list(ex.map(lambda c: _there(url(src, c[:8], c[8:], need_h)), runs))
    if all(g is None for g in got) and not api: return None   # the server could not be asked: fall back to the fixed wait
    return sorted({c for c, g in zip(runs, got) if g} | {c for c in api if c in runs or not runs}, reverse=True)

if __name__ == '__main__':
    import sys
    need = int(sys.argv[1]) if len(sys.argv) > 1 else 54
    for s in ('ukv', 'gfs', 'ecmwf', 'ecwav', 'aifs', 'icon', 'arome'): print(s, newest(s, need))
