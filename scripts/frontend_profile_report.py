"""Turn the profile of the front-end interactions into a short Markdown report.

The profile comes from frontend/profile/interactions.profile.js. Chrome reports positions in the
minified bundles: the source maps of the build give back the file they come from. Build with
`npm run build -- --profile` to keep readable function names.
"""

import argparse
import json
from bisect import bisect_right
from collections import Counter
from pathlib import Path

from bundle_report import decode_vlq, package_of

TOP = 10
BUILD = Path(__file__).resolve().parents[1] / "frontend" / "build" / "static" / "js"
IDLE = {"(idle)", "(program)", "(root)"}


class SourceMap:
    """Which source file a position of a minified file was compiled from (all 0-based)."""

    def __init__(self, data):
        self.sources = data["sources"]
        self.lines = []  # per generated line: (columns, source indexes)
        source = 0
        for line in data["mappings"].split(";"):
            column, columns, indexes = 0, [], []
            for segment in filter(None, line.split(",")):
                fields = decode_vlq(segment)
                column += fields[0]
                if len(fields) >= 4:
                    source += fields[1]
                columns.append(column)
                indexes.append(source if len(fields) >= 4 else None)
            self.lines.append((columns, indexes))

    def source_of(self, line, column):
        if not 0 <= line < len(self.lines):
            return None
        columns, indexes = self.lines[line]
        found = bisect_right(columns, column) - 1
        return None if found < 0 or indexes[found] is None else self.sources[indexes[found]]


def load_maps(folder):
    return {
        path.name.removesuffix(".map"): SourceMap(json.loads(path.read_text(encoding="utf-8")))
        for path in Path(folder).glob("*.js.map")
    }


def origin(frame, maps):
    """(group, label) of one function: "src/App.js" or a package, and "name (where)"."""
    name = frame["functionName"] or "(anonymous)"
    if name == "(garbage collector)":
        return "garbage collector", name
    source_map = maps.get(frame["url"].rsplit("/", 1)[-1])
    source = source_map and source_map.source_of(frame["lineNumber"], frame["columnNumber"])
    if not source:
        return "browser and others", name
    group = package_of(source)
    if group == "(app code: src/)":
        group = "src/" + source.rsplit("src/", 1)[-1]
    return group, f"`{name}` ({group})"


def busy_time(cpu, maps):
    """Milliseconds spent in each function itself: [(group, label, ms)]."""
    frames = {node["id"]: node["callFrame"] for node in cpu["nodes"]}
    spent = Counter()
    for node, microseconds in zip(cpu["samples"], cpu["timeDeltas"], strict=False):
        spent[node] += max(microseconds, 0) / 1000
    return [
        (*origin(frames[node], maps), ms)
        for node, ms in spent.items()
        if frames[node]["functionName"] not in IDLE
    ]


def report(profile, maps):
    lines = [
        "## Front-end profile",
        "",
        "| Action | Until on screen | JavaScript busy | Long tasks (longest) |",
        "|---|---|---|---|",
    ]
    groups, own = Counter(), Counter()
    for step in profile["interactions"]:
        busy = busy_time(step["cpu"], maps)
        for group, label, ms in busy:
            groups[group] += ms
            if group.startswith("src/"):
                own[label] += ms
        tasks = step["longTasks"]
        longest = f"{len(tasks)} ({max(tasks):.0f} ms)" if tasks else "none"
        total = sum(ms for *_, ms in busy)
        lines.append(f"| {step['name']} | {step['ms']} ms | {total:.0f} ms | {longest} |")

    everything = sum(groups.values()) or 1
    lines += ["", "**Where the busy time goes (all actions)**", "", "| Share | |", "|---|---|"]
    lines += [f"| {ms / everything:.0%} | {group} |" for group, ms in groups.most_common(TOP)]
    if own:
        lines += ["", "**Busiest functions of the app**", "", "| Time | |", "|---|---|"]
        lines += [f"| {ms:.1f} ms | {label} |" for label, ms in own.most_common(TOP)]
    if not maps:
        lines += ["", "_No source map found: functions could not be located._"]
    lines += ["", "_One run on a shared machine: compare large differences only._"]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("--build", type=Path, default=BUILD)
    args = parser.parse_args()
    profile = json.loads(args.profile.read_text(encoding="utf-8"))
    print(report(profile, load_maps(args.build)), end="")


if __name__ == "__main__":
    main()
