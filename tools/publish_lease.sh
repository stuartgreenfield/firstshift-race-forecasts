#!/bin/bash
# Stage 2 (Stuart 9 Dec 2026 09:44): publish to the forecast branch WITHOUT ever writing over another family's publish.
# Takes the branch as it is now, lets tools/pack_family.py put this family's layers (or the pre-routes) into it, and pushes only if the
# branch has not moved meanwhile (--force-with-lease). If it has (another family published first), it starts again from the new state.
# The commit has no parent (as the old job's publish: the branch never grows a history), but git sends only the files that changed.
# Usage: tools/publish_lease.sh <branch> family <new-dir> <family>     or     tools/publish_lease.sh <branch> pre <pre-dir>
# Env: GH_PUSH (token, Contents write), GITHUB_REPOSITORY, DRY_RUN=true to do everything but push.
set -u
B="$1"; MODE="$2"; IN="$(cd "$3" && pwd)"; FAM="${4:-}"
TOOLS="$(cd "$(dirname "$0")" && pwd)"
URL="https://x-access-token:${GH_PUSH}@github.com/${GITHUB_REPOSITORY}.git"
for TRY in 1 2 3 4 5 6 7 8; do
  rm -rf pk; git init -q pk
  git -C pk remote add origin "$URL"
  git -C pk config user.name "FirstShift Race forecasts"; git -C pk config user.email "forecasts@users.noreply.github.com"
  if ! git -C pk fetch -q --depth=1 origin "+refs/heads/$B:refs/remotes/origin/$B"; then
    echo "::error::branch $B not found: it is seeded from 'site' once, by hand"; exit 1
  fi
  OLD=$(git -C pk rev-parse "refs/remotes/origin/$B")
  git -C pk checkout -q --orphan pub "refs/remotes/origin/$B"
  echo "try $TRY: $B at ${OLD:0:7}"
  if [ "$MODE" = family ]; then python3 "$TOOLS/pack_family.py" family pk "$IN" "$FAM"; RC=$?
    if [ $RC -eq 3 ]; then [ -n "${GITHUB_OUTPUT:-}" ] && echo "changed=0" >> "$GITHUB_OUTPUT"; exit 0; fi
    [ $RC -ne 0 ] && exit 1
  else python3 "$TOOLS/pack_family.py" pre pk "$IN" || exit 1; fi
  # an area this family left untouched keeps its files byte for byte, so git sends nothing for it
  printf '# FirstShift Race forecasts\nForecast data only, written by the Race forecasts workflows of this repository. Published %s.\n' "$(date -u +%Y-%m-%dT%H:%MZ)" > pk/README.md
  git -C pk add -A
  git -C pk commit -q -m "Race forecasts: ${FAM:-pre-routes} $(date -u +%Y-%m-%dT%H:%MZ)"
  if [ "${DRY_RUN:-false}" = true ]; then echo "dry run: not published"; git -C pk diff --stat=200 "$OLD" HEAD | grep -vE "/pack/($(echo "${MODELS:-x}" | tr ' ' '|'))[0-9]*-(full|lite)\.wasm" ; exit 0; fi
  if git -C pk -c push.negotiate=true push -q --force-with-lease="refs/heads/$B:$OLD" origin "pub:refs/heads/$B"; then
    echo "published to $B ($(git -C pk rev-parse --short HEAD), was ${OLD:0:7})"; [ -n "${GITHUB_OUTPUT:-}" ] && echo "changed=1" >> "$GITHUB_OUTPUT"; exit 0
  fi
  W=$((10 + RANDOM % 30)); echo "$B moved while packing (another family published): again in $W s"; sleep $W
done
echo "::error::could not publish to $B after 8 tries"; exit 1
