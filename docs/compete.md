# Competitor mode

`compete` runs a public venue's prescribed agent loop in tmux. Each agent gets an
APFS clone and the existing `clean-room` wrapper. Agents run outside
`launch.sh`, so lane-yield, rounds, launch gates, idea promotion, referees,
Claude Science and X captures are off for these runs. The prompt directs agents
to publish only through the venue's submit tool. The venue checker is the
acceptance gate. The existing egress and pre-push hooks stay enabled through
the room's Git configuration. Keep venue prompts and runtime state local.
Running the mode requires macOS, tmux, `clean-room` and the configured
provider CLIs on PATH.

After harness-sync installs the commands from committed source, activate them
on PATH the same way as `xurl-policy`. These links assume the default install root.

```sh
ln -s ~/.local/share/research-harness/rstack/tools/compete ~/.local/bin/compete
ln -s ~/.local/share/research-harness/rstack/tools/compete-status-lts ~/.local/bin/compete-status-lts
```

Put `venue.json` and `PROMPT.md` under `$COMPETE_ROOT/<venue>-compete`.
`COMPETE_ROOT` defaults to `~/.local/state`. See the [LTS example](../examples/compete/lts/venue.json).

| Key | Value |
| --- | --- |
| `repo`, `clones` | Source repo and parent of per-agent APFS clones |
| `tmux_prefix` | Session prefix and the name in `~/.<prefix>-stop` |
| `start_at`, `ends` | Local `HH:MM` today or ISO start time, and ISO stop time or `null` |
| `agents` | Entries with `name`, `executor` (`codex` or `claude`), `model` and optional `fallback` with its own executor and model. The watcher uses the name `status`. |
| `links` | Home-relative paths linked into each room, defaulting to `.ssh`, `.elan`, `.config/gh` |
| `git_identity` | Git `name` and `email` |
| `env`, `prompt_prefix` | Optional environment and prompt prefix with `{executor}` and `{model}` substitution |
| `status_cmd` | Shell command run in the venue directory. It prints JSON with `rank`, `points`, `solved`, `last_seen` and `top`. Rows in `top` have `rank`, `owner`, `tool`, `points` and `solved`. |

```sh
compete start lts        # wait in the foreground until start_at
compete start lts --now  # start immediately
compete status lts       # refresh and print STATUS
compete stop lts         # finish the current sessions, then stop
compete stop lts --now   # also kill this venue's tmux sessions
```

`start` skips existing sessions and starts `agent VENUE NAME` per agent and
`watch VENUE` for status. After each session the agent waits 60 seconds before
restarting. A configured fallback takes over after a run under 180 seconds
with a rate-limit or quota message in its last 4 KB of output. The same
condition on a fallback run switches back to the primary.

The watcher updates `STATUS` hourly and sends a daily UTC `tell-general fyi`.
At `ends` or when it sees `STOP`, it writes the stop file and sends a final
update. Remove `STOP` before starting again.
