import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "pr_reviewer"))
import generate  # noqa: E402
from pydantic_model import PullRequestDescription  # noqa: E402


def file_diff(name, size):
    head = f"diff --git a/{name} b/{name}\n"
    return head + "+" * (size - len(head) - 1) + "\n"


def description(*changes):
    return PullRequestDescription(summary="s", changes=list(changes))


def test_whole_files_are_grouped_and_nothing_is_lost():
    diff = "".join(file_diff(f"f{i}", 400) for i in range(5))
    groups = generate.chunks(diff, size=1000)
    assert [g.count("diff --git") for g in groups] == [2, 2, 1]
    assert "".join(groups) == diff
    assert not generate.has_cut_file(diff, size=1000)


def test_a_file_larger_than_a_group_is_cut():
    diff = file_diff("big", 3000) + file_diff("small", 100)
    assert all(len(g) <= 1000 for g in generate.chunks(diff, size=1000))
    assert generate.has_cut_file(diff, size=1000)
    assert "b/small" in generate.chunks(diff, size=1000)[-1]


def test_each_group_is_described_then_merged(monkeypatch):
    asked = []

    def ask(system, user):
        asked.append(user)
        return description("merged" if "=== PART 1" in user else f"change {len(asked)}")

    monkeypatch.setattr(generate, "ask", ask)
    diff = file_diff("a", 8000) + file_diff("b", 8000)
    result, incomplete = generate.describe("stat", diff)
    assert result.changes == ["merged"] and not incomplete
    assert len(asked) == 3 and "b/a" in asked[0] and "b/b" in asked[1]
    assert "change 1" in asked[2] and "change 2" in asked[2]


def test_small_diff_needs_one_request(monkeypatch):
    asked = []
    monkeypatch.setattr(generate, "ask", lambda *a: asked.append(a) or description("x"))
    result, incomplete = generate.describe("stat", file_diff("a", 100))
    assert result.changes == ["x"] and not incomplete and len(asked) == 1


def test_failures_are_reported_as_incomplete(monkeypatch):
    # the second group and the merge get no answer
    answers = iter([description("a1", "a2"), None])
    monkeypatch.setattr(generate, "ask", lambda *a: next(answers))
    result, incomplete = generate.describe("stat", file_diff("a", 8000) + file_diff("b", 8000))
    assert result.changes == ["a1", "a2"] and incomplete


def test_merge_falls_back_on_all_parts(monkeypatch):
    monkeypatch.setattr(generate, "ask", lambda *a: None)
    merged = generate.merge([description(*"abcdefgh"), description("z")])
    assert len(merged.changes) == 8 and "z" in merged.changes


def test_number_of_requests_is_bounded(monkeypatch):
    asked = []
    monkeypatch.setattr(generate, "ask", lambda *a: asked.append(a) or description("x"))
    diff = "".join(file_diff(f"f{i}", 9000) for i in range(10))
    assert generate.describe("stat", diff)[1]
    assert len(asked) == generate.MAX_CHUNKS + 1
