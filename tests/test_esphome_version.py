"""Die ESPHome-Version steht nur in esphome/requirements.txt (Dependabot hebt sie dort an)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS = ROOT / "esphome" / "requirements.txt"


def test_requirements_pins_esphome():
    assert REQUIREMENTS.is_file()
    assert re.fullmatch(r"esphome==\d{4}\.\d+\.\d+\s*", REQUIREMENTS.read_text(encoding="utf-8"))


def test_no_other_pins():
    files = [*ROOT.glob(".github/workflows/*.yml"), *ROOT.glob("scripts/*.sh")]
    offenders = [
        f.relative_to(ROOT).as_posix()
        for f in files
        if re.search(r"esphome==\d|esphome/esphome:\d", f.read_text(encoding="utf-8"))
    ]
    assert offenders == []
