import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
import answer_question as aq  # noqa: E402

CACHE = "docs/a.md > Caching"


def reply(**changes):
    return json.dumps({"answered": True, "answer": "60 s.", "sources": [CACHE], **changes})


def test_documentation_is_split_by_heading_but_not_inside_code(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text("intro\n## Caching\n```sh\n# a comment\n```\n")
    sections = aq.documentation(tmp_path)
    assert list(sections) == ["docs/a.md > introduction", CACHE]
    assert "# a comment" in sections[CACHE]


def test_related_sections_are_selected_within_the_budget():
    sections = {CACHE: "nginx cache lasts 60 seconds", "b > Podman": "rootless containers"}
    assert list(aq.select(sections, "How long is the nginx cache?")) == [CACHE]
    assert aq.select(sections, "zebra") == {}
    assert aq.select(sections, "nginx cache", budget=30) == {CACHE: "nginx cach"}


def test_invented_source_is_sent_back():
    replies = iter([reply(sources=["docs/none.md > x"]), reply()])
    asked = []

    def ask(messages):
        asked.append(messages[-1]["content"])
        return next(replies)

    answer = aq.draft("q", {CACHE: "t"}, ask)
    assert answer.sources == [CACHE] and "unknown sections" in asked[1]


def test_answer_without_source_or_format_is_refused():
    assert aq.draft("q", {CACHE: "t"}, lambda m: reply(sources=[])) is None
    assert aq.draft("q", {CACHE: "t"}, lambda m: "no JSON") is None


def run_main(tmp_path, monkeypatch, content):
    (tmp_path / "README.md").write_text("## Caching\nThe cache lasts 60 seconds.\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ISSUE_TITLE", "How long is the cache?")
    monkeypatch.setenv("DRAFT_FILE", str(tmp_path / "draft"))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
    monkeypatch.setattr(aq, "api_ask", lambda messages: content)
    aq.main()
    return (tmp_path / "summary").read_text()


def test_draft_is_written_when_answered(tmp_path, monkeypatch):
    summary = run_main(tmp_path, monkeypatch, reply(sources=["README.md > Caching"]))
    assert "60 s." in summary and "README.md > Caching" in (tmp_path / "draft").read_text()


def test_nothing_to_publish_when_not_answered(tmp_path, monkeypatch):
    summary = run_main(tmp_path, monkeypatch, reply(answered=False, sources=[], answer="No info"))
    assert "does not answer" in summary and not (tmp_path / "draft").exists()
