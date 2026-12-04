"""The setup code in the log (admin lot 4): a new instance with no administrator and no setup
secret in its compose writes a one-time code to its log, once, and asks for it on the first-run
page. The code stays in memory, a restart makes a new one, and the first account spends it."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
import structlog
from pydantic import SecretStr

from shelfhold.config import Settings
from shelfhold.identity.application.setup_code import SETUP_CODE_LENGTH, SetupCode
from shelfhold.infrastructure.logging import (
    configure_logging,
    log_setup_code,
    register_secret_value,
)
from tests.auth_env import PASSWORD, AuthEnv, auth_env, db_dump, db_rows

COMPOSE_TOKEN = "synthetic-setup-token-0123456789abcdef"  # noqa: S105 - throwaway test value
NNBSP = chr(0x202F)  # the typography of the catalog, applied to its text (ENF-I18N-003)
STATUS = "/api/v1/setup/status"
ROUTE = "/api/v1/setup/admin"


def body(code: str, username: str = "owner") -> dict[str, str]:
    return {"username": username, "password": PASSWORD, "setup_token": code}


def setup_lines(captured: str) -> list[dict[str, object]]:
    lines = [json.loads(x) for x in captured.splitlines() if x.startswith("{")]
    return [x for x in lines if x.get("event") == "setup.code"]


@pytest.fixture
def started(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> Iterator[tuple[AuthEnv, str, str]]:
    """A new instance, no secret in the compose; the code read in the log like a person would."""
    configure_logging(level="INFO", log_format="json")
    settings = settings.model_copy(update={"public_url": "https://books.example.org"})
    with auth_env(monkeypatch, settings, with_admin=False) as env:
        out = capsys.readouterr().out
        lines = setup_lines(out)
        assert len(lines) == 1, out
        yield env, str(lines[0]["setup_code"]), out


@pytest.mark.req("EF-UX-001", "ENF-SEC-008")
def test_the_code_is_written_once_in_plain_words_and_not_scrubbed(
    started: tuple[AuthEnv, str, str],
) -> None:
    env, code, out = started
    assert len(code) == SETUP_CODE_LENGTH and code.isalnum()
    (line,) = setup_lines(out)
    assert line["message"] == (
        "Pour créer le premier compte, ouvrez https://books.example.org/assistant/compte "
        f"et collez ce code{NNBSP}: {code}"
    )
    assert out.count(code) == 2  # the field and the sentence, nowhere else
    assert env.client.get(STATUS).json() == {
        "needs_admin": True,
        "token_configured": False,
        "code_in_logs": True,
        "language": "fr",
    }


@pytest.mark.req("ENF-I18N-001", "EF-UX-001")
def test_the_code_is_announced_in_the_language_of_the_instance(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    """The line is read by the person who installs the instance: it speaks the language of the
    instance, not a hard-coded French."""
    configure_logging(level="INFO", log_format="json")
    english = settings.model_copy(update={"language": "en"})
    with auth_env(monkeypatch, english, with_admin=False):
        (line,) = setup_lines(capsys.readouterr().out)
        assert str(line["message"]).startswith(
            "To create the first account, open the /assistant/compte page of Shelfhold"
        )


@pytest.mark.req("EF-UX-001", "ENF-SEC-008")
def test_the_code_makes_the_first_account_once_and_is_spent(
    started: tuple[AuthEnv, str, str],
) -> None:
    env, code, _ = started
    made = env.client.post(ROUTE, json=body(code))
    assert made.status_code == 201, made.text
    assert env.client.get("/api/v1/me").json()["role"] == "admin"
    assert env.client.get(STATUS).json() == {
        "needs_admin": False,
        "token_configured": False,
        "code_in_logs": False,
        "language": "fr",
    }
    again = env.other_client("10.0.0.9").post(ROUTE, json=body(code, "second"))
    assert again.status_code == 409 and again.json()["code"] == "setup_closed"
    assert [str(r[0]) for r in db_rows(env.settings, "SELECT username FROM user")] == ["owner"]


@pytest.mark.req("EF-UX-001", "ENF-SEC-008")
def test_a_wrong_code_makes_nothing_and_is_throttled(started: tuple[AuthEnv, str, str]) -> None:
    env, code, _ = started
    wrong = code[:-1] + ("A" if code[-1] != "A" else "B")
    codes = [env.client.post(ROUTE, json=body(wrong)).status_code for _ in range(14)]
    assert codes[:10] == [403] * 10, codes
    assert 429 in codes[10:], codes
    assert env.client.post(ROUTE, json=body(code)).status_code == 429  # a throttled try waits
    assert db_rows(env.settings, "SELECT 1 FROM user") == []


@pytest.mark.req("EF-UX-001", "ENF-SEC-008")
def test_an_account_made_by_the_host_spends_the_code(started: tuple[AuthEnv, str, str]) -> None:
    env, code, _ = started
    from tests.auth_env import create_admin

    assert create_admin(pytest.MonkeyPatch(), env.settings) == 0
    answer = env.client.post(ROUTE, json=body(code))
    assert answer.status_code == 409 and answer.json()["code"] == "setup_closed"
    assert env.client.get(STATUS).json()["code_in_logs"] is False


@pytest.mark.req("EF-UX-001", "ENF-SEC-008")
def test_nothing_of_the_code_is_kept_on_disk(
    started: tuple[AuthEnv, str, str],
) -> None:
    env, code, _ = started
    assert env.client.post(ROUTE, json=body(code)).status_code == 201
    assert code not in db_dump(env.settings)
    for path in Path(env.settings.data_dir).rglob("*"):
        if path.is_file() and path.stat().st_size < 5_000_000:
            assert code.encode() not in path.read_bytes(), path


@pytest.mark.req("EF-UX-001", "ENF-SEC-008")
def test_the_secret_of_the_compose_comes_first_and_no_code_is_written(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    configure_logging(level="INFO", log_format="json")
    composed = settings.model_copy(update={"setup_token": SecretStr(COMPOSE_TOKEN)})
    with auth_env(monkeypatch, composed, with_admin=False) as env:
        assert setup_lines(capsys.readouterr().out) == []
        assert env.client.get(STATUS).json()["code_in_logs"] is False
        assert env.client.post(ROUTE, json=body("x" * 32)).status_code == 403
        assert env.client.post(ROUTE, json=body(COMPOSE_TOKEN)).status_code == 201


@pytest.mark.req("EF-UX-001", "ENF-SEC-008")
def test_a_restart_makes_a_new_code_and_the_old_one_is_dead(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    configure_logging(level="INFO", log_format="json")
    codes = []
    for _ in range(2):
        with auth_env(monkeypatch, settings, with_admin=False) as env:
            codes.append(str(setup_lines(capsys.readouterr().out)[0]["setup_code"]))
            if len(codes) == 2:
                assert env.client.post(ROUTE, json=body(codes[0])).status_code == 403
                assert env.client.post(ROUTE, json=body(codes[1])).status_code == 201
    assert codes[0] != codes[1]


@pytest.mark.req("ENF-SEC-008")
def test_the_scrubber_spares_the_setup_code_line_and_nothing_else(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Even when the value is a known secret (registered), the line that announces the setup code
    keeps it: it is the one secret written to the log on purpose. The same value in any other
    event, or in any other field of that event, stays masked."""
    configure_logging(level="INFO", log_format="json")
    value = "Zq7" * 10 + "Ab"
    register_secret_value(value)
    log_setup_code(value, address="https://books.example.org/")
    structlog.get_logger().info("something.else", setup_code=value, message=value)
    structlog.get_logger().warning("setup.code", setup_code=value, other=value)
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith("{")]
    kept, elsewhere, other_field = lines
    assert kept["setup_code"] == value and value in str(kept["message"])
    assert "books.example.org/assistant/compte" in str(kept["message"])
    assert elsewhere["setup_code"] == "***" and elsewhere["message"] == "***"
    assert other_field["setup_code"] == value and other_field["other"] == "***"


@pytest.mark.req("ENF-SEC-008")
def test_the_code_object_compares_in_constant_time_and_clears() -> None:
    holder = SetupCode()
    assert not holder.matches("") and holder.current() is None
    code = holder.issue()
    assert holder.matches(code) and not holder.matches(code + "x")
    other = holder.issue()
    assert other != code and not holder.matches(code)
    holder.clear()
    assert not holder.matches(other) and not holder.active()
    assert re.fullmatch(r"[A-Za-z0-9]+", code)
