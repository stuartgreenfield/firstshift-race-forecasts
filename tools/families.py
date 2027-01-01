"""Stage 2 (Stuart 9 Dec 2026 09:44 "let's get stage 2 done today"; FORECAST-STAGE2-PLAN-2026-12-09.md in his Records): each model family
is collected on its own, so a slow or failing model holds up only its own family. This file is the one list of families and their models.

Heavy families (ECMWF, Meteo-France) download once in a shared step and cut each area in its own job, as the old job does; the Met Office
family has one job per area too (no shared step). Light families (fetched per area, quick) build all nine areas side by side in ONE job, so seven families running at once do not crowd out the
old job's jobs on GitHub (an account runs a limited number of jobs at once).

Usage on GitHub: python3 tools/families.py plan <family>   writes models, only, heavy, areas (JSON matrix) and limit to $GITHUB_OUTPUT."""
import json, os, sys

FAMILIES = {
    'ecmwf':       ['ecmwf', 'aifs', 'ecmet', 'ecwav', 'ens'],
    'gfs':         ['gfs'],
    'metoffice':   ['ukv', 'ukvl', 'ukvh', 'mog'],   # ukvl and ukvh only when FS_UKV_EXTRA=1 (build.py); listed so they are kept with UKV
    'dwd':         ['icon'],
    'meteofrance': ['arome', 'arpege'],
    # shom: SHOM tidal atlas timed by the Copernicus sea level at St Malo (16 Dec 2026); nwsssh, ibissh: sea level for high water at the boat (19 Dec 2026, HW1)
    'copernicus':  ['nwscur', 'ibicur', 'nwsssh', 'ibissh', 'nwswav', 'glocur', 'shom', 'fssolc'],   # fssolc: FirstShift Solent tide constants (19 Dec 2026)
    'mars':        ['mars'],
}
HEAVY = {'ecmwf', 'meteofrance'}   # a shared download first, then one job per area
PER_AREA = HEAVY | {'metoffice', 'copernicus'}   # one job per area (UKV for nine areas on one machine took over 20 minutes in the dry run of 9 Dec); copernicus since 13 Dec 2026: with 36 h of past tide, nine areas on one machine were stopped (out of memory) in 7 of 16 runs on 12 to 13 Dec
LIMIT = {'ecmwf': 30}   # minutes for each area job (heavy) or the one build job (light), after the shared download (30 at most): ECMWF
# about 45 to 60 in all (the plan's 45; the area jobs only cut the shared download, 8 to 15 minutes on 9 Dec), every other family 25
LIGHT_LIMIT = 25
AREAS = ['cervantes', 'fastnet', 'channel-area', 'northsea-area', 'irishsea-area', 'biscay-area', 'celtic-area', 'solent-area', 'tasman-area', 'atlantic-area']

def family_of(model):
    if len(model) == 3 and model[0] == 'e' and model[1:].isdigit(): model = 'ens'   # ensemble members e01 to e10
    for f, ms in FAMILIES.items():
        if model in ms: return f
    return None

if __name__ == '__main__':
    if len(sys.argv) >= 3 and sys.argv[1] == 'plan':
        f = sys.argv[2]
        if f not in FAMILIES: sys.exit(f'unknown family {f!r}: one of {", ".join(FAMILIES)}')
        heavy = f in HEAVY
        out = dict(models=' '.join(FAMILIES[f]), only=','.join(FAMILIES[f]), heavy='1' if heavy else '0',
                   areas=json.dumps(AREAS if f in PER_AREA else ['all']), limit=str(LIMIT.get(f, LIGHT_LIMIT)))
        lines = ''.join(f'{k}={v}\n' for k, v in out.items()); print(lines, end='')
        if os.environ.get('GITHUB_OUTPUT'): open(os.environ['GITHUB_OUTPUT'], 'a').write(lines)
    else:
        print(json.dumps(FAMILIES, indent=1))
