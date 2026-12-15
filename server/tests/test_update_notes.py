from datetime import date
from pathlib import Path
import re


def test_update_notes_grouped_by_work_date():
    notes = (Path(__file__).resolve().parents[1] / "update.md").read_text(encoding="utf-8")
    headings = [line for line in notes.splitlines() if line.startswith("#")]
    assert headings[0] == "# LLM Server 업데이트"
    dates = []
    for heading in headings[1:]:
        if heading.startswith("### "):
            assert dates and not re.match(r"### \d{4}-\d{2}-\d{2}", heading), heading
            continue
        match = re.fullmatch(r"## (\d{4}-\d{2}-\d{2}) \(KST\)", heading)
        assert match, heading
        dates.append(date.fromisoformat(match[1]))
    assert dates and dates == sorted(set(dates), reverse=True)
