#!/bin/sh
# Install for an explicit PID or the nearest ancestor with a local CLI socket.
exec python3 - "$0" "$@" <<'PY'
import json
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys


def configured(key, fallback):
    return Path(os.environ.get(key) or fallback).expanduser().resolve()


def is_socket(path):
    try:
        return stat.S_ISSOCK(path.stat().st_mode)
    except OSError:
        return False


def install_link(source, destination):
    if destination.is_symlink() and destination.resolve() == source.resolve():
        return
    if destination.exists() or destination.is_symlink():
        raise SystemExit(f"refusing to replace an existing install path: {destination}")
    destination.symlink_to(source)


scripts = Path(sys.argv[1]).resolve().parent
if len(sys.argv) > 3:
    raise SystemExit("usage: install-conductor-inbox.sh [conductor-pid]")
socket_dir = configured("CONDUCTOR_SOCKET_DIR", "/tmp/cc-socks")
if len(sys.argv) == 3:
    if not sys.argv[2].isdigit() or int(sys.argv[2]) < 1:
        raise SystemExit("conductor PID must be a positive integer")
    socket = socket_dir / f"{sys.argv[2]}.sock"
else:
    pid = os.getppid()
    socket = socket_dir / f"{pid}.sock"
    visited = set()
    while pid > 1 and pid not in visited and not is_socket(socket):
        visited.add(pid)
        parent = subprocess.check_output(["ps", "-o", "ppid=", "-p", str(pid)], text=True).strip()
        pid = int(parent or "1")
        socket = socket_dir / f"{pid}.sock"
if not is_socket(socket):
    raise SystemExit("no conductor socket found; pass its PID or set CONDUCTOR_SOCKET_DIR")

home = Path.home()
root = configured("CONDUCTOR_INBOX_DIR", configured("XDG_STATE_HOME", home / ".local/state") / "conductor-inbox")
name = os.environ.get("CONDUCTOR_NAME") or "conductor"
human_kind = os.environ.get("CONDUCTOR_HUMAN_KIND") or "human"
watch_conf = configured("EVENT_WATCH_CONF", home / ".config/event-watch")
watch_state = configured("EVENT_WATCH_STATE", configured("XDG_STATE_HOME", home / ".local/state") / "event-watch")
for directory in (root / "wake", home / ".local/bin", watch_conf):
    directory.mkdir(parents=True, exist_ok=True)
install_link(scripts / "tell-conductor", home / ".local/bin/tell-conductor")
install_link(scripts / "tell-conductor", home / ".local/bin/tell-general")
(root / "conductor.addr").write_text(f"uds:{socket}\n")
(watch_conf / "conductor-inbox.conf").write_text("new " + shlex.quote(str(root / "wake/*")) + "\n")

env = dict(os.environ, CONDUCTOR_INBOX_DIR=str(root), CONDUCTOR_NAME=name,
           EVENT_WATCH_CONF=str(watch_conf), EVENT_WATCH_STATE=str(watch_state))
# Establish the 'new' rule's baseline before peers start filing wake markers.
watcher = scripts.parents[2] / "tools/event-watch"
subprocess.run([sys.executable, str(watcher), "scan", "conductor-inbox"], env=env, check=True)
print("Conductor inbox installed. Export these values in peer and conductor shells:")
for key, value in (("CONDUCTOR_INBOX_DIR", str(root)), ("CONDUCTOR_NAME", name),
                   ("CONDUCTOR_HUMAN_KIND", human_kind), ("EVENT_WATCH_CONF", str(watch_conf)),
                   ("EVENT_WATCH_STATE", str(watch_state))):
    print(f"export {key}={shlex.quote(value)}")
print('export PATH="$HOME/.local/bin:$PATH"')
print("Read the inbox backlog, then run as a background task: event-watch wait conductor-inbox --max-hours 12")
PY
