# January average wind for the RORC Transatlantic (atlantic-area): the wind a route uses past the end of the forecasts.
# 1 Jan 2027: NEW AREAS' step 2 (Stuart 12:17 "2. Yes"). Built once, on branch climwind; no app reads it yet.
# Source: ERA5 (Copernicus Climate Change Service, ECMWF) as the WeatherBench 2 day-of-year climatology 1990 to 2019,
# 0.25 degree, 6-hourly, smoothed by a running window (gs://weatherbench2/datasets/era5-hourly-climatology/1990-2019_6h_1440x721.zarr).
# Out: static/atlantic-area/climwind-jan.wasm and climwind-jan.json (format in the json's "note" and MAILBOX-NEW-AREAS).
import gzip, json, os, sys
import numpy as np, xarray as xr
SRC = 'gs://weatherbench2/datasets/era5-hourly-climatology/1990-2019_6h_1440x721.zarr'
S, N, W, E = 6.0, 42.0, -64.0, -10.0          # config/atlantic-course.json region
STEP = 0.5                                     # degree; about 30 nm, enough for a monthly average
D0, D1 = 1, 59                                 # day of year 1 Jan to 28 Feb: a slow boat still finishing in February
OUT = sys.argv[1] if len(sys.argv) > 1 else 'static/atlantic-area'
ds = xr.open_zarr(SRC, storage_options=dict(token='anon'))
print('variables:', list(ds.data_vars)[:40], flush=True)
lon = ds['longitude'].values; lat = ds['latitude'].values
want_lon = np.arange(W, E + 1e-6, STEP); want_lat = np.arange(S, N + 1e-6, STEP)
sub = ds.sel(dayofyear=slice(D0, D1)).sel(longitude=(want_lon % 360), latitude=want_lat, method='nearest')
u6 = sub['10m_u_component_of_wind'].load(); v6 = sub['10m_v_component_of_wind'].load()
dims = ('dayofyear', 'hour', 'latitude', 'longitude')
u6, v6 = u6.transpose(*dims).values.astype('f8'), v6.transpose(*dims).values.astype('f8')
u, v = u6.mean(1), v6.mean(1)                  # daily mean vector
if '10m_wind_speed' in sub:
    s6 = sub['10m_wind_speed'].load().transpose(*dims).values.astype('f8'); spd = s6.mean(1); how = 'mean speed from 10m_wind_speed'
else:
    spd = np.hypot(u6, v6).mean(1); how = 'mean speed of the four 6-hourly climate winds (no 10m_wind_speed in the source)'
vec = np.hypot(u, v); steady = np.where(spd > 0.1, np.clip(vec / np.maximum(spd, 1e-6), 0, 1), 0)
k = np.where(vec > 1e-6, spd / np.maximum(vec, 1e-6), 0); u, v = u * k, v * k   # direction of the mean wind, strength of the mean speed
days = np.arange(D0, D1 + 1); hours = [float((d - 1) * 24 + 12) for d in days]
buf = bytearray(); idx = {}
for name, a, sc in (('u', u, 0.01), ('v', v, 0.01), ('st', steady, 0.001)):
    q = np.clip(np.rint(np.nan_to_num(a, nan=-32768 * sc) / sc), -32768, 32767).astype('<i2')
    idx[name] = dict(off=len(buf), n=int(q.size), scale=sc); buf.extend(q.tobytes())
ny, nx = len(want_lat), len(want_lon)
os.makedirs(OUT, exist_ok=True); open(f'{OUT}/climwind-jan.wasm', 'wb').write(bytes(buf))
meta = dict(kind='climate', id='climwind', name='January average wind (ERA5 1990 to 2019)',
            note='A guide only, for the part of a route past the end of every forecast. Daily average at 0.5 degrees for 1 Jan to 28 Feb: '
                 'direction of the average wind, strength of the average wind speed (' + how + '); st = steadiness, 0 to 1 '
                 '(1: always from that direction). Hours are counted from 1 January 00:00 UTC of the race year, one value per day at 12:00 UTC. '
                 'Laid out like a forecast wind layer: int16, u then v then st, each plane row by row from lat0 northward, west to east, every row full.',
            credit='Contains modified Copernicus Climate Change Service information (ERA5, 1990 to 2019), via WeatherBench 2 (Google Research).',
            file='climwind-jan.wasm', bytes=len(buf), gz=len(gzip.compress(bytes(buf), 6)), lat0=float(want_lat[0]), dlat=STEP, ny=ny,
            lon0=float(want_lon[0]), dlon=STEP, nx=nx, clock='jan1', hours=hours, rows=[[0, nx - 1, y * nx] for y in range(ny)], plane=ny * nx,
            step_h=24.0, **idx)
json.dump(meta, open(f'{OUT}/climwind-jan.json', 'w'), indent=1)
# a few numbers to read back against the forecast (start, mid ocean, finish) on 10, 17 and 24 Jan
for nm, la_, lo_ in (('start off Lanzarote', 29.0, -13.6), ('mid ocean', 20.0, -40.0), ('east of Antigua', 17.1, -61.0)):
    y, x = int(round((la_ - S) / STEP)), int(round((lo_ - W) / STEP))
    for d in (10, 17, 24):
        i = d - D0; uu, vv = u[i, y, x], v[i, y, x]
        print(f'{nm} {d} Jan: {np.hypot(uu, vv) * 1.943844:.1f} kn from {(np.degrees(np.arctan2(-uu, -vv)) % 360):03.0f}, steadiness {steady[i, y, x]:.2f}')
print('file', meta['bytes'], 'bytes, gz', meta['gz'])
