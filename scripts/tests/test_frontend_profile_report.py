import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
import frontend_profile_report as fp  # noqa: E402

# line 0: column 0 comes from source 0, column 4 from source 1 ("IACA" = column +4, source +1)
MAP = {
    "sources": ["webpack://app/./src/App.js", "webpack://app/./node_modules/react-dom/x.js"],
    "mappings": "AAAA,ICAA",
}


def frame(name, column, url="http://h/static/js/main.js"):
    return {"functionName": name, "url": url, "lineNumber": 0, "columnNumber": column}


def cpu(*frames):
    return {
        "nodes": [{"id": i, "callFrame": f} for i, f in enumerate(frames)],
        "samples": list(range(len(frames))),
        "timeDeltas": [3000] * len(frames),
    }


def test_positions_are_mapped_back_to_sources():
    maps = {"main.js": fp.SourceMap(MAP)}
    assert fp.origin(frame("render", 2), maps) == ("src/App.js", "`render` (src/App.js)")
    assert fp.origin(frame("commit", 9), maps)[0] == "react-dom"
    assert fp.origin(frame("push", 0, url=""), maps) == ("browser and others", "push")


def test_report_leaves_idle_time_out():
    step = {
        "name": "Scroll",
        "ms": 120,
        "longTasks": [60.0, 90.0],
        "cpu": cpu(frame("render", 0), frame("commit", 4), frame("(idle)", 0, url="")),
    }
    text = fp.report({"interactions": [step]}, {"main.js": fp.SourceMap(MAP)})
    assert "| Scroll | 120 ms | 6 ms | 2 (90 ms) |" in text
    assert "| 50% | react-dom |" in text and "| 3.0 ms | `render` (src/App.js) |" in text


def test_report_without_source_maps_says_so():
    step = {"name": "Open", "ms": 1, "longTasks": [], "cpu": cpu(frame("f", 0))}
    assert "No source map" in fp.report({"interactions": [step]}, {})
