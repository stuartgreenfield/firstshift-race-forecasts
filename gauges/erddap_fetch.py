#!/usr/bin/env python3
"""One-off: fetch UK National Tide Gauge Network years from BODC ERDDAP (Open Government Licence v3.0).
Spec (env BACKFILL): "erddap:search" lists the ukcff datasets; "erddap:<NAME1,NAME2>:<start year>:<end year>"
saves time,level,residual and their flags to <data>/bodc/<name>/<year>.csv (prediction = level - residual).
Contains public sector information licensed under the Open Government Licence v3.0 (BODC, UK National Tide Gauge Network)."""
import json, os, sys, time, urllib.request, urllib.parse
B = "https://erddap.bodc.ac.uk/erddap"
UA = {"User-Agent": "FirstShift-Race-gauge-saver (github.com/stuartgreenfield/firstshift-race-forecasts)"}
def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r: return r.read().decode()
        except Exception as e:
            err = e; print("  retry", i + 1, e); time.sleep(15 * (i + 1))
    raise err
def datasets():
    j = json.loads(get(B + "/search/index.json?page=1&itemsPerPage=1000&searchFor=ukcff"))
    cols = j["table"]["columnNames"]; rows = [dict(zip(cols, r)) for r in j["table"]["rows"]]
    return [(r["Dataset ID"], r["Title"]) for r in rows if "_ukcff_" in r["Dataset ID"]]
def variables(did):
    j = json.loads(get(B + "/info/%s/index.json" % did))
    return [r[1] for r in j["table"]["rows"] if r[0] == "variable"]
def main():
    spec, data = os.environ["BACKFILL"], sys.argv[1]
    ds = datasets()
    if spec == "erddap:search":
        for d, t in ds: print(d, "|", t)
        return
    _, names, y0, y1 = spec.split(":")
    for name in names.split(","):
        hit = [d for d, t in ds if t.lower().endswith(" " + name.lower())]
        if not hit: print("::warning::no dataset for", name); continue
        did = hit[0]; v = variables(did)
        lev = "ASLVZZ01" if "ASLVZZ01" in v else next(x for x in v if x.startswith("ASLV") and not x.startswith("ASLVR"))
        res = "ASLVR101" if "ASLVR101" in v else None
        cols = ["time", lev] + ([res] if res else []) + [f for f in ("F" + lev, "F" + (res or "")) if f in v]
        print(name, did, cols)
        for y in range(int(y0), int(y1) + 1):
            q = ",".join(cols) + "&" + urllib.parse.quote("time>=%d-01-01T00:00:00Z" % y) + "&" + urllib.parse.quote("time<%d-01-01T00:00:00Z" % (y + 1))
            try: txt = get(B + "/tabledap/%s.csv?%s" % (did, q))
            except Exception as e: print("  ", y, "none:", e); continue
            lines = txt.splitlines(); body = lines[2:]
            d = os.path.join(data, "bodc", name.lower().replace(" ", "-")); os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "%d.csv" % y), "w") as o:
                o.write("# %s from BODC ERDDAP %s; columns %s; OGL v3.0\n" % (name, did, lines[0])); o.write("\n".join(body) + "\n")
            print("  ", y, len(body), "rows")
            time.sleep(3)
if __name__ == "__main__": main()
