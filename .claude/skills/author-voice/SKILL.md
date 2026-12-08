---
name: author-voice
description: Write in the author's own measured voice using the corpus-first paper-cut method, with .cuts citations, strict anti-slop rules, and a local private sidecar for personal writing samples. Use before drafting any outbound text under the author's name, then layer the channel's own skill on top.
---

# Author Voice (Paper-Cut Method)

Agents rarely write badly; they write fluently in a generic house voice that readers immediately recognize as AI-generated. A short prompt saying "write like me" does not fix it. What works is a local private corpus sidecar, paper-cut composition with `.cuts` citations, and a hard outbound lint gate. If shell or file tools are unavailable in the current session, draft directly obeying every voice and anti-slop rule below without emitting XML or fake tool-call markup.

## 1. Local private sidecar

Keep all personal writing samples, style metrics, and dictation banks in a local private directory outside any public repository:

```sh
export VOICE_DIR="${VOICE_DIR:-${X_ENGAGE_DIR:-~/.local/share/x-engage}}"
```

Expected layout inside `$VOICE_DIR` (never commit this directory to a public repo):

- `VOICE.md` — measured style guide built from the author's real messages (sentence length percentiles, capitalization, contractions, punctuation, hedging). **Read it before drafting.**
- `VOICE_TEST.md` — before/after rewrites of real slop.
- `voice_corpus/` — verbatim phrase bank and measured profile (private: never publish corpus excerpts).
- `voice_v2/` (or per-language banks such as `voice_en/`, `voice_pt/`) — whole messages with context and conversational move (`ask`, `agree`, `thank`, `disagree`, `decline`, `offer`), one JSON line each (`{"text": "..."}`).
- `voice_dict/` — append-only bank of lines the author explicitly dictated or approved in chat.

To measure a new corpus, run `rstack/tools/voice-lint --measure <files>` and record the observed counts in `VOICE.md`.

## 2. Write by paper-cut, not free composition

Treat the corpus as the source material, not a post-hoc style check:

1. **Pick the move** (answer, agree, offer help, thank, decline, ask a concrete question).
2. **Pull 1-3 real messages** from the bank for the **same language** you are writing in. Never translate an English bank phrase word for word into another language; if a language has no bank yet, tell the author instead of composing from scratch.
3. **Cut and assemble** from the author's exact words, swapping in the new subject with at most a few connector words per gap.
4. **Record `.cuts` citations** next to the draft in `<draft>.cuts`, one `BANK:LINE` per line. A draft without `.cuts` was composed freely and should not be sent.
5. **Verify overlap** with `rh voice-cuts` (pointing `RH_VOICE_BANKS` at your private bank manifest). Do not lower thresholds to force a freely composed draft through.

### Dictated or approved lines

When the author dictates a line or approves an exact phrasing in chat, append it to the private dictation bank (with source and date) and cite its `BANK:LINE` in `<draft>.cuts`. Never insert model-invented lines into the dictation bank.

## 3. Core voice rules

- Start with the actual thought or reaction. Stop when the thought is done.
- Short, plain sentences with the concrete reason kept in. Use contractions where natural.
- Ordinary capitalization. Periods and question marks; avoid exclamation marks unless genuinely warranted.
- **No em dashes (`—`)**, no emoji garnish, no hashtags.
- Own uncertainty plainly ("I think", "probably", "I don't know", "I'm not sure").
- Disagree plainly with the specific reason. Give specific praise only, never generic praise plus a quiz.
- Ask a question only when you actually want the answer. Thanks can be the entire message.
- Preserve technical accuracy; shorter is not better if it distorts the claim.

## 4. Anti-slop ban list

Reject drafts containing:

- Invented need, stake, or experience ("exactly what I need", "that's where we're stuck").
- Automatic praise openers ("Nice work!", "Great thread!", "Love this!", "Congrats!").
- Interviewer A-or-B questions aimed at strangers.
- Packaged lessons or method slogans ("biggest lesson so far", "worth noting", "delve", "leverage", "load-bearing").
- Numbered threads (`1/7`), formal register inflation ("I would greatly appreciate"), or repeating back facts the recipient just told you.

Keep a personal slop list in `$VOICE_DIR` and start from [slop.example.txt](../../../rstack/tools/slop.example.txt).

## 5. Layering per channel

Apply `author-voice` first, then layer the destination channel's skill:

| Channel | Additional rules |
|---|---|
| X / Twitter | Apply `x-publish` and require `.claude/skills/x-publish/scripts/xlint.py` to PASS. |
| Email / outreach | Run `rh outreach lint` with `RH_VOICE_BANKS` and `RH_VOICE_COMMAND` configured. |
| Repo docs / science notes | Plain claims with numbers and links; mark candidate or unrefereed status explicitly; no hype adjectives. |

## 6. Guardrails

- Every factual claim must be verifiable against `FACTS.md` in `$VOICE_DIR` or a source you just checked.
- Never disclose private personal, family, health, financial, or employer details in public channels.
- Never submit text under the author's name unless the author has actually read it or standing channel rules explicitly cover it.
- When the author pushes back on tone, stop sending, add the failure mode to `VOICE.md` and the slop list, and resume only after sample approval.
