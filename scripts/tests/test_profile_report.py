import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
import profile_report  # noqa: E402

LIB = "/venv/lib/python3.12/site-packages"
STARTUP = 'process 1:"gunicorn a;b";<module> (/repo/backend/wsgi.py:1) 5'
REQUEST = (
    f'process 2:"gunicorn";ThreadWorker.handle_request ({LIB}/gunicorn/workers/gthread.py:1);'
    "movies (/repo/backend/app.py:10)"
)
PROFILE = f"{STARTUP}\n{REQUEST};take ({LIB}/pandas/core/frame.py:3) 3\n{REQUEST} 1\nnoise\n"


def test_shares_are_of_the_request_samples():
    text = profile_report.report(PROFILE, "/repo")
    assert "4 of 9 samples" in text
    assert "| 75% | pandas |" in text and "| 25% | this project |" in text
    assert "| 100% | `movies` (backend/app.py) |" in text
    assert "wsgi.py" not in text  # startup only


def test_libraries_inside_the_project_folder_are_not_project_code():
    assert profile_report.relative("/repo/.venv/lib/site-packages/flask/app.py", "/repo") is None
    assert profile_report.library("<frozen importlib._bootstrap>", "/repo") == "Python itself"


def test_profile_without_requests():
    assert "No sample" in profile_report.report(STARTUP, "/repo")
    assert "samples: 0" in profile_report.report("", "/repo")
