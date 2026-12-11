"""Read-only probe (FORECASTS, 11 Dec 2026, Stuart 09:59): area, grid, time step and forecast length of Ifremer's MARS2D models by name."""
import time, numpy as np, netCDF4
NAMES = ['MARC-MANW250-L1_MARS2D-FOR_FULL_TIME_SERIE', 'MARC-MANE250-L1_MARS2D-FOR_FULL_TIME_SERIE', 'MARC-FINIS250-L1_MARS2D-FOR_FULL_TIME_SERIE',
         'MARC-SUDBZH250-L1_MARS2D-FOR_FULL_TIME_SERIE', 'MARC-AQUI250-L1_MARS2D-FOR_FULL_TIME_SERIE', 'MARC-MANGA700-L1_MARS2D-FOR_FULL_TIME_SERIE',
         'MARC-ATLNE2000-L1_MARS2D-FOR_FULL_TIME_SERIE']
for p in NAMES:
    for attempt in range(4):
        try:
            ds = netCDF4.Dataset('https://tds1.ifremer.fr/thredds/dodsC/' + p)
            la = np.asarray(ds.variables['latitude'][:]); lo = np.asarray(ds.variables['longitude'][:])
            tv = ds.variables['time']; n = tv.shape[0]
            t = netCDF4.num2date(tv[[n - 2, n - 1]], tv.units, only_use_cftime_datetimes=False)
            la1 = la[:, 0] if la.ndim == 2 else la; lo1 = lo[0, :] if lo.ndim == 2 else lo
            dla = float(np.nanmedian(np.diff(la1))); dlo = float(np.nanmedian(np.diff(lo1)))
            mid = float(np.nanmean(la1))
            print(f'{p}\n   lat {np.nanmin(la):.3f} to {np.nanmax(la):.3f}, lon {np.nanmin(lo):.3f} to {np.nanmax(lo):.3f}; grid {la.shape};'
                  f' spacing {dla*111200:.0f} m north-south, {dlo*111200*np.cos(np.radians(mid)):.0f} m east-west;'
                  f' last time {t[-1]}, step {(t[-1]-t[-2]).total_seconds()/60:.0f} min', flush=True)
            ds.close(); break
        except Exception as e:
            if attempt == 3: print(p, 'NOT READ after 4 tries:', str(e)[:100], flush=True)
            else: time.sleep(20)
