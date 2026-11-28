#!/usr/bin/env python3
"""Response times with and without the nginx cache, as README badges and a job summary.

    python scripts/latency_badges.py --bypassed bypassed --cached cached --output badge-data

The two values are the `--csv` prefixes of two Locust runs of the same load: one with the nginx
cache bypassed (NO_CACHE=1), one with it on. The app's own caches (memory, memcached) are on in
both, so the difference is what the nginx cache adds.

Writes two files for https://shields.io/badges/endpoint-badge in --output:
    p95.json     95th percentile of the response time, cache on
    cache.json   that figure without -> with the nginx cache
"""
import argparse
import csv
import json
import os
import sys


def totals(prefix):
    """The "Aggregated" line of <prefix>_stats.csv: requests, median and 95th percentile (ms)."""
    path = f"{prefix}_stats.csv"
    try:
        with open(path, newline="", encoding="utf-8") as stats:
            row = next((r for r in csv.DictReader(stats) if r["Name"] == "Aggregated"), None)
        if row is None or int(row["Request Count"]) == 0:
            sys.exit(f"{path}: no request was made")
        return {"requests": int(row["Request Count"]), "median": float(row["50%"]), "p95": float(row["95%"])}
    except FileNotFoundError:
        sys.exit(f"{path} not found: did Locust run with --csv={prefix}?")


def write_badge(directory, name, label, message, color):
    with open(os.path.join(directory, f"{name}.json"), "w", encoding="utf-8") as out:
        json.dump({"schemaVersion": 1, "label": label, "message": message, "color": color}, out)


def main():
    parser = argparse.ArgumentParser(description="Latency badges from two Locust runs.")
    parser.add_argument("--bypassed", required=True, help="--csv prefix of the run that bypassed the nginx cache")
    parser.add_argument("--cached", required=True, help="--csv prefix of the run with the cache on")
    parser.add_argument("--output", default="badge-data")
    args = parser.parse_args()
    without, with_cache = totals(args.bypassed), totals(args.cached)

    os.makedirs(args.output, exist_ok=True)
    p95 = with_cache["p95"]
    write_badge(args.output, "p95", "p95 latency (CI)", f"{p95:.0f} ms",
                "brightgreen" if p95 < 200 else "yellow" if p95 < 1000 else "red")
    # the figures as they are: a cache that does not help must show too
    write_badge(args.output, "cache", "nginx cache, p95 (CI)", f"{without['p95']:.0f} → {p95:.0f} ms",
                "brightgreen" if p95 < without["p95"] else "orange")

    print("### Response times, with and without the nginx cache\n")
    print("| | requests | median (ms) | 95th percentile (ms) |\n|---|---|---|---|")
    for title, run in (("cache bypassed", without), ("cache on", with_cache)):
        print(f"| {title} | {run['requests']} | {run['median']:.0f} | {run['p95']:.0f} |")
    print("\n_Load generator and stack share one CI machine: compare the two lines and successive runs; "
          "these are not the latencies of a real deployment._")


if __name__ == "__main__":
    main()
