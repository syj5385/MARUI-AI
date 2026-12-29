"""Private bundle reader used for upgrades of pre-v37 databases."""
import json
from pathlib import Path
from .skill_runtime import skill_package

BANK_SKILL_ID = "google-sheet-bank-account"
BANK_DIRECTORY = Path(__file__).with_name("legacy") / "google_sheet_bank_account"
BANK_PACKAGE_VERSION = 2


def bank_skill(override=None):
    # Only pre-v37 migrations and optional local integration tests use the old bundle.
    if not (BANK_DIRECTORY / "SKILL.md").is_file():
        saved = json.loads(override) if override else {}
        if saved.get("id") == BANK_SKILL_ID and saved.get("content") and saved.get("files"):
            saved.pop("package_version", None)
            return saved
        raise RuntimeError("Incomplete legacy override: restore the private skill before migration")
    defaults = skill_package(BANK_SKILL_ID, "GoogleSheetBankAccount", BANK_DIRECTORY)
    if override is None:
        return defaults
    saved = json.loads(override)
    if saved.pop("package_version", 0) >= BANK_PACKAGE_VERSION:
        return saved
    files = {item["path"]: item["content"] for item in defaults["files"]}
    custom = {item["path"]: item["content"] for item in saved["files"]}
    previous_manifest = json.loads(custom.pop("scripts.json", "{}"))
    saved["tools"] = defaults["tools"] | previous_manifest
    files.update(custom)
    saved["files"] = [{"path": path, "content": content} for path, content in files.items()]
    return saved
