#!/usr/bin/env python3
"""Save tide gauge readings every day, so none are lost (R333, Stuart 28 Dec 2026 16:47).

The Environment Agency service keeps only recent weeks of readings, so a day not
saved is gone. This adds only readings newer than the last one saved.

Usage: python3 -I gauges/record_gauges.py <data folder> [<gauges.json>]
Writes <data folder>/<folder>/<YYYY-MM>.csv with lines: time_utc,value
Contains Environment Agency data licensed under the Open Government Licence v3.0.
Contains Shom REFMAR data (Licence Ouverte / Open Licence 2.0).

Backfill (env BACKFILL="<folder>:<source>:<start YYYY-MM-DD>:<end YYYY-MM-DD>"): fetch a past
stretch of one REFMAR gauge, 31 days a request, into <folder>/source<source>/<YYYY-MM>.csv.
"""
import csv, datetime as dt, glob, json, os, sys, time, urllib.request

UA = "FirstShift-Race-gauge-saver (github.com/stuartgreenfield/firstshift-race-forecasts)"


def get_json(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:  # network or server fault: try again, then give up
            err = e
            time.sleep(10 * (i + 1))
    raise err


def last_saved(folder):
    files = sorted(glob.glob(os.path.join(folder, "*.csv")))
    for f in reversed(files):
        with open(f) as fh:
            rows = [r for r in csv.reader(fh) if r and r[0] != "time_utc"]
        if rows:
            return rows[-1][0]
    return None


def save(folder, readings):
    os.makedirs(folder, exist_ok=True)
    by_month = {}
    for t, v in readings:
        by_month.setdefault(t[:7], []).append((t, v))
    for month, rows in by_month.items():
        path = os.path.join(folder, month + ".csv")
        new = not os.path.exists(path)
        with open(path, "a", newline="") as fh:
            w = csv.writer(fh)
            if new:
                w.writerow(["time_utc", "value"])
            w.writerows(rows)


def ea(g, folder):
    last = last_saved(folder)
    since = last or (dt.datetime.utcnow() - dt.timedelta(days=40)).strftime("%Y-%m-%dT%H:%M:%SZ")
    url = ("https://environment.data.gov.uk/flood-monitoring/id/measures/%s/readings?since=%s&_sorted&_limit=10000"
           % (g["measure"], since))
    items = get_json(url).get("items", [])
    out = {}
    for it in items:
        t, v = it.get("dateTime"), it.get("value")
        if t is None or not isinstance(v, (int, float)):
            continue
        if last and t <= last:
            continue
        out[t] = round(float(v), 3)
    return sorted(out.items())


def refmar_time(t):
    # "2026/10/29 12:00:00" (UTC) -> "2026-10-29T12:00:00Z"
    d, h = t.split(" ")
    return d.replace("/", "-") + "T" + h + "Z"


def refmar_get(gid, src, start, end):
    url = ("https://services.data.shom.fr/maregraphie/observation/json/%s?sources=%s&dtStart=%s&dtEnd=%s"
           % (gid, src, start, end))
    body = get_json(url)
    out = {}
    for it in body.get("data") or []:
        v = it.get("value")
        if it.get("idsource") not in (None, src, str(src)) or not isinstance(v, (int, float)):
            continue
        try:
            out[refmar_time(it["timestamp"])] = round(float(v), 3)
        except Exception:
            continue
    return out


def refmar(g, folder):
    last = last_saved(folder)
    now = dt.datetime.utcnow()
    start = dt.datetime.strptime(last, "%Y-%m-%dT%H:%M:%SZ") if last else now - dt.timedelta(days=30)
    start = max(start, now - dt.timedelta(days=30))
    out = refmar_get(g["id"], g["src"], start.strftime("%Y-%m-%dT%H:%M:%SZ"), now.strftime("%Y-%m-%dT%H:%M:%SZ"))
    return sorted((t, v) for t, v in out.items() if not last or t > last)


def merge(folder, rows):
    """add readings to the month files, in order, never twice; returns how many were new"""
    os.makedirs(folder, exist_ok=True)
    new, months = 0, {}
    for t, v in rows.items():
        months.setdefault(t[:7], {})[t] = v
    for month, got in months.items():
        path = os.path.join(folder, month + ".csv")
        old = {}
        if os.path.exists(path):
            with open(path) as fh:
                old = {r[0]: r[1] for r in csv.reader(fh) if len(r) == 2 and r[0] != "time_utc"}
        add = {t: v for t, v in got.items() if t not in old}
        if not add:
            continue
        new += len(add)
        old.update(add)
        with open(path, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["time_utc", "value"])
            w.writerows(sorted(old.items()))
    return new


def backfill(spec, gauges, data):
    folder, src, a, b = spec.split(":")
    g = next(x for x in gauges if x["folder"] == folder)
    t, end = dt.datetime.strptime(a, "%Y-%m-%d"), dt.datetime.strptime(b, "%Y-%m-%d")
    dest = os.path.join(data, folder, "source" + src)
    total = 0
    while t < end:
        u = min(t + dt.timedelta(days=31), end)
        rows = refmar_get(g["id"], int(src), t.strftime("%Y-%m-%dT00:00:00Z"), (u - dt.timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ"))
        got = len(rows)
        rows = merge(dest, rows)   # 29 Dec 2026: an older stretch may be fetched after a newer one (before, readings older than the newest saved were dropped)
        total += rows
        print("%s source %s %s to %s: %d readings, %d new" % (g["name"], src, t.date(), u.date(), got, rows))
        t = u
        time.sleep(2)
    print("backfill total", total)


def main():
    data = sys.argv[1]
    cfg = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "gauges.json")
    gauges = json.load(open(cfg))
    if os.environ.get("BACKFILL"):
        bad = 0
        for spec in os.environ["BACKFILL"].split(","):   # several stretches, commas between; one that fails does not lose the others
            try:
                backfill(spec.strip(), gauges, data)
            except Exception as e:
                bad += 1
                print("::warning::backfill %s stopped: %s" % (spec, e))
        sys.exit(1 if bad else 0)
    bad = 0
    for g in gauges:
        if g.get("backfill_only"):
            continue
        folder = os.path.join(data, g["folder"])
        try:
            rows = {"ea": ea, "refmar": refmar}[g["source"]](g, folder)
            save(folder, rows)
            print("%s: %d new readings, newest %s" % (g["name"], len(rows), rows[-1][0] if rows else last_saved(folder)))
        except Exception as e:
            bad += 1
            print("::warning::%s not read: %s" % (g["name"], e))
    sys.exit(1 if bad == len(gauges) else 0)


if __name__ == "__main__":
    main()
