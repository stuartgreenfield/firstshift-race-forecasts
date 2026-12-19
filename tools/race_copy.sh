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
HOLD_ALL=${HOLD_ANY-nwsssh ibissh fssol}   # fssol: FirstShift Solent tide constants, layers fssol_t1 to fssol_t3 (19 Dec 2026)
git -C "$SRC" fetch -q origin +refs/heads/site:refs/remotes/origin/site
[ -d race/.git ] || { echo "race_copy: no race/ clone of firstshift-race"; exit 1; }
git -C race fetch -q origin +refs/heads/live:refs/remotes/origin/live || true
git -C race fetch -q origin +refs/heads/test:refs/remotes/origin/test || true

copy() {   # $1 branch, $2 source checkout
  if [ "$RACE_COPY_DRY" = 1 ]; then echo "$1: DRY, would copy from $2 ($(git -C "$2" rev-parse --short origin/site))"; return 0; fi
  RACE_ONLY="$1" bash race/tools/race_refresh.sh "$2"
}

held_copy() {   # $1 branch: the copy without the layers that branch's code does not know. Every step checked: on any fault, return 1 (the other copy still runs)
  local B=$1 OUT="" FILES="" RE="" L P NEWB TREE C id IDS="$HOLD_ALL"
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
  if [ -z "$FILES" ]; then copy "$B" "$SRC"; return $?; fi
  echo "$B: its code does not know $OUT: left out of the $B copy ($(echo "$FILES" | wc -l) files)"
  # a version of the published forecasts without those layers, made inside this repository (nothing is pushed anywhere)
  # 19 Dec 2026: the folder is named firstshift-race-forecasts, because TOOLS's push step (push_race_test.sh, forecast source guard of
  # 16 Dec) refuses a source whose origin does not name that repository; this version IS this repository's site, less the held layers
  L=${RUNNER_TEMP:-/tmp}/race-$B/firstshift-race-forecasts; rm -rf "$L" "$L.git" "$L.index"; mkdir -p "$(dirname "$L")"
  export GIT_INDEX_FILE="$L.index"
  git -C "$SRC" read-tree origin/site || return 1
  echo "$FILES" | git -C "$SRC" update-index --force-remove --stdin || return 1
  for P in $(git -C "$SRC" ls-tree -r --name-only origin/site | grep -E '^[^/]+/pack/pack\.json$'); do
    NEWB=$(git -C "$SRC" show "origin/site:$P" | HOLD="$OUT" python3 -c '
import json, os, re, sys
m = json.load(sys.stdin); hold = set(os.environ["HOLD"].split())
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
  if git -C "$L" ls-tree -r --name-only origin/site | grep -qE "^[^/]+/pack/($RE)(_t[0-9]+)?-"; then echo "$B: held files still present"; return 1; fi
  copy "$B" "$L"
}

RC=0
# the test copy first, so a fault in the live copy never holds up the test site (Stuart: keeping the test site working comes first)
for B in $(for b in $BRANCHES; do [ "$b" = live ] || echo "$b"; done) $(for b in $BRANCHES; do [ "$b" = live ] && echo live; done); do
  if [ -n "$HOLD_ALL" ] || { [ "$B" = live ] && [ -n "$HOLD" ]; }; then
    held_copy "$B" || { echo "$B: not refreshed, the $B copy without the new layers failed (see above)"; RC=1; }
  else
    copy "$B" "$SRC" || RC=1
  fi
done
exit $RC
