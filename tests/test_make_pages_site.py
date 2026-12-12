"""Tests für scripts/make-pages-site.sh (Pages-Seite mit stabilem und Beta-Manifest)."""

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "make-pages-site.sh"


def _run(*args):
    return subprocess.run(
        ["bash", str(SCRIPT), *map(str, args)],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )


def _bin(tmp_path, name, content):
    path = tmp_path / name
    path.write_bytes(content)
    return path


def _manifest(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_stable_release_fills_both_channels(tmp_path):
    site = tmp_path / "site"
    ota = _bin(tmp_path, "s.bin", b"stable")

    result = _run(site, "0.2.6", ota, "https://example/r/v0.2.6", "")

    assert result.returncode == 0, result.stderr
    assert (site / "index.html").is_file()
    for channel in (site / "firmware", site / "firmware" / "beta"):
        assert _manifest(channel / "manifest.json")["version"] == "0.2.6"
        assert (channel / "lumibox-0.2.6.ota.bin").read_bytes() == b"stable"


def test_beta_release_keeps_stable(tmp_path):
    site = tmp_path / "site"
    beta = _bin(tmp_path, "b.bin", b"beta")
    stable = _bin(tmp_path, "s.bin", b"stable")

    result = _run(
        site, "0.2.7-beta.1", beta, "https://example/r/v0.2.7-beta.1", "",
        "0.2.6", stable, "https://example/r/v0.2.6", "",
    )

    assert result.returncode == 0, result.stderr
    assert _manifest(site / "firmware" / "manifest.json")["version"] == "0.2.6"
    assert (site / "firmware" / "lumibox-0.2.6.ota.bin").read_bytes() == b"stable"
    assert _manifest(site / "firmware" / "beta" / "manifest.json")["version"] == "0.2.7-beta.1"
    assert (site / "firmware" / "beta" / "lumibox-0.2.7-beta.1.ota.bin").read_bytes() == b"beta"
    assert not (site / "firmware" / "beta" / "lumibox-0.2.6.ota.bin").exists()


def test_beta_without_stable_fails(tmp_path):
    site = tmp_path / "site"
    beta = _bin(tmp_path, "b.bin", b"beta")

    result = _run(site, "0.2.7-beta.1", beta, "https://example/r", "")

    assert result.returncode != 0
    assert not site.exists()


def test_beta_with_missing_stable_bin_fails(tmp_path):
    site = tmp_path / "site"
    beta = _bin(tmp_path, "b.bin", b"beta")

    result = _run(
        site, "0.2.7-beta.1", beta, "https://example/r", "",
        "0.2.6", tmp_path / "fehlt.bin", "https://example/r/v0.2.6", "",
    )

    assert result.returncode != 0
    assert not site.exists()


def test_stable_with_extra_args_fails(tmp_path):
    site = tmp_path / "site"
    ota = _bin(tmp_path, "s.bin", b"stable")

    result = _run(site, "0.2.6", ota, "https://example/r", "", "0.2.5", ota, "https://x", "")

    assert result.returncode != 0
    assert not site.exists()


def test_summary_passed_through(tmp_path):
    site = tmp_path / "site"
    ota = _bin(tmp_path, "s.bin", b"stable")
    text = "Sicherheitsupdate (ESPHome 2026.11.3)"

    assert _run(site, "0.2.6", ota, "https://example/r", text).returncode == 0
    assert _manifest(site / "firmware" / "manifest.json")["builds"][0]["ota"]["summary"] == text

    other = tmp_path / "other"
    assert _run(other, "0.2.6", ota, "https://example/r", "").returncode == 0
    assert "summary" not in _manifest(other / "firmware" / "manifest.json")["builds"][0]["ota"]
