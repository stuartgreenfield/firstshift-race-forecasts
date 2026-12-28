#!/usr/bin/env python3
"""Save tide gauge readings every day, so none are lost (R333, Stuart 28 Dec 2026 16:47).

The Environment Agency service keeps only recent weeks of readings, so a day not
saved is gone. This adds only readings newer than the last one saved.

Usage: python3 -I gauges/record_gauges.py <data folder> [<gauges.json>]
Writes <data folder>/<folder>/<YYYY-MM>.csv with lines: time_utc,value
Contains Environment Agency data licensed under the Open Government Licence v3.0.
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


def main():
    data = sys.argv[1]
    cfg = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "gauges.json")
    gauges = json.load(open(cfg))
    bad = 0
    for g in gauges:
        folder = os.path.join(data, g["folder"])
        try:
            rows = ea(g, folder) if g["source"] == "ea" else []
            save(folder, rows)
            print("%s: %d new readings, newest %s" % (g["name"], len(rows), rows[-1][0] if rows else last_saved(folder)))
        except Exception as e:
            bad += 1
            print("::warning::%s not read: %s" % (g["name"], e))
    sys.exit(1 if bad == len(gauges) else 0)


if __name__ == "__main__":
    main()
