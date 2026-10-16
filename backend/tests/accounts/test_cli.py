import io

import pytest

from docuai.accounts.cli import _read_password


@pytest.mark.parametrize("line", ["s3cret-passw0rd\n", "s3cret-passw0rd\r\n", "s3cret-passw0rd"])
def test_password_from_stdin_drops_any_line_ending(
    monkeypatch: pytest.MonkeyPatch, line: str
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(line))
    assert _read_password(from_stdin=True) == "s3cret-passw0rd"
