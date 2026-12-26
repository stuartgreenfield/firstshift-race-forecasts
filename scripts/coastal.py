# 23 Dec 2026 (Stuart 07:13 "Write prompt to get all these integrated into the test app"; TOOLS 07:35): the FirstShift coastal tide models outside
# the Solent, as app layers fssol_t4 and up. Models are built by coastal-consts.yml (solent-model/areas/*.json) onto the release coastal-tide-next.
# Friction choices: Stuart 22 Dec 22:4x (Portland x0.8, Harwich x1.0), Lyme Bay x0.8 (20:05), Start Point and Scheveningen as built (x0.6).
# Cloudflare Pages refuses any file over 25 MiB, so a part whose 100 m file is bigger is cut by longitude into k pieces (TOOLS 07:35).
# race_copy.sh gives fssol_t4 and up to the TEST copy only until Stuart says otherwise.

# Stuart 23 Dec 11:29 "go" (test only). OFF until TOOLS's test build reads every fssol_t<n>: test 347 reads only 1 to 3, and TOOLS's own test
# pushes copy the site as it is. Then ON = True (one line), and the next forecast run puts fssol_t4 and up on the test site; live never (race_copy.sh).
ON = True    # 24 Dec 2026 14:0x: TOOLS 14:00 "TEST 359 IS ON THE TEST SITE"; Stuart 23 Dec 11:29 go, 24 Dec 12:21 "Yes, on test today". Live held (race_copy.sh)
URL = 'https://github.com/stuartgreenfield/firstshift-race-forecasts/releases/download/coastal-tide-next/'
MAXB = 23_500_000      # under Cloudflare's 25 MiB with room
BAND_KM = 3.0          # edge band of every model box (sponge and edge tides): least accurate, left out of "inner"

# prefix: model box (s, n, w, e) and its open edges, as in solent-model/areas/<area>.json
MODELS = {
    'fsc_sp':   dict(box=(50.12, 50.36, -3.85, -3.45), open='wsen'),
    'fsc_lb':   dict(box=(50.20, 50.75, -3.60, -2.55), open='wse'),
    'fsc_pp8':  dict(box=(50.45, 50.76, -2.62, -1.95), open='wse'),
    'fsc_hw10': dict(box=(51.75, 52.10, 1.15, 1.90), open='wsen'),
    'fsc_sv':   dict(box=(51.95, 52.25, 3.85, 4.35), open='wsen'),
    'fsc_al12': dict(box=(49.55, 49.95, -3.00, -1.45), open='wsen'),   # 26 Dec 2026 (Stuart 20:17 yes, TEST only): north edge open, friction x1.2; before it fsc_alw (24 Dec, x1.0)
    'fsc_lzt':  dict(box=(49.75, 50.08, -5.40, -5.00), open='wsen'),   # 24 Dec 2026 (Stuart 09:37 "Yes tune"): Lizard, wide box x0.6, edge tide x1.12 tuned to BODC
}

# layer number, model, part in the model's header (without the 100-/200- prefix), area, part names after cutting into len(names) pieces
LAYERS = [
    (4, 'fsc_sp', 'start', 'Start Point', ['Start Point']),
    (5, 'fsc_lb', 'west', 'Lyme Bay', ['West', 'West-centre']),
    (7, 'fsc_lb', 'east', 'Lyme Bay', ['East-centre', 'East']),
    (9, 'fsc_pp8', 'portland', 'Poole to Portland', ['Portland']),
    (10, 'fsc_pp8', 'purbeck', 'Poole to Portland', ['Purbeck']),
    (11, 'fsc_hw10', 'harwich', 'North Sea Race', ['Harwich west', 'Harwich east']),
    (13, 'fsc_sv', 'scheveningen', 'North Sea Race', ['Scheveningen']),
    (14, 'fsc_al12', 'alderney', 'Alderney and Cherbourg', ['Casquets west', 'Casquets', 'Alderney and the Race']),   # 100 m part 58.8 MB: three pieces
    (17, 'fsc_al12', 'cherbourg', 'Alderney and Cherbourg', ['Cherbourg']),
    (18, 'fsc_lzt', 'lizard', 'Lizard', ['Lizard']),
]


# 25 Dec 2026 (Stuart 23:03 "Ok"): cells never given to the app, by layer number: boxes (s, n, w, e). The app then uses the next part or tide there.
# 9 Portland: the outermost west edge off Chesil Beach held a false steady stream (5.7 m/s at 50.6547N 2.6193W). Lyme Bay East's own box covers it.
BLANK = {9: [(50.40, 50.80, -2.70, -2.60)]}


def overlaps(box, B):
    s, n, w, e = box
    return not (B['n'] < s or B['s'] > n or B['e'] < w or B['w'] > e)
