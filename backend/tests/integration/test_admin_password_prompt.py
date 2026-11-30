"""`admin create`, `admin reset-password` and `profile add` with `--password-file -`: at a terminal
the password is asked without echo and twice; from a pipe it is read as it always was."""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest

from shelfhold.config import Settings
from shelfhold.interfaces.cli.admin import PasswordMismatchError, _read_password
from tests.auth_env import PASSWORD, db_rows, run_cli


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


def typed(monkeypatch: pytest.MonkeyPatch, *answers: str) -> list[str]:
    """A terminal on stdin, and `getpass` answering from `answers`; returns the prompts shown."""
    prompts: list[str] = []
    replies = iter(answers)

    def fake(prompt: str = "") -> str:
        prompts.append(prompt)
        return next(replies)

    monkeypatch.setattr(sys, "stdin", Terminal("never read\n"))
    monkeypatch.setattr("getpass.getpass", fake)
    return prompts


@pytest.mark.req("EF-USR-021")
def test_a_terminal_is_asked_twice_without_echo(monkeypatch: pytest.MonkeyPatch) -> None:
    prompts = typed(monkeypatch, "a long enough phrase", "a long enough phrase")
    assert _read_password("-") == "a long enough phrase"
    nb = "\u202f"  # the catalog puts a narrow no-break space before a colon
    assert prompts == [f"Mot de passe{nb}: ", f"Confirmez le mot de passe{nb}: "]


@pytest.mark.req("EF-USR-021")
def test_two_different_typings_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    typed(monkeypatch, "one phrase here", "another phrase")
    with pytest.raises(PasswordMismatchError):
        _read_password("-")


@pytest.mark.req("EF-USR-021")
def test_a_pipe_is_read_as_before_and_a_file_too(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("from a pipe\nsecond line\n"))
    monkeypatch.setattr("getpass.getpass", lambda *_: pytest.fail("a pipe must not prompt"))
    assert _read_password("-") == "from a pipe"
    secret = tmp_path / "p"
    secret.write_text("from a file\n", encoding="utf-8")
    assert _read_password(str(secret)) == "from a file"


def users(settings: Settings) -> list[str]:
    return [str(r[0]) for r in db_rows(settings, "SELECT username FROM user ORDER BY username")]


@pytest.mark.req("EF-USR-021")
def test_create_and_reset_ask_at_a_terminal(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    from shelfhold.infrastructure.migrate import migrate

    migrate(settings)
    typed(monkeypatch, PASSWORD, PASSWORD)
    code = run_cli(monkeypatch, settings, "admin", "create", "--username", "owner",
                   "--password-file", "-")  # fmt: skip
    assert code == 0, capsys.readouterr()
    assert users(settings) == ["owner"]
    typed(monkeypatch, PASSWORD + "x", PASSWORD + "x")
    assert run_cli(monkeypatch, settings, "admin", "reset-password", "--username", "owner",
                   "--password-file", "-") == 0  # fmt: skip


@pytest.mark.req("EF-USR-021")
def test_a_mismatch_makes_no_account(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    from shelfhold.infrastructure.migrate import migrate

    migrate(settings)
    typed(monkeypatch, PASSWORD, PASSWORD + "different")
    code = run_cli(monkeypatch, settings, "admin", "create", "--username", "owner",
                   "--password-file", "-")  # fmt: skip
    assert code != 0
    assert "pas identiques" in capsys.readouterr().err
    assert users(settings) == []
