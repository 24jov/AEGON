from __future__ import annotations

from pathlib import Path

from pydantic import SecretStr

from aegon.core.config import Settings
from aegon.services.diff import build_diff_slice, parse_unified_diff

ROOT = Path(__file__).resolve().parents[1]


def test_parse_sample_diff() -> None:
    files = parse_unified_diff((ROOT / "examples" / "sample.diff").read_text(encoding="utf-8"))
    assert [file.path for file in files] == ["app/auth.py", "requirements.txt"]
    auth = files[0]
    assert auth.status == "modified"
    assert auth.added_lines == 11
    assert auth.removed_lines == 1
    assert auth.hunk_count == 1
    assert auth.hunks[0].new_start == 1
    assert auth.hunks[0].new_count == 13


def test_added_and_deleted_files_and_renames() -> None:
    diff = """diff --git a/old.py b/new.py
similarity index 90%
rename from old.py
rename to new.py
--- a/old.py
+++ b/new.py
@@ -1 +1 @@
-old
+new
diff --git a/added.py b/added.py
new file mode 100644
--- /dev/null
+++ b/added.py
@@ -0,0 +1,2 @@
+one
+two
diff --git a/deleted.py b/deleted.py
deleted file mode 100644
--- a/deleted.py
+++ /dev/null
@@ -1,2 +0,0 @@
-one
-two
"""
    files = parse_unified_diff(diff)
    by_path = {file.path: file for file in files}
    assert by_path["new.py"].status == "renamed"
    assert by_path["added.py"].status == "added"
    assert by_path["deleted.py"].status == "removed"


def test_diff_slicing_keeps_security_file_and_reports_truncation() -> None:
    settings = Settings(
        llm_mode="mock",
        dev_api_key=SecretStr("test"),
        max_diff_chars=2_000,
        max_file_chars=800,
        max_files_per_review=5,
        cors_origins=[],
    )
    files = parse_unified_diff((ROOT / "examples" / "sample.diff").read_text(encoding="utf-8"))
    sliced = build_diff_slice(files, settings)
    assert "app/auth.py" in sliced.text
    assert sliced.files
    assert len(sliced.text) <= settings.max_diff_chars + 100
    assert sliced.context_ranges["app/auth.py"]


def test_line_allowance_uses_hunk_ranges() -> None:
    settings = Settings(llm_mode="mock", dev_api_key=SecretStr("test"), cors_origins=[])
    files = parse_unified_diff((ROOT / "examples" / "sample.diff").read_text(encoding="utf-8"))
    sliced = build_diff_slice(files, settings)
    auth = sliced.resolve_path("b/app/auth.py")
    assert auth is not None
    assert sliced.line_allowed(auth, 9)
    assert not sliced.line_allowed(auth, 99)
