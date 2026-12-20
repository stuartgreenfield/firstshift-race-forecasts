import urllib.request, io
u = 'https://www.seanoe.org/data/00980/109129/data/122848.csv'
b = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'FirstShift-Race-forecasts'}), timeout=600).read()
open('ticon4.csv', 'wb').write(b)
t = b.decode('utf8', 'replace').splitlines()
print('lines', len(t), 'bytes', len(b))
for l in t[:12]: print(l[:300])
import collections
for key in ('PORTSMOUTH', 'DOVER', 'BREST', 'CHERBOURG', 'COBH', 'HOBART', 'SYDNEY'):
    m = [l for l in t if key in l.upper()][:2]
    for l in m: print(key, '>>', l[:300])
