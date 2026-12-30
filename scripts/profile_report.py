"""Turn a py-spy profile into a short Markdown report: where the server spends its time.

The profile is made with `py-spy record --format raw --function --full-filenames`: one line per
call stack, "frame;frame;frame count", where a frame is "name (file:line)".
"""

import argparse
import re
from collections import Counter
from pathlib import Path

TOP = 10
FRAME = re.compile(r"^(?P<name>.+) \((?P<file>.+?)(?::\d+)?\)$")


def read_stacks(text):
    """[([(name, file), ...], samples)], root first. The "process ..." frames are dropped."""
    stacks = []
    for line in text.splitlines():
        stack, _, count = line.rpartition(" ")
        if not stack or not count.isdigit():
            continue
        frames = [FRAME.match(f) for f in stack.split(";") if not f.startswith("process ")]
        stacks.append(([(m["name"], m["file"]) for m in frames if m], int(count)))
    return stacks


def relative(file, root):
    """The path inside the project, or None for Python and the libraries."""
    if not file.startswith(f"{root}/") or "site-packages" in file or "/.venv/" in file:
        return None
    return file[len(root) + 1 :]


def library(file, root):
    if relative(file, root):
        return "this project"
    found = re.search(r"site-packages/([^/]+?)(?:\.py)?(?:/|$)", file)
    return found[1] if found else "Python itself"


def table(title, counter, total):
    rows = [f"| {samples / total:.0%} | {what} |" for what, samples in counter.most_common(TOP)]
    return ["", f"**{title}**", "", "| Share | |", "|---|---|", *rows]


def report(text, root):
    stacks = read_stacks(text)
    total = sum(samples for _, samples in stacks)
    # only the samples taken while answering a request: the rest is mostly imports and startup
    requests = [
        (frames, samples)
        for frames, samples in stacks
        if any(name.endswith("handle_request") for name, _ in frames)
    ]
    served = sum(samples for _, samples in requests)
    lines = ["## Profile under load", ""]
    if not served:
        return "\n".join([*lines, f"No sample while serving a request (samples: {total})."]) + "\n"

    by_library, own, project = Counter(), Counter(), Counter()
    for frames, samples in requests:
        name, file = frames[-1]
        by_library[library(file, root)] += samples
        own[f"`{name}` ({library(file, root)})"] += samples
        in_project = {(n, relative(f, root)) for n, f in frames if relative(f, root)}
        for n, path in in_project:  # once per stack, even with recursion
            project[f"`{n}` ({path})"] += samples

    lines.append(
        f"{served} of {total} samples were taken while answering requests, the others mostly at "
        "startup. The shares below are of the request samples."
    )
    lines += table("Where the time is spent", by_library, served)
    lines += table("Project functions, including what they call", project, served)
    lines += table("Functions busy themselves", own, served)
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("--root", default=Path.cwd(), type=Path, help="the project folder")
    args = parser.parse_args()
    print(report(args.profile.read_text(errors="replace"), str(args.root.resolve())), end="")


if __name__ == "__main__":
    main()
