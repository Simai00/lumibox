"""Tests für scripts/tag-summary.sh (Hinweis fürs Update aus einem annotierten Tag)."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "tag-summary.sh"


def _git(repo, *args):
    subprocess.run(
        ["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def _repo(tmp_path):
    _git(tmp_path, "init", "-q")
    (tmp_path / "f").write_text("x")
    _git(tmp_path, "add", "f")
    _git(tmp_path, "commit", "-q", "-m", "commit-text")
    return tmp_path


def _summary(repo, tag):
    return subprocess.run(
        ["bash", str(SCRIPT), tag], cwd=repo, capture_output=True, text=True
    )


def test_annotated_tag_subject(tmp_path):
    repo = _repo(tmp_path)
    _git(repo, "tag", "-a", "v1.0.0", "-m", "Sicherheitsupdate (ESPHome 2026.11.3)")

    result = _summary(repo, "v1.0.0")

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "Sicherheitsupdate (ESPHome 2026.11.3)"


def test_lightweight_tag_empty(tmp_path):
    repo = _repo(tmp_path)
    _git(repo, "tag", "v1.0.1")

    result = _summary(repo, "v1.0.1")

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ""
