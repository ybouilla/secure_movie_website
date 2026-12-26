"""Comment a pull request with a description of its changes, written by a local model."""

import os
import subprocess
from pathlib import Path

import requests

from pydantic_model import PullRequestDescription

BASE_DIR = Path(__file__).parent

MODEL = "qwen2.5:3b"
OLLAMA_URL = "http://localhost:11434/api/chat"

# written by the workflow
DIFF = Path("/tmp/pr.diff")  # what the model reads: may be cut
FULL_DIFF = Path("/tmp/full.diff")
STAT = Path("/tmp/pr.stat")


def describe(stat, diff):
    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL,
                "messages": [
                    {"role": "system", "content": (BASE_DIR / "prompt.txt").read_text()},
                    {"role": "user", "content": f"=== CHANGED FILES ===\n{stat}\n=== DIFF ===\n{diff}"},
                ],
                "format": PullRequestDescription.model_json_schema(),
                "stream": False,
                # num_predict caps the length of the answer
                "options": {"num_ctx": 8192, "num_predict": 800, "temperature": 0},
            },
            timeout=1200,
        )
    except requests.exceptions.ReadTimeout:
        print("::warning::The model did not answer in time: no description.")
        return None

    response.raise_for_status()
    result = response.json()
    print(
        f"read {result.get('prompt_eval_count')} tokens, wrote {result.get('eval_count')}, "
        f"in {result.get('total_duration', 0) / 1e9:.0f} s"
    )

    try:
        return PullRequestDescription.model_validate_json(result["message"]["content"])
    except ValueError:  # typically an answer cut off by num_predict
        print("::warning::The model's answer is not usable JSON: no description.")
        return None


def quiet(text):
    """The model repeats what is in the diff: don't let an @name there notify someone."""
    return text.replace("@", "@\u200b")


def comment_body(description, stat, truncated):
    body = ["## 🤖 What this pull request changes", "", quiet(description.summary), ""]
    body += [f"- {quiet(change)}" for change in description.changes]
    if truncated:
        body += ["", "_The diff is large: the model only read the beginning of it._"]
    body += ["", "<details><summary>Changed files</summary>", "", "```", stat.rstrip(), "```", ""]
    body += ["</details>", "", f"_Written by {MODEL}: check it against the diff._"]
    return "\n".join(body)


def main():
    diff = DIFF.read_text(errors="replace")
    if not diff.strip():
        return

    stat = STAT.read_text(errors="replace")
    description = describe(stat, diff)
    if description is None:
        return

    truncated = FULL_DIFF.stat().st_size > DIFF.stat().st_size
    subprocess.run(
        ["gh", "pr", "comment", os.environ["PR_NUMBER"], "--body-file", "-"],
        input=comment_body(description, stat, truncated),
        text=True,
        check=True,
    )


if __name__ == "__main__":
    main()
