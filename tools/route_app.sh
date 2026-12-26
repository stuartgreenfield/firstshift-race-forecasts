#!/bin/bash
# NOT USED since 26 Dec 2026: the packs never needed the page. Only the pre-route job names it, and that is off (11 Dec 2026).
# Puts FirstShift Route's public router page (github.com/stuartgreenfield/firstshift-route, branch main) into ./site, because build.py copies
# it beside each pack and preroute.js routes with it. Race's routing was proved identical to it (Race stage 10, 29 Nov 2026). It is used
# only inside a run: the published "site" branch of this repository holds forecast data only (packs, pre-routes, status.json).
set -e; T=$(mktemp -d)
git clone -q --depth 1 --filter=blob:none --sparse https://github.com/stuartgreenfield/firstshift-route "$T"
git -C "$T" sparse-checkout set --no-cone /site/cervantes/ /site/index.html /site/courses/ /site/follow/ /site/zones/ /site/help/ /site/helpmedia/ /site/brand/
mkdir -p site; cp -r "$T"/site/* site/; rm -rf "$T"
for d in fastnet channel-area northsea-area irishsea-area biscay-area celtic-area tasman-area solent-area; do mkdir -p "site/$d"; cp site/cervantes/*.js site/cervantes/*.css site/cervantes/*.woff2 site/cervantes/index.html "site/$d/" 2>/dev/null || true; done
echo "Route's router page from $(git ls-remote https://github.com/stuartgreenfield/firstshift-route refs/heads/main | cut -c1-7)"
