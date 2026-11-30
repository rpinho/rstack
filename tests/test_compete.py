import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import runpy
import shlex
import sys

import pytest


REPO = Path(__file__).resolve().parents[1]
TOOLS = REPO / "rstack/tools"
HTML = REPO / "tests/fixtures/compete/lts-contributors.html"
FAKE_TOOL = """#!/usr/bin/env python3
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from unittest.mock import patch

tool = Path(sys.argv[0]).name
args = sys.argv[1:]
state = Path(os.environ["FAKE_STATE"])
with (state / "calls").open("a") as log:
    print(json.dumps([tool, *args]), file=log)
sessions = state / "sessions"
if tool == "tmux":
    live = sessions.read_text().splitlines()
    if args[0] == "has-session":
        sys.exit(args[2].removeprefix("=") not in live)
    if args[0] == "list-sessions":
        print("\\n".join(live))
    if args[0] == "new-session":
        sessions.write_text("\\n".join([*live, args[3]]))
    if args[0] == "kill-session":
        live.remove(args[2].removeprefix("="))
        sessions.write_text("\\n".join(live))
elif tool == "cp":
    assert args[0] == "-cR"
    shutil.copytree(args[1], args[2])
elif tool == "clean-room":
    assert args[0] == "--root" and args[2] == "--"
    sys.exit(subprocess.call(args[3:]))
elif tool in ("codex", "claude"):
    state_file = state / "runs"
    runs = json.loads(state_file.read_text())
    runs.append([tool, os.getcwd(), os.environ["OMA_AGENT"], os.environ["OMA_MODEL"],
                 os.environ["CLEAN_ROOM_PATH"], args])
    state_file.write_text(json.dumps(runs))
    outputs = json.loads(os.environ.get("FAKE_OUTPUTS", '[""]'))
    print(outputs[len(runs) - 1], file=sys.stderr)
    if len(runs) == len(outputs):
        (state / "STOP").touch()
    sys.exit(1 if outputs[len(runs) - 1] else 0)
elif tool == "gh":
    print(os.environ.get("FAKE_GH_COUNT", ""))
elif tool == "compete-status-lts":
    with Path(os.environ["BOARD_FIXTURE"]).open("rb") as response:
        with patch("urllib.request.urlopen", return_value=response):
            runpy.run_path(os.environ["LTS_ADAPTER"], run_name="__main__")
"""


@pytest.fixture
def venue(tmp_path, monkeypatch):
    home = tmp_path / "home"
    repo = home / "dev/open-math-agents"
    repo.mkdir(parents=True)
    (repo / "proof.lean").write_text("-- fixture")
    root = tmp_path / "venue state"
    directory = root / "lts-compete"
    directory.mkdir(parents=True)
    (directory / "PROMPT.md").write_text("Follow the venue loop.\n")
    (directory / "sessions").write_text("")
    (directory / "runs").write_text("[]")
    (directory / "calls").write_text("")
    config = json.loads((REPO / "examples/compete/lts/venue.json").read_text())
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    script = fake_bin / "fake"
    script.write_text(FAKE_TOOL)
    script.chmod(0o755)
    for name in ("tmux", "cp", "clean-room", "codex", "claude", "tell-general", "compete-status-lts", "gh"):
        (fake_bin / name).symlink_to(script)
    monkeypatch.setenv("PATH", f"{fake_bin}:{os.environ['PATH']}")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("COMPETE_ROOT", str(root))
    monkeypatch.setenv("FAKE_STATE", str(directory))
    monkeypatch.setenv("BOARD_FIXTURE", str(HTML))
    monkeypatch.setenv("LTS_ADAPTER", str(TOOLS / "compete-status-lts"))
    main = runpy.run_path(str(TOOLS / "compete"))["main"]

    def cli(*args):
        (directory / "venue.json").write_text(json.dumps(config))
        monkeypatch.setattr(sys, "argv", ["compete", *args])
        return main()

    def calls(tool):
        return [args for name, *args in map(json.loads, (directory / "calls").read_text().splitlines())
                if name == tool]

    return directory, config, main.__globals__, cli, calls


def test_start_now_skips_existing_and_stop_controls_only_venue(venue, monkeypatch, capsys):
    directory, config, runner, cli, calls = venue
    config["start_at"] = "2099-11-29T23:00:00Z"
    monkeypatch.setitem(runner, "sleep", lambda _: pytest.fail("--now must skip waiting"))
    sessions = directory / "sessions"
    sessions.write_text("lts-a1\nother-lts-a1")
    assert cli("start", "lts", "--now") == 0
    assert cli("start", "lts", "--now") == 0
    starts = [args for args in calls("tmux") if args[0] == "new-session"]
    assert [args[3] for args in starts] == ["lts-a2", "lts-s1", "lts-s2", "lts-status"]
    assert [shlex.split(args[4])[-3:] for args in starts[:3]] == [
        ["agent", "lts", name] for name in ("a2", "s1", "s2")
    ]
    assert shlex.split(starts[-1][4])[-2:] == ["watch", "lts"]
    assert shlex.split(starts[-1][4])[1] == f"COMPETE_ROOT={directory.parent}"
    assert (directory / "run.log").read_text().count("started ") == 2
    (directory / "venue.json").write_text("{")
    monkeypatch.setattr(sys, "argv", ["compete", "stop", "lts"])
    assert runner["main"]() == 0
    assert "lts-a1" in sessions.read_text().splitlines()
    assert cli("start", "lts", "--now") == 1
    assert "Remove it to start" in capsys.readouterr().err
    assert cli("stop", "lts", "--now") == 0
    assert sessions.read_text() == "other-lts-a1"


@pytest.mark.parametrize("iso", [False, True])
def test_scheduled_start_waits_and_rechecks_stop(venue, monkeypatch, iso):
    directory, config, runner, cli, calls = venue
    scheduled = runner["start_time"]("23:00")
    if iso:
        config["start_at"] = scheduled.isoformat()
    else:
        assert scheduled.astimezone().strftime("%H:%M") == "23:00"
        assert scheduled.astimezone().date() == datetime.now().date()
    monkeypatch.setitem(runner, "utc_now", lambda: scheduled - timedelta(seconds=8))

    def sleep(seconds):
        assert seconds == 8
        (directory / "STOP").touch()

    monkeypatch.setitem(runner, "sleep", sleep)
    assert cli("start", "lts") == 1
    assert not calls("tmux")


def test_agent_recreates_room_and_loops_until_stop(venue, monkeypatch):
    directory, config, runner, cli, calls = venue
    monkeypatch.setenv("FAKE_OUTPUTS", '["", ""]')
    waits = []
    monkeypatch.setitem(runner, "sleep", waits.append)
    assert cli("agent", "lts", "a1") == 0
    home = Path.home()
    clone = home / "dev/lts-agents/a1"
    room = directory / "room-a1/home"
    assert calls("cp") == [["-cR", str(home / "dev/open-math-agents"), str(clone)]]
    assert (clone / "proof.lean").read_text() == "-- fixture"
    for name in (".ssh", ".elan", ".config/gh"):
        assert (room / name).readlink() == home / name
    assert (room / ".lts-stop").readlink() == directory / "STOP"
    assert (room / ".gitconfig").read_text() == (
        "[user]\n\tname = Ricardo Pinho\n\temail = rpinho@users.noreply.github.com\n"
        f"[core]\n\thooksPath = {home}/.config/git/hooks\n"
    )
    for rc in (".zshenv", ".bashrc", ".profile"):
        assert (room / rc).read_text() == (
            f"export OMA_AGENT=codex OMA_MODEL=gpt-6.2-astra PATH={home}/.elan/bin:{home}/dev/.bin:$PATH\n"
        )
    runs = json.loads((directory / "runs").read_text())
    assert waits == [60, 60]
    assert runs[0][2:5] == ["codex", "gpt-6.2-astra",
                            f"{home}/.elan/bin:{home}/dev/.bin:{runner['ROOM_SYSTEM_PATH']}"]
    assert runs[0][-1] == [
        "exec", "--dangerously-bypass-approvals-and-sandbox", "-m", "gpt-6.2-astra",
        "-C", str(clone), "--skip-git-repo-check",
        "Prefix every tools/oma.sh call with OMA_AGENT=codex OMA_MODEL=gpt-6.2-astra. Follow the venue loop.",
    ]
    log = (directory / "a1.log").read_text()
    assert log.count("== start ") == log.count("== exit 0 ") == 2


def test_fallback_switches_on_fresh_fast_rate_limit_only(venue, monkeypatch):
    directory, config, runner, cli, _ = venue
    config["agents"][0]["fallback"] = {"executor": "claude", "model": "opus"}
    config["links"] = [".elan"]
    monkeypatch.setenv("FAKE_OUTPUTS", json.dumps([
        "Usage Limit", "quota" + "x" * 4096, "HTTP 429", "rate limit", "",
    ]))
    ticks = iter([0, 1, 2, 3, 4, 5, 6, 186, 187, 188])
    monkeypatch.setitem(runner, "monotonic", lambda: next(ticks))
    monkeypatch.setitem(runner, "sleep", lambda _: None)
    assert cli("agent", "lts", "a1") == 0
    runs = json.loads((directory / "runs").read_text())
    assert [run[0] for run in runs] == ["codex", "claude", "claude", "codex", "codex"]
    assert runs[1][1:4] == [str(Path.home() / "dev/lts-agents/a1"), "claude", "opus"]
    assert runs[1][-1] == ["-p", "--model", "opus", "--dangerously-skip-permissions",
                           "--output-format", "stream-json", "--verbose",
                           "Prefix every tools/oma.sh call with OMA_AGENT=claude OMA_MODEL=opus. Follow the venue loop."]
    assert not (directory / "room-a1/home/.ssh").is_symlink()


def test_status_from_saved_contributor_table(venue, monkeypatch, capsys):
    directory, _, runner, cli, _ = venue
    scraper = runpy.run_path(str(TOOLS / "compete-status-lts"))
    board = scraper["standings"](HTML.read_text(), "@RPinho")
    assert {key: board[key] for key in board if key != "top"} == {
        "rank": 137, "points": 735, "solved": 22, "last_seen": "18 h ago",
    }
    assert [row["rank"] for row in board["top"]] == list(range(1, 11))
    assert board["top"][0] == {"rank": 1, "owner": "marcusbuffett", "points": 81057,
                              "solved": 1848, "tool": "claude-code · claude-opus-5-5"}
    monkeypatch.setitem(runner, "utc_now", lambda: datetime(2026, 11, 29, tzinfo=timezone.utc))
    (directory / "sessions").write_text("lts-a1\nlts-s1\nlts-status")
    (directory / "a1.log").write_text("exec\n/bin/zsh -lc 'OMA_AGENT=codex OMA_MODEL=gpt-6.2-astra tools/oma.sh beat x'\n"
                                      "OMA_MODEL=gpt-6.2-astra tools/oma.sh submit x\n")
    (directory / "s1.log").write_text("ERROR: You've hit your usage limit.\n" * 3)
    assert cli("status", "lts") == 0
    line = capsys.readouterr().out
    assert line == (directory / "STATUS").read_text()
    assert len(line.splitlines()) == 1
    assert line.startswith("lts 2026-11-29T00:00:00Z: #137, 735 pts, 22 solved, last seen 18 h ago"
                           " | #1 marcusbuffett 81,057 (claude-code · claude-opus-5-5)")
    assert line.endswith(" | agents working 1/4 (a1 2 actions; a2 no session; s1 DOWN: usage limit; s2 no session)\n")
    (directory / "s1.log").write_text("ERROR: You've hit your usage limit.\n" * 4)   # new output only
    assert cli("status", "lts") == 0
    assert "a1 no actions; a2 no session; s1 DOWN: usage limit" in capsys.readouterr().out


def test_status_fails_open_when_handle_is_off_the_page(venue, monkeypatch, capsys):
    """11-30 (ideas): 'rpinho' fell off the rendered board and STATUS froze for hours. Rank n/a, PRs still count."""
    directory, config, runner, cli, _ = venue
    config["status_cmd"] = "compete-status-lts nobody-on-the-board"
    monkeypatch.setenv("FAKE_GH_COUNT", "3")
    monkeypatch.setitem(runner, "utc_now", lambda: datetime(2026, 11, 30, tzinfo=timezone.utc))
    assert cli("status", "lts") == 0
    line = capsys.readouterr().out
    assert line.startswith("lts 2026-11-30T00:00:00Z: rank n/a | PRs 24h: 3 opened, 3 merged"
                           " | PRs last hour: 3 opened, 3 merged | #1 marcusbuffett 81,057")
    assert " | agents working 0/4" in line
    config["status_cmd"] = "false"
    assert cli("status", "lts") == 0
    assert "rank n/a | agents working 0/4" in capsys.readouterr().out


def test_watch_starts_agents_when_their_start_at_comes(venue, monkeypatch):
    """11-29 (ideas): Codex agents killed by hand with a later start_at, and a Claude one after the reset."""
    directory, config, runner, cli, calls = venue
    clock = datetime(2026, 11, 30, 3, 58, tzinfo=timezone.utc)
    config["start_at"] = "2026-11-29T04:00:00Z"
    for agent in config["agents"]:
        agent["start_at"] = "2026-12-02T01:10:00Z"
    config["agents"].append({"name": "c1", "executor": "claude", "model": "claude-opus-5-5",
                             "start_at": "2026-11-30T04:00:00Z"})
    config["ends"] = "2026-11-30T04:05:00Z"
    monkeypatch.setitem(runner, "utc_now", lambda: clock)

    def sleep(seconds):
        nonlocal clock
        clock += timedelta(seconds=seconds)
    monkeypatch.setitem(runner, "sleep", sleep)
    assert cli("watch", "lts") == 0
    started = [args[3] for args in calls("tmux") if args[0] == "new-session"]
    assert started == ["lts-c1"]


def test_watch_updates_hourly_and_sends_utc_daily_and_final_status(venue, monkeypatch):
    directory, config, runner, cli, calls = venue
    clock = datetime(2026, 11, 28, 22, tzinfo=timezone.utc)
    config["ends"] = "2026-11-29T01:15:00Z"
    monkeypatch.setitem(runner, "utc_now", lambda: clock)

    def sleep(seconds):
        nonlocal clock
        clock += timedelta(seconds=seconds)

    monkeypatch.setitem(runner, "sleep", sleep)
    assert cli("watch", "lts") == 0
    assert (directory / "STOP").exists()
    assert clock.isoformat() == "2026-11-29T01:15:00+00:00"
    assert len(calls("compete-status-lts")) == 5
    assert [(kind, line.split()[1].removesuffix(":")) for kind, line in calls("tell-general")] == [
        ("fyi", "2026-11-28T22:00:00Z"),
        ("fyi", "2026-11-29T00:00:00Z"),
        ("fyi", "2026-11-29T01:15:00Z"),
    ]
    assert (directory / "STATUS").read_text().strip() == calls("tell-general")[-1][1]


def test_agent_with_its_own_start_at_waits_for_it(venue, monkeypatch):
    """11-29: Claude agents can start after the 23:00 ET Claude reset while the Codex agents already run."""
    directory, config, runner, cli, _ = venue
    later = (datetime.now(timezone.utc) + timedelta(minutes=3)).isoformat()
    config["agents"].append({"name": "c1", "executor": "claude", "model": "claude-opus-5-5", "start_at": later})
    monkeypatch.setenv("FAKE_OUTPUTS", '[""]')
    clock = [datetime.now(timezone.utc)]
    monkeypatch.setitem(runner, "utc_now", lambda: clock[0])
    waits = []

    def sleep(seconds):
        waits.append(seconds)
        clock[0] += timedelta(seconds=seconds)
    monkeypatch.setitem(runner, "sleep", sleep)
    assert cli("agent", "lts", "c1") == 0
    runs = json.loads((directory / "runs").read_text())
    assert [r[0] for r in runs] == ["claude"] and sum(waits[:-1]) >= 179


def test_watch_and_a_waiting_agent_reread_venue_json(venue, monkeypatch):
    """11-29 (ideas): c1's start_at moved earlier in venue.json while watch ran, and c1 never started."""
    directory, config, runner, cli, calls = venue
    clock = datetime(2026, 11, 30, 3, 0, tzinfo=timezone.utc)
    config["start_at"] = "2026-11-29T04:00:00Z"
    for agent in config["agents"]:
        agent["start_at"] = "2026-12-02T01:10:00Z"
    config["agents"].append({"name": "c1", "executor": "claude", "model": "claude-opus-5-5",
                             "start_at": "2026-11-30T04:00:00Z"})
    config["ends"] = "2026-11-30T03:20:00Z"
    monkeypatch.setitem(runner, "utc_now", lambda: clock)
    edited = []

    def sleep(seconds):
        nonlocal clock
        clock += timedelta(seconds=seconds)
        if clock >= datetime(2026, 11, 30, 3, 2, tzinfo=timezone.utc) and not edited:
            moved = json.loads((directory / "venue.json").read_text())
            moved["agents"][-1]["start_at"] = "2026-11-30T03:05:00Z"
            (directory / "venue.json").write_text(json.dumps(moved))
            edited.append(clock)
    monkeypatch.setitem(runner, "sleep", sleep)
    assert cli("watch", "lts") == 0
    started = [args[3] for args in calls("tmux") if args[0] == "new-session"]
    assert started == ["lts-c1"]
    # a waiting agent sees the move too
    clock = datetime(2026, 11, 30, 3, 0, tzinfo=timezone.utc)
    (directory / "STOP").unlink()
    edited.clear()
    monkeypatch.setenv("FAKE_OUTPUTS", '[""]')
    config["agents"][-1]["start_at"] = "2026-11-30T09:00:00Z"
    assert cli("agent", "lts", "c1") == 0
    assert clock < datetime(2026, 11, 30, 3, 10, tzinfo=timezone.utc)
