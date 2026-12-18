import json, sys, numpy as np
r = json.load(open(sys.argv[1] + '/tidecheck.json')); 
L = [x['dm'] for x in r if x['kind'] == 'L' and x['dm'] is not None]; C = [x['dc'] for x in r if x['kind'] == 'L' and x['dc'] is not None]
print('all checked low waters: ours mean %+.0f, mean abs %.0f (n %d); Copernicus mean %+.0f, mean abs %.0f' % (np.mean(L), np.mean(np.abs(L)), len(L), np.mean(C), np.mean(np.abs(C))))
for p in ['Portsmouth', 'Southampton', 'Cowes', 'Lymington', 'Yarmouth', 'Ventnor']:
    print(' ', p, [x['dm'] for x in r if x['port'] == p and x['kind'] == 'L'])
for d in sorted({x['day'] for x in r}):
    Ld = [x['dm'] for x in r if x['day'] == d and x['kind'] == 'L' and x['dm'] is not None]; Cd = [x['dc'] for x in r if x['day'] == d and x['kind'] == 'L' and x['dc'] is not None]
    if Ld: print(f'  {d} Dec LW: ours mean {np.mean(Ld):+.0f} abs {np.mean(np.abs(Ld)):.0f} | Copernicus mean {np.mean(Cd):+.0f} abs {np.mean(np.abs(Cd)):.0f}')
