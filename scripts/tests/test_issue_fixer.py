import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import issue_fixer  # noqa: E402


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    (root / ".github").mkdir(parents=True)
    (root / "app.py").write_text("def add(a, b):\n    return a - b\n")
    (root / "data.json").write_text('{"a": 1}\n')
    (root / "windows.txt").write_bytes(b"one\r\ntwo\r\n")
    (root / ".github" / "ci.yml").write_text("on: push\n")
    (tmp_path / "secret").write_text("key")
    (root / "link").symlink_to(tmp_path / "secret")
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    (root / "untracked.env").write_text("TOKEN=1")
    monkeypatch.chdir(root)
    return root


def test_list_search_and_read(repo):
    assert "app.py" in issue_fixer.list_files()
    assert "untracked.env" not in issue_fixer.list_files()
    assert "app.py:2:    return a - b" in issue_fixer.search("a - b")
    assert issue_fixer.search("nothing like this") == "no match"
    assert issue_fixer.read_file("app.py", "2") == "[lines 2-2 of 2]\n    return a - b\n"


@pytest.mark.parametrize("path", ["../secret", "link", ".git/config", "untracked.env"])
def test_files_outside_the_repository_are_refused(repo, path):
    with pytest.raises(ValueError):
        issue_fixer.read_file(path)


def test_edit(repo):
    issue_fixer.edit_file("app.py", "a - b", "a + b")
    assert "return a + b" in (repo / "app.py").read_text()


def test_edit_keeps_windows_line_endings(repo):
    issue_fixer.edit_file("windows.txt", "one\ntwo", "1\n2")
    assert (repo / "windows.txt").read_bytes() == b"1\r\n2\r\n"


@pytest.mark.parametrize(
    "path, old, new, error",
    [
        ("app.py", "a - b", "a +* (", SyntaxError),
        ("data.json", "1", "", ValueError),
        ("app.py", "not there", "x", ValueError),
        ("app.py", "a", "x", ValueError),  # found twice
        (".github/ci.yml", "push", "pull_request", ValueError),
    ],
)
def test_bad_edits_are_refused_and_change_nothing(repo, path, old, new, error):
    before = (repo / path).read_bytes()
    with pytest.raises(error):
        issue_fixer.edit_file(path, old, new)
    assert (repo / path).read_bytes() == before


def tool_call(name, **arguments):
    return {"id": name, "function": {"name": name, "arguments": json.dumps(arguments)}}


def answer(**changes):
    return json.dumps({"cause": "c", "change": "d", "confidence": "low", **changes})


def test_wrong_format_is_sent_back_then_accepted():
    replies = iter(
        [
            {"content": "It is broken."},
            {"content": answer(confidence="certain")},
            {"content": f"```json\n{answer()}\n```"},
        ]
    )
    asked = []

    def ask(messages):
        asked.append(messages[-1]["content"])
        return next(replies)

    assert "**Cause:** c" in issue_fixer.fix("issue", ask)
    assert asked[1].startswith("Invalid answer") and "confidence" in asked[2]


def test_format_still_wrong_after_the_corrections():
    calls = []

    def ask(messages):
        calls.append(1)
        return {"content": "no JSON"}

    result = issue_fixer.fix("issue", ask)
    assert result.startswith("The answer did not have the expected format") and "no JSON" in result
    assert len(calls) == 1 + issue_fixer.MAX_CORRECTIONS


def test_conversation_edits_then_explains(repo):
    replies = iter(
        [
            {"tool_calls": [tool_call("read_file", path="../secret")]},
            {"tool_calls": [tool_call("edit_file", path="app.py", old="a - b", new="a + b")]},
            {"content": answer(cause="add() subtracted.")},
        ]
    )
    seen = []

    def ask(messages):
        seen[:] = messages
        return next(replies)

    assert "**Cause:** add() subtracted." in issue_fixer.fix("add is wrong", ask)
    results = [m["content"] for m in seen if m["role"] == "tool"]
    assert results[0].startswith("error: ValueError") and results[1] == "edited"
    assert "return a + b" in (repo / "app.py").read_text()


def test_conversation_is_bounded(repo):
    requests = []

    def ask(messages):
        requests.append(1)
        return {"tool_calls": [tool_call("unknown_tool")]}

    assert "Stopped" in issue_fixer.fix("loop", ask)
    assert len(requests) == issue_fixer.MAX_CALLS
