---
name: x-publish
description: Draft, lint, and publish X (Twitter) posts and replies in the author's own voice with zero AI slop. Enforces em-dash bans, t.co-aware character limits, and local private sidecar state for voice, facts, and engagement logs.
---

# X Publishing and Engagement

Publish original posts and replies on X without sounding like a bot or leaking private context. Apply `author-voice` first for channel-independent voice and paper-cut drafting, then apply the X-specific checks and linter here. If shell or file tools are unavailable in the current session, draft directly obeying every formatting and voice rule below without emitting XML or fake tool-call markup.

## 1. Local private sidecar

Keep all account-specific state, voice corpus, and rules in a private sidecar directory outside any public repository:

```sh
export X_ENGAGE_DIR="${X_ENGAGE_DIR:-~/.local/share/x-engage}"
```

Typical files in `$X_ENGAGE_DIR`:

- `VOICE.md` — measured voice guide (read before writing).
- `RULES.md` — account-specific posting rules and limits.
- `FACTS.md` — verified claims and numbers allowed in public posts.
- `TARGETS.md`, `REPLY_DRAFTS.md`, `POST_QUEUE.md` — engagement queue and drafts.
- `voice_dict/dictations_en.jsonl` — optional bank of author-dictated lines.
- `replied.json`, `log.jsonl` — deduplication set and append-only action log.

## 2. Pre-publish checklist

Before any post or reply goes out:

1. **Real thought test:** Is there a concrete point, and does this thread actually need a reply? If not, like it or move on. When someone answers your question, default to a like rather than a filler reply.
2. **Fact check:** Every number or claim must come from `$X_ENGAGE_DIR/FACTS.md` or a public source you just verified. State `candidate`, `unrefereed`, or `validation` wherever true. Never invent a need, plan, or experience.
3. **Run the linter:**
   ```sh
   scripts/xlint.py "post text"
   scripts/xlint.py --reply "reply text"
   scripts/xlint.py --long "long-form post text"
   scripts/xlint.py --doc "repo or PR prose"
   ```
   It must exit `0` (`PASS`). Passing is necessary, not sufficient: still read the draft critically.
4. **Thread and scope check:** Read the full thread before replying. Skip off-topic culture-war or partisan threads. Never disclose private personal, family, health, financial, or employer details.
5. **Verified artifacts:** Claims of new scientific or benchmark results require an independent referee PASS (see `science-publish`) before announcement.

## 3. X-specific voice and formatting

- **One post, no numbered threads.** Keep the core point inside the first 280 t.co-adjusted characters (every URL counts as 23 characters). Short is almost always better; keep replies under ~240 t.co-adjusted characters.
- **Strict bans:** no em dashes (`—`), no hashtags, no emoji garnish, no exclamation-mark hype, no automatic praise openers ("Nice work!", "Congrats!"), no A-or-B interviewer quizzes to strangers, no packaged lessons or receipt-style lists of PR merges/decimals.
- **Visuals:** Attach a real screenshot, plot, or artifact image when sharing work rather than posting a bare status receipt.

## 4. Posting and logging

- Post via your configured X API CLI (for example `xurl`) or authorized browser workflow according to your local `$X_ENGAGE_DIR/RULES.md`.
- **Dual-app CLI & browser profile hygiene:** When separating a read-only ingest app from a write/media-upload app in `xurl`, keep the read-only app as default and wrap writes in an atomic `flock` + `try/finally` wrapper that switches to the write app, pins `-u <handle>`, and restores the default app on exit. For browser automation without default-profile consent popups, launch a dedicated non-default profile (`--user-data-dir="$HOME/.config/chrome-x-publish" --remote-debugging-port=9222`).
- Keep DMs explicit-approval only; never enable unsolicited encryption passcodes that break API auditing.
- After every posted action, append one JSON line to `$X_ENGAGE_DIR/log.jsonl` (`{"utc": "...", "action": "...", "target_url": "...", "text": "..."}`) and record replied tweet IDs in `$X_ENGAGE_DIR/replied.json`.
- If the author flags a tone failure, pause automated posting, record the rule in `$X_ENGAGE_DIR/RULES.md` and `VOICE.md`, and resume only after sample approval.
