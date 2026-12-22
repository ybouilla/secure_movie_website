import os
import subprocess
from pathlib import Path

import requests

from pydantic_model import DocumentationProposal

BASE_DIR = Path(__file__).parent
REPO_ROOT = BASE_DIR.parents[1]
CONTEXT_FILES = ["README.md", "docs/architecture.md", "docs/configuration.md"]
MAX_CHARS_PER_FILE = 8_000  # the runner has no GPU: every token read costs time


def read_context():
    parts = []
    for name in CONTEXT_FILES:
        path = REPO_ROOT / name
        if path.is_file():  # docs/ does not exist on every branch
            text = path.read_text(encoding="utf-8")[:MAX_CHARS_PER_FILE]
            parts.append(f"=== FILE: {name} ===\n{text}")
    return "\n\n".join(parts)

prompt = (BASE_DIR / "prompt.txt").read_text()

MODEL = "qwen2.5:3b"
OLLAMA_URL = "http://localhost:11434/api/chat"

ALLOWED_FILES = {
    "README.md",
    "docs/configuration.md",
    "docs/architecture.md",
}


def generate_proposal():
    diff = Path("/tmp/pr.diff").read_text()

    if not diff.strip():
        return None

    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL,
                "messages": [
                    {
                        "role": "system",
                        "content": f"{prompt}\n\nThe only files you may propose: "
                        f"{', '.join(sorted(ALLOWED_FILES))}.",
                    },
                    {"role": "user", "content": f"{read_context()}\n\n=== DIFF ===\n{diff}"}
                ],
                "format": DocumentationProposal.model_json_schema(),
                "stream": False,
                # num_predict caps the length of the answer
                "options": {"num_ctx": 8192, "num_predict": 1200, "temperature": 0},
            },
            timeout=1200
        )
    except requests.exceptions.ReadTimeout:
        print("::warning::The model did not answer in time: no documentation proposal.")
        return None

    response.raise_for_status()

    result = response.json()
    print(
        f"read {result.get('prompt_eval_count')} tokens, wrote {result.get('eval_count')}, "
        f"in {result.get('total_duration', 0) / 1e9:.0f} s"
    )

    try:
        return DocumentationProposal.model_validate_json(result["message"]["content"])
    except ValueError:  # typically an answer cut off by num_predict
        print("::warning::The model's answer is not complete JSON: no documentation proposal.")
        return None


def keep_allowed_changes(proposal):
    """Drop the changes to other files: a small model often proposes source files."""
    allowed = []
    for change in proposal.changes:
        if change.file in ALLOWED_FILES:
            allowed.append(change)
        else:
            print(f"::warning::Ignored a proposal for a forbidden path: {change.file!r}")
    proposal.changes = allowed


def publish_proposal(proposal):
    if not proposal.changes:
        print("No documentation changes needed.")
        return

    body = [
        "## 🤖 AI Documentation Proposal",
        "",
        proposal.summary,
        ""
    ]

    for change in proposal.changes:
        body.extend([
            f"### `{change.file}`",
            "",
            f"**Action:** {change.action}",
            f"**Reason:** {change.reason}",
            "",
            "```markdown",
            change.content,
            "```",
            ""
        ])

    subprocess.run(
        [
            "gh", "pr", "comment",
            os.environ["PR_NUMBER"],
            "--body", "\n".join(body)
        ],
        check=True
    )


def main():
    proposal = generate_proposal()

    if proposal is None:
        return

    keep_allowed_changes(proposal)
    publish_proposal(proposal)


if __name__ == "__main__":
    main()