from pathlib import Path

from tools.check_file_size import is_checked, oversized
from tools.check_no_regex import regex_imports, violations


def test_oversized_reports_only_files_over_the_limit(tmp_path: Path) -> None:
    (tmp_path / "small.py").write_text("x = 1\n" * 3)
    (tmp_path / "big.py").write_text("x = 1\n" * 4)
    (tmp_path / "big.md").write_text("text\n" * 10)
    found = oversized(tmp_path, ["small.py", "big.py", "big.md"], max_lines=3)
    assert found == [("big.py", 4)]


def test_generated_api_types_are_not_checked() -> None:
    assert not is_checked("frontend/src/api/generated/schema.ts")
    assert is_checked("frontend/src/ui/Button.tsx")


def test_regex_imports_catch_every_form() -> None:
    source = "import re\nimport os, re as r\nfrom re import compile\nimport regex\nimport rest\n"
    assert regex_imports(source) == [1, 2, 3, 4]


def test_regex_allowed_in_validators_and_number_parsing(tmp_path: Path) -> None:
    allowed = [
        "backend/src/docuai/core/validators/eori.py",
        "backend/src/docuai/core/numbers.py",
    ]
    rejected = "backend/src/docuai/extract/x.py"
    for path in [*allowed, rejected]:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text("import re\n")
    assert violations(tmp_path, [*allowed, rejected]) == [(rejected, 1)]
