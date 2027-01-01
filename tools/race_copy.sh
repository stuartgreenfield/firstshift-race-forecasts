#!/bin/bash
# Copy the newest published forecasts (branch "site" of this repository) into Race's sites, through TOOLS's race_refresh.sh
# (in race/, a clone of firstshift-race made by the workflow). Run in the checkout of firstshift-race-forecasts:
#   RACE_ONLY="live test" bash tools/race_copy.sh
#
# 11 Dec 2026 (Stuart 12:47 go for UKV long and UKV latest; 12:5x "Test now, live later"): a layer the LIVE app's code does not
# know is left out of the LIVE copy only. Release 105 (live on 11 Dec) fails to open Layers on a model id it has never heard of
# (TOOLS FIXES fe56960 fixed that for later releases). So: for each id in HOLD_LIVE (default ukvl ukvh, and shom since 16 Dec), if the live branch's pages
# do not name it, the live copy is made from a version of the published forecasts without that layer. Once a release that knows
# the layer goes live, its pages name it and the live copy takes it with no change here. The test copy always gets everything.
# RACE_COPY_DRY=1: build and check the live version, print what would be copied, copy nothing.
set -e
SRC=$PWD; BRANCHES=${RACE_ONLY:-live test}; HOLD=${HOLD_LIVE-ukvl ukvh shom}   # shom (16 Dec 2026): the SHOM tidal atlas, test only until Stuart's go and a live release that knows it
# 19 Dec 2026 (HW1, sea level layers nwsssh and ibissh, kind 'level'): an app whose code does not know a layer KIND fails to read pack.json
# (router.js emptyPack has no slot for it), so these are held out of EVERY Race branch, test included, whose pages do not name them.
# The test copy takes them as soon as a test build that knows them is on the test site; live the same after a release.
HOLD_ALL=${HOLD_ANY-nwsssh ibissh fssol fssolx}   # fssol: FirstShift Solent tide constants, layers fssol_t1 to fssol_t3 (19 Dec 2026)
# 22 Dec 2026 (Stuart 12:04 card "Solent rebuild" for the test app; TOOLS 12:27 (b) "same ids fssol_t1..t3 on test, old t1..t3 stay on live"):
# the rebuild is published as fssolx_t1..t3, which no app names, so it is held from every copy; SWAP_TEST gives it to the TEST copy only, in
# place of fssol_t1..t3 and under their names (files and pack.json ids). Live keeps the old fssol. SWAP_TEST= (empty) turns the swap off.
SWAP=${SWAP_TEST-fssolx=fssol}   # SWAP_BRANCHES (default "test live" from 26 Dec 2026): the copies that get the swap
# 24 Dec 2026 (APPLE AND SITE 12:42; Stuart 12:53 "Ok go as discussed"): the swapped files get a NEW file name (fssol_t1-r2-full.wasm, not
# fssol_t1-full.wasm), and pack.json names it, so a phone still holding the old Solent file under the old name can never read it with the new
# pack (old file, new layout: streams of hundreds of knots, silently). The layer ids stay fssol_t1..t3. SWAP_TAG= (empty) gives the old names.
TAG=${SWAP_TAG-r2}; TG=${TAG:+-$TAG}
# 23 Dec 2026 (Stuart 07:13 coastal areas into the TEST app; TOOLS 07:35): the coastal models outside the Solent are fssol_t4 and up. Live
# names "fssol", so a hold by base id would let them through: LIVE drops these exact ids (files and pack.json layers). XHOLD_LIVE= turns it off.
# 24 Dec 2026 (Stuart 08:27 "Go": the coastal layers and the Solent rebuild go live with the 26 Dec release, once the test checks pass): MERGE
# THIS BRANCH ONLY AFTER that release is live. Live then takes fssol_t4 and up (no exact-id hold) and the rebuild in place of the old Solent.
# 25 Dec 2026 (Stuart 23:03 "1. Yes need to review research and fix"): Alderney and Cherbourg (fssol_t14 to t17) stay off live until their model is put right.
XH=${XHOLD_LIVE-fssol_t1[4-7]}
# TEST: nothing held by exact id (XHOLD_TEST may name ids). The coastal layers reach the site only once scripts/coastal.py says ON (23 Dec 2026).
XT=${XHOLD_TEST-}
MAXB=26214400   # Cloudflare Pages refuses any file over 25 MiB, and one such file stops the whole site publishing (TOOLS 07:35). 1 Jan 2027: held_copy leaves such a file out, with its layer in its own area; copy() still refuses as the last check
git -C "$SRC" fetch -q origin +refs/heads/site:refs/remotes/origin/site
[ -d race/.git ] || { echo "race_copy: no race/ clone of firstshift-race"; exit 1; }
git -C race fetch -q origin +refs/heads/live:refs/remotes/origin/live || true
git -C race fetch -q origin +refs/heads/test:refs/remotes/origin/test || true

copy() {   # $1 branch, $2 source checkout
  local BIG; BIG=$(git -C "$2" ls-tree -r -l origin/site | awk -v m=$MAXB '$4 > m {print $5" ("$4" bytes)"}')
  if [ -n "$BIG" ]; then echo "$1: REFUSED, files over 25 MiB in the source: $BIG"; return 1; fi
  if [ "$RACE_COPY_DRY" = 1 ]; then echo "$1: DRY, would copy from $2 ($(git -C "$2" rev-parse --short origin/site))"; return 0; fi
  RACE_ONLY="$1" bash race/tools/race_refresh.sh "$2"
}

held_copy() {   # $1 branch: the copy without the layers that branch's code does not know. Every step checked: on any fault, return 1 (the other copy still runs)
  local B=$1 OUT="" FILES="" RE="" L P NEWB TREE C id IDS="$HOLD_ALL" BIGF=""
  [ "$B" = live ] && IDS="$HOLD $HOLD_ALL"
  for id in $IDS; do
    # the branch's pages name the id (as a quoted string in their scripts) only once their code knows the layer. 19 Dec 2026: any
    # script, not only app*.js: the SHOM code is in router.js (live knows 'shom' there since release 109), and the high water code may be in fsview.js
    if git -C race grep -q -E "[\"']$id[\"']" origin/$B -- '*/*.js' 2>/dev/null; then echo "$B: its code knows $id, copied as published"
    else OUT="$OUT $id"; fi
  done
  OUT=$(echo $OUT)
  if [ -n "$OUT" ]; then
    RE=$(echo "$OUT" | sed 's/ /|/g')
    FILES=$(git -C "$SRC" ls-tree -r --name-only origin/site | grep -E "^[^/]+/pack/($RE)(_t[0-9]+)?-[^/]+$")   # a model may come in tiles, <id>_t<n> (fssol, 19 Dec 2026)
  fi
  local XHB="" XF=""
  local XX=""; [ "$B" = live ] && XX=$XH; [ "$B" = test ] && XX=$XT
  if [ -n "$XX" ]; then XF=$(git -C "$SRC" ls-tree -r --name-only origin/site | grep -E "^[^/]+/pack/($XX)-[^/]+$" || true)
    if [ -n "$XF" ]; then XHB=$XX; echo "$B: exact ids $XX left out of the $B copy ($(echo "$XF" | wc -l) files)"; FILES=$(printf '%s\n%s\n' "$FILES" "$XF" | grep . || true); fi; fi
  # 31 Dec 2026 (NEW AREAS): a race area this branch has no page for (<area>/index.html) is left out of its copy whole: the Atlantic is about 60 MB that release 393 could never show
  local AH="" AF="" A
  for A in ${HOLD_AREAS-atlantic-area}; do
    if git -C "$SRC" cat-file -e "origin/site:$A/pack/pack.json" 2>/dev/null && ! git -C race cat-file -e "origin/$B:$A/index.html" 2>/dev/null; then AH="${AH:+$AH|}$A"; fi; done
  if [ -n "$AH" ]; then AF=$(git -C "$SRC" ls-tree -r --name-only origin/site | grep -E "^($AH)/"); echo "$B: no page for $AH, left out of the $B copy ($(echo "$AF" | wc -l) files)"; FILES=$(printf '%s\n%s\n' "$FILES" "$AF" | grep . | sort -u); fi
  # 1 Jan 2027 (Stuart 08:16, "A size limit must not freeze the app ever"): a file over 25 MiB no longer stops the whole copy. It is left out
  # of this copy, and its layer is taken out of ITS area's pack.json only, so no phone asks for a file that is not there; everything else goes on.
  BIGF=$(git -C "$SRC" ls-tree -r -l origin/site | awk -v m=$MAXB '$4 > m {print $5}')
  if [ -n "$BIGF" ]; then echo "$B: OVER 25 MiB, left out of the $B copy with their layers (everything else goes on): $(echo $BIGF)"; FILES=$(printf '%s\n%s\n' "$FILES" "$BIGF" | grep . | sort -u); fi
  local SW="" NEWF="" F
  if [ -n "$SWAP" ] && [[ " ${SWAP_BRANCHES-test live} " == *" $B "* ]]; then SW=$SWAP; NEWF=$(git -C "$SRC" ls-tree -r --name-only origin/site | grep -E "^[^/]+/pack/${SW%%=*}_t[0-9]+-[^/]+$" | grep -vE "^(${AH:-none})/" || true); [ -n "$NEWF" ] || SW=""; fi
  if [ -z "$FILES" ] && [ -z "$SW" ]; then copy "$B" "$SRC"; return $?; fi
  [ -n "$OUT" ] && echo "$B: its code does not know $OUT: left out of the $B copy"; echo "$B: $(echo "$FILES" | grep -c . ) files left out of the $B copy in all"
  [ -n "$SW" ] && echo "$B: ${SW%%=*} given to the $B copy as ${SW#*=} ($(echo "$NEWF" | wc -l) files)"
  # a version of the published forecasts without those layers, made inside this repository (nothing is pushed anywhere)
  # 19 Dec 2026: the folder is named firstshift-race-forecasts, because TOOLS's push step (push_race_test.sh, forecast source guard of
  # 16 Dec) refuses a source whose origin does not name that repository; this version IS this repository's site, less the held layers
  L=${RUNNER_TEMP:-/tmp}/race-$B/firstshift-race-forecasts; rm -rf "$L" "$L.git" "$L.index"; mkdir -p "$(dirname "$L")"
  export GIT_INDEX_FILE="$L.index"
  git -C "$SRC" read-tree origin/site || return 1
  if [ -n "$SW" ]; then   # the swap: in each pack folder that has the new files, the old files out, the new ones under the old names
    # 24 Dec 2026: only the old parts the new ones replace (fssol_t1..t3 where fssolx_t1..t3 are), never the coastal parts fssol_t4 and up
    for F in $NEWF; do
      Q=$(echo "$F" | sed -E "s#/pack/${SW%%=*}_t([0-9]+)-[^/]+\$#/pack/${SW#*=}_t\1-#")
      git -C "$SRC" ls-tree -r --name-only origin/site | grep -F "$Q" | grep -E "^${Q//./\\.}[^/]+$" | git -C "$SRC" update-index --force-remove --stdin || true
    done
    for F in $NEWF; do
      git -C "$SRC" update-index --add --cacheinfo 100644,"$(git -C "$SRC" rev-parse "origin/site:$F")","$(echo "$F" | sed -E "s#/pack/${SW%%=*}_t([0-9]+)-#/pack/${SW#*=}_t\1$TG-#")" || return 1
    done
  fi
  [ -z "$FILES" ] || echo "$FILES" | git -C "$SRC" update-index --force-remove --stdin || return 1
  for P in $(git -C "$SRC" ls-tree -r --name-only origin/site | grep -E '^[^/]+/pack/pack\.json$' | grep -vE "^(${AH:-none})/"); do
    NEWB=$(git -C "$SRC" show "origin/site:$P" | HOLD="$OUT" SW="$SW" TG="$TG" XH="$XHB" BIGF="$BIGF" AREA="${P%%/*}" python3 -c '
import json, os, re, sys
m = json.load(sys.stdin); hold = set(os.environ["HOLD"].split())
big = {f.split("/")[-1] for f in os.environ.get("BIGF", "").split() if f.startswith(os.environ["AREA"] + "/pack/")}
if big:   # 1 Jan 2027: a layer with a file over 25 MiB is taken out of this area only
    def names(o):
        if isinstance(o, dict): return ([str(o["file"])] if "file" in o else []) + [x for v in o.values() for x in names(v)]
        if isinstance(o, list): return [x for v in o for x in names(v)]
        return []
    gone = [l.get("id") for l in m.get("layers", []) if isinstance(l, dict) and big & set(names(l))]
    m["layers"] = [l for l in m.get("layers", []) if not (isinstance(l, dict) and l.get("id") in gone)]
    for k in gone: (m.get("runs") or {}).pop(k, None)
if os.environ.get("XH"):   # exact ids held from this copy (23 Dec 2026)
    xh = re.compile("(" + os.environ["XH"] + ")$")
    m["layers"] = [l for l in m.get("layers", []) if not (isinstance(l, dict) and xh.match(str(l.get("id"))))]
    for k in [k for k in (m.get("runs") or {}) if xh.match(k)]: m["runs"].pop(k)
if os.environ.get("SW"):   # the swap (22 Dec 2026): new layers renamed to the old ids, old layers dropped, only in packs that have the new ones
    n, o = os.environ["SW"].split("=")
    base = lambda l: re.sub(r"_t[0-9]+$", "", str(l.get("id"))) if isinstance(l, dict) else None
    if any(base(l) == n for l in m.get("layers", [])):
        ls = []; newn = {o + str(l.get("id"))[len(n):] for l in m["layers"] if base(l) == n}   # 24 Dec 2026: drop only the old ids the new ones replace (not fssol_t4 and up)
        for l in m["layers"]:
            if base(l) == o and str(l.get("id")) in newn: continue
            if base(l) == n:
                l["id"] = o + l["id"][len(n):]
                for c in ("full", "lite"):
                    if isinstance(l.get(c), dict) and str(l[c].get("file", "")).startswith(n + "_t"): l[c]["file"] = re.sub(r"^" + n + r"_t([0-9]+)-", o + r"_t\g<1>" + os.environ.get("TG", "") + "-", l[c]["file"])
            ls.append(l)
        m["layers"] = ls
m["layers"] = [l for l in m.get("layers", []) if not (isinstance(l, dict) and re.sub(r"_t[0-9]+$", "", str(l.get("id"))) in hold)]
for k in hold: (m.get("runs") or {}).pop(k, None)
sys.stdout.write(json.dumps(m, separators=(",", ":")))' | git -C "$SRC" hash-object -w --stdin) || return 1
    git -C "$SRC" update-index --cacheinfo 100644,"$NEWB","$P" || return 1
  done
  TREE=$(git -C "$SRC" write-tree) || return 1; unset GIT_INDEX_FILE; rm -f "$L.index"
  C=$(GIT_AUTHOR_NAME="FirstShift Race forecasts" GIT_AUTHOR_EMAIL=forecasts@users.noreply.github.com GIT_COMMITTER_NAME="FirstShift Race forecasts" GIT_COMMITTER_EMAIL=forecasts@users.noreply.github.com git -C "$SRC" commit-tree "$TREE" -p origin/site -m "site for Race $B: without $OUT ($B code does not know them)") || return 1
  # a local repository that shares this one's objects (no copying), its branch "site" = that version, and a clone of it as the source
  git init -q --bare "$L.git" || return 1
  echo "$(cd "$SRC" && git rev-parse --path-format=absolute --git-common-dir)/objects" > "$L.git/objects/info/alternates"
  git -C "$L.git" update-ref refs/heads/site "$C" || return 1
  git clone -q --shared --no-checkout "$L.git" "$L" || return 1
  # checks before copying: no held layer in any live pack, layers left, same status.json, no held files
  for P in $(git -C "$L" ls-tree -r --name-only origin/site | grep -E '^[^/]+/pack/pack\.json$'); do
    git -C "$L" show "origin/site:$P" | HOLD="$OUT" python3 -c '
import json, os, re, sys
m = json.load(sys.stdin); hold = set(os.environ["HOLD"].split()); ids = [re.sub(r"_t[0-9]+$", "", str(l.get("id"))) for l in m["layers"] if isinstance(l, dict)]
bad = hold & set(ids)
if bad or not ids: sys.exit("version still has " + str(bad) if bad else "version has no layers")' || { echo "$B: the $B version of $P failed its check"; return 1; }
  done
  [ "$(git -C "$L" show origin/site:status.json)" = "$(git -C "$SRC" show origin/site:status.json)" ] || { echo "$B: status.json differs"; return 1; }
  if [ -n "$RE" ] && git -C "$L" ls-tree -r --name-only origin/site | grep -qE "^[^/]+/pack/($RE)(_t[0-9]+)?-"; then echo "$B: held files still present"; return 1; fi
  if [ -n "$XHB" ] && git -C "$L" ls-tree -r --name-only origin/site | grep -qE "^[^/]+/pack/($XHB)-"; then echo "$B: exact-id held files still present"; return 1; fi
  if [ -n "$XHB" ]; then for P in $(git -C "$L" ls-tree -r --name-only origin/site | grep -E '^[^/]+/pack/pack\.json$'); do
    git -C "$L" show "origin/site:$P" | XH="$XHB" python3 -c '
import json, os, re, sys
xh = re.compile("(" + os.environ["XH"] + ")$"); m = json.load(sys.stdin)
if any(xh.match(str(l.get("id"))) for l in m["layers"] if isinstance(l, dict)): sys.exit("still has an exact-id held layer")' || { echo "$B: $P still has an exact-id held layer"; return 1; }
  done; fi
  if [ -n "$SW" ]; then   # the swap: the test version has the old names with the new files' content, and no new names
    for F in $NEWF; do [ "$(git -C "$L" rev-parse "origin/site:$(echo "$F" | sed -E "s#/pack/${SW%%=*}_t([0-9]+)-#/pack/${SW#*=}_t\1$TG-#")")" = "$(git -C "$SRC" rev-parse "origin/site:$F")" ] || { echo "$B: swap check failed for $F"; return 1; }; done
  fi
  copy "$B" "$L"
}

RC=0
# the test copy first, so a fault in the live copy never holds up the test site (Stuart: keeping the test site working comes first)
for B in $(for b in $BRANCHES; do [ "$b" = live ] || echo "$b"; done) $(for b in $BRANCHES; do [ "$b" = live ] && echo live; done); do
  if [ -n "$HOLD_ALL" ] || { [ "$B" = live ] && [ -n "$HOLD" ]; } || git -C "$SRC" ls-tree -r -l origin/site | awk -v m=$MAXB '$4 > m {f=1} END{exit !f}'; then
    held_copy "$B" || { echo "$B: not refreshed, the $B copy without the new layers failed (see above)"; RC=1; }
  else
    copy "$B" "$SRC" || RC=1
  fi
done
exit $RC
