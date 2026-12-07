from pathlib import Path

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "phase1.yml"


def test_app_checks_use_read_only_token_and_locked_installs():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "\npermissions:\n  contents: read\n" in text.replace("\r\n", "\n")
    assert "npm install" not in text
    assert "npm ci" in text
