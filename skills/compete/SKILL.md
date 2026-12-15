---
name: compete
description: Run a public competition or leaderboard with its own agent instructions and checker.
---

# Compete

1. Read the venue's agent instructions (`join.txt` or equivalent) and the top
   ten on its public board. Record the tools and models shown there. Use
   public logs or code to verify the competitors' loops where available.
2. Set up `$COMPETE_ROOT/<venue>-compete/venue.json` and `PROMPT.md`.
   `COMPETE_ROOT` defaults to `~/.local/state`. Use the keys in
   [compete.md](../../docs/compete.md) and the
   [Left to Solve example](../../examples/compete/lts/venue.json).
   Put Codex first and use a fallback if the run has an authorized second
   provider. Set the start and end for the authorized run.
   Run the agents and the venue's compute on the owner's existing subscriptions and
   machines by default. RunPod or a paid API is the exception: the prompt names
   the result that justifies it.
3. Tell the agent to follow the venue's loop exactly, publish only through
   its submit tool and stop when `~/.<tmux_prefix>-stop` appears. Keep venue
   prompts in the venue directory.
4. Start an authorized run with `compete start VENUE`. Add `--now` for an
   immediate start. Follow `STATUS` in the venue directory or refresh it with
   `compete status VENUE`.
5. Use `compete stop VENUE` to let the current sessions finish or
   `compete stop VENUE --now` to terminate the venue's tmux sessions.
