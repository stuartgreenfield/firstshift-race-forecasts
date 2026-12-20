"""Probe free tide gauge sources from a runner (FORECASTS, 20 Dec 2026, Stuart 20:09 "Yes" to measured gauge data)."""
import urllib.request, re, gzip, io
H = {'User-Agent': 'FirstShift-tide-research'}
def get(u, n=None):
    r = urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=300); b = r.read() if n is None else r.read(n)
    return r.status, r.headers.get('Content-Type'), r.headers.get('Content-Length'), b
for u in ['https://environment.data.gov.uk/flood-monitoring/archive',
          'https://environment.data.gov.uk/flood-monitoring/archive/readings-2025-12-01.csv',
          'https://environment.data.gov.uk/flood-monitoring/archive/readings-full-2025-12-01.csv',
          'https://environment.data.gov.uk/flood-monitoring/id/stations/E71839',
          'https://environment.data.gov.uk/hydrology/id/stations?observedProperty=waterLevel&search=Portsmouth',
          'https://www.bodc.ac.uk/data/hosted_data_systems/sea_level/uk_tide_gauge_network/processed/',
          'https://coastalmonitoring.org/realtimedata/?chart=79&tab=tides&disp_option=',
          'https://uhslc.soest.hawaii.edu/data/?fd']:
    try:
        s, ct, cl, b = get(u, 400000)
        t = b.decode('utf8', 'replace')
        print('==', u, s, ct, cl, len(b))
        if 'archive' in u and u.endswith('archive'):
            names = re.findall(r'readings[-a-z]*-\d{4}-\d{2}-\d{2}\.csv[.gz]*', t); print(' files', len(names), names[:3], names[-3:])
        elif u.endswith('.csv'):
            lines = t.splitlines(); print(' first lines', lines[:3]); print(' portsmouth', [l for l in lines if 'E71839' in l][:3])
        else:
            print(' ', re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', t))[:700])
    except Exception as e:
        print('==', u, 'ERROR', e)
