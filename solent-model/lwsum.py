import json, sys, numpy as np
r = json.load(open(sys.argv[1] + '/tidecheck.json')); r = [x for x in r if x['day'] == 19]
L = [x['dm'] for x in r if x['kind'] == 'L' and x['dm'] is not None]; C = [x['dc'] for x in r if x['kind'] == 'L' and x['dc'] is not None]
print('19 Dec low waters: ours mean %+.0f, mean abs %.0f (n %d); Copernicus mean %+.0f, mean abs %.0f' % (np.mean(L), np.mean(np.abs(L)), len(L), np.mean(C), np.mean(np.abs(C))))
for p in ['Portsmouth', 'Southampton', 'Cowes', 'Lymington', 'Yarmouth', 'Ventnor']:
    print(' ', p, [x['dm'] for x in r if x['port'] == p and x['kind'] == 'L'])
