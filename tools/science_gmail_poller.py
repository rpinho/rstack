#!/usr/bin/env python3
"""Read Gmail every 30 minutes using only the Python standard library and gmail.

Use --once under launchd or --dry-run for a single read-only preview. The first
poll includes all matching IDs in the two-day window. Labels are triage hints,
not verification of the sender's identity or the underlying science.

With Decisions enabled, science_gmail_decisions.json records the most recent
opt-in digest's ambiguous messages by Gmail ID. The seen-ID format is unchanged.
"""

import argparse
import base64
from datetime import datetime, timezone
from email.utils import parseaddr
import html
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import textwrap
import time

if __package__:
    from . import decision_client
else:
    import decision_client

QUERY = '(in:inbox OR label:"Open Science") newer_than:2d -from:me'
INTERVAL = 1800
AMBIGUOUS = {"clarification_or_dispute", "replied_other", "unknown"}
DECISION_LABELS = {
    "confirmed_error": "CONFIRMED",
    "investigating": "INVESTIGATING",
    "disputed": "DISPUTED",
    "out_of_office": "OUT_OF_OFFICE",
}
AUTOMATED_SENDER = re.compile(
    r"\b(?:mailer-daemon|postmaster|(?:do[-_.]?)?no(?:t)?[-_.]?reply|bounces?|notifications?)\b", re.I
)
AUTOMATED_SUBJECT = re.compile(
    r"\b(?:out[ -]of[ -](?:the[ -])?office|ooo|auto(?:matic|mated)?[ -]?(?:reply|response|responder)|"
    r"vacation (?:reply|response)|undeliver(?:able|ed)|delivery (?:status notification|failure|failed|incomplete)|"
    r"mail delivery (?:subsystem|failed)|returned mail|failure notice|(?:read|return|payment|delivery) receipt|"
    r"receipt (?:for|from|of)|your receipt|^receipt\b|(?:order|submission|payment|registration) confirmation|"
    r"acknowledg(?:e)?ment of (?:receipt|submission)|(?:message|email) not delivered|"
    r"(?:message|submission|request|ticket) (?:received|created)|thank you for (?:contacting|submitting))\b", re.I
)
AUTOMATED_BODY = re.compile(
    r"\b(?:this is an? (?:automated|automatic|auto-generated) (?:message|reply|response|email)|"
    r"(?:i am|i'm) (?:currently )?out of (?:the )?office|your message (?:wasn't|could not be) delivered|"
    r"(?:this|your) (?:message|email) (?:was|has been) (?:automatically generated|generated automatically)|"
    r"please do not reply to this (?:message|email)|we have received your (?:ticket|request|submission))\b", re.I
)
EXPERT = re.compile(r"\b(?:fanelli|bik|oransky|nuijten|elson|carlisle|ioannidis)\b", re.I)
URGENT = re.compile(r"\b(?:urgent(?:ly)?|emergency|asap|time[- ]sensitive|call me (?:now|immediately))\b", re.I)
INVESTIGATING = re.compile(
    r"\b(?:investigating|looking into|checking|reviewing|discussing|consulting|"
    r"(?:will|shall|let me|let us|'ll|need to) (?:double[- ]?)?(?:check|look into|investigate|review|"
    r"discuss|consult|ask|verify|confirm|get back|follow up)|"
    r"(?:asked|contacted|reached out to) (?:my |our |the )?co[- ]?authors?|"
    r"(?:need|allow|give|grant|request|have|take) (?:us |me )?(?:(?:a|some|few|more|another|extra|little|"
    r"additional|couple of|one|two|three|several|\d+) )*(?:time|days?|weeks?|hours?)|"
    r"(?:give (?:me|us)|wait|need|have) until|(?:get|come) back to you|"
    r"(?:request|need|have) an extension)\b", re.I
)
ISSUE = (r"(?:bugs?|(?<!standard )(?<!sampling )(?<!margin of )errors?|mistakes?|typos?|"
         r"incorrect|wrong|corrections?|errat(?:um|a)|corrigendum|retraction)")
CONFIRM = re.compile(
    rf"\b(?:(?:confirm(?:ed)?|acknowledge(?:d)?|agree|found|identified|made|detected|admit|we had)\b.{{0,65}}?\b{ISSUE}|"
    rf"(?:there (?:is|was)|it (?:is|was)|it's|this (?:is|was)|we made) (?:indeed )?(?:an? |our ){ISSUE}|"
    rf"{ISSUE} (?:is |was |has been )?(?:real|confirmed)|"
    r"(?:our|the) (?:analysis|code|value|figure|calculation|result) (?:is|was) (?:incorrect|wrong)|"
    r"(?:we|i)(?: have|'ve| already)? (?:corrected|fixed|retracted)|"
    r"(?:(?:will|'ll|plan to|intend to|have|has) (?:submit|issue|publish|request|file)|"
    r"submitted|issued|published|requested|filed|preparing|submitting|issuing|publishing) "
    r"(?:an? |the )?(?:correction|erratum|corrigendum|retraction)|"
    r"(?:we|i)(?: will|'ll) (?:correct|retract|fix) (?:it|this|the|our)|"
    r"(?:correction|erratum|corrigendum|retraction) (?:has been |was |is )?(?:submitted|published|issued|forthcoming))\b",
    re.I,
)
UNCERTAIN = re.compile(
    r"\b(?:no|not|never|cannot|\w+n't|if|whether|might|may|could|would|possible|potential|"
    r"suspected|alleged|unsure|disagree|unable to|trying to|to confirm|rule out|your error|"
    r"in your (?:code|analysis|calculation)|error (?:bars?|rates?|terms?))\b|\?", re.I
)
PENDING = re.compile(r"\b(?:will|'ll|need to) (?:check|confirm|investigate|verify)\b", re.I)


def classify(sender, subject, body):
    """Only unquoted reply text can supply evidence of a confirmed error."""
    # Match a display name or mailbox, never an institution's domain.
    if EXPERT.search(sender.partition("@")[0].replace("_", " ")):
        return "EXPERT_FEEDBACK"
    if URGENT.search(subject + " " + body):
        return "PERSONAL_URGENT"
    for sentence in re.findall(r"[^.!?]+[.!?]?", body):
        match = CONFIRM.search(sentence)
        if match and not UNCERTAIN.search(sentence) and not PENDING.search(sentence[:match.end()]):
            return "CONFIRMED"
    if INVESTIGATING.search(body):
        return "INVESTIGATING"
    return "CLARIFICATION_OR_DISPUTE"


def reply_text(text):
    text = re.split(r'(?i)<blockquote\b|<div [^>]*class=["\x27]gmail_quote', text, maxsplit=1)[0]
    text = re.sub(r"(?i)<(?:br|/p|/div)\b[^>]*>", "\n", text)
    text = html.unescape(re.sub(r"</?[A-Za-z][^>\n]*>", "", text)).replace("’", "'")
    text = re.split(
        r"(?im)^[ \t]*(?:>|on .{0,300}(?:\n.{0,200})? wrote:|from:|--+ *original message|-- *$)",
        text, maxsplit=1
    )[0]
    return " ".join(text.split())


def gmail(*args):
    proc = subprocess.run(
        ["gmail", "readonly", *args, "--json"], capture_output=True, timeout=30, check=True
    )
    return json.loads(proc.stdout)


def search_ids():
    rows = gmail("search", QUERY, "--max", "40")
    if isinstance(rows, dict):
        rows = rows.get("messages", rows.get("results", [] if rows.get("resultSizeEstimate") == 0 else None))
    if not isinstance(rows, list):
        raise ValueError("unexpected Gmail search results")
    ids = []
    for row in rows:
        mid = (row.get("id") or row.get("messageId")) if isinstance(row, dict) else row
        if not isinstance(mid, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]*", mid):
            raise ValueError("invalid Gmail message ID")
        ids.append(mid)
    return dict.fromkeys(ids)


def mime_text(part):
    """Prefer plain text in Gmail API multipart payloads. Ignore attachments."""
    if part.get("filename"):
        return ""
    kind = part.get("mimeType", "")
    if kind in ("text/plain", "text/html"):
        data = part.get("body", {}).get("data", "")
        return base64.urlsafe_b64decode(data + "===").decode("utf-8", "replace")
    parts = sorted(part.get("parts", []), key=lambda p: p.get("mimeType") != "text/plain")
    return next(filter(None, map(mime_text, parts)), "")


def read_reply(mid, alias):
    raw = gmail("get", mid)
    msg = raw.get("message", raw)
    payload = msg.get("payload", {})
    headers = {}
    sources = [payload, msg]
    if raw is not msg:
        sources.append(raw)
    for source in sources:
        fields = source.get("headers", {})
        if isinstance(fields, list):
            fields = {h["name"]: h["value"] for h in fields}
        headers.update({k.lower(): v for k, v in fields.items()})
    sender = msg.get("from") or msg.get("sender") or headers.get("from", "")
    subject = msg.get("subject") or headers.get("subject") or ""
    if not isinstance(sender, str) or not sender.strip() or msg.get("id", mid) != mid:
        raise ValueError("incomplete Gmail response")
    if (alias and parseaddr(sender)[1].casefold() == alias) or AUTOMATED_SENDER.search(sender):
        return None
    if (AUTOMATED_SUBJECT.search(subject) or headers.get("auto-submitted", "no").lower() != "no"
            or headers.get("precedence", "").lower() in ("bulk", "list", "junk") or "list-unsubscribe" in headers):
        return None
    text = raw.get("body") or msg.get("body") or msg.get("text") or msg.get("bodyText") or mime_text(payload)
    body = reply_text(text or msg.get("snippet", ""))
    if AUTOMATED_BODY.search(body[:500]):
        return None
    return classify(sender, subject, body), sender, subject, body


def refine_reply(reply):
    """Only send ambiguous replies. Keep the original label on any failure."""
    label, sender, subject, body = reply
    if label.casefold() not in AMBIGUOUS:
        return reply, None
    try:
        result = decision_client.classify_author_reply(subject, body, sender)
        if result.get("provider") == "deterministic":
            return reply, {"decision_api_used": False}
        answers = result["answers"]
        category = answers["reply_category"]
        confidence = category["confidence"]
        attention = answers["needs_owner_attention"]["noul"]
        phishing = answers["likely_scam_or_phishing"]["noul"]
        if confidence >= 0.75:
            label = DECISION_LABELS.get(category["choice"], label)
        metadata = {
            "label": label,
            "decision_api_used": True,
            "decision_confidence": confidence,
            "reply_category": category["choice"],
            "needs_owner_attention": attention >= 0.5,
            "likely_scam_or_phishing": phishing >= 0.5,
        }
        return (label, sender, subject, body), metadata
    except (decision_client.DecisionError, OSError, KeyError, TypeError, ValueError, RuntimeError):
        return reply, {"label": label, "decision_api_used": False}


def digest(replies, decisions=None):
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    noun = "message" if len(replies) == 1 else "messages"
    lines = ["# Science Gmail", "", f"{stamp} · {len(replies)} new human {noun}", ""]
    for mid, (label, sender, subject, body) in replies:
        # Keep untrusted mail text literal, including any embedded Markdown.
        lines.extend([f"## {label}", ""])
        if decisions and mid in decisions:
            decision = decisions[mid]
            if decision["decision_api_used"]:
                lines.extend([f"Gemini suggested {decision['reply_category']} "
                              f"({decision['decision_confidence']:.1%} confidence). "
                              f"Owner review {'yes' if decision['needs_owner_attention'] else 'no'}. "
                              f"Possible fraud {'yes' if decision['likely_scam_or_phishing'] else 'no'}.", ""])
            else:
                lines.extend(["Gemini unavailable. Kept the local label.", ""])
        excerpt = body[:500] + ("…" if len(body) > 500 else "")
        for line in (subject or "(no subject)", f"From {sender}", "", excerpt or "(no text)"):
            lines.append(textwrap.indent(textwrap.fill(" ".join(line.split()), width=80), "    "))
        lines.extend(["", f"Gmail ID `{mid}`", ""])
    return "\n".join(lines)


def save(path, content):
    # Same-directory atomic replacement. NamedTemporaryFile creates mode 0600.
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
        tmp.write(content)
    os.replace(tmp.name, path)


def poll(dry_run=False, use_decision_api=False):
    root = Path.home() / ".local/state/rstack"
    seen_file = root / "science_gmail_seen.json"
    alias_file = Path.home() / ".config/rstack/audit_from_email"
    alias = alias_file.read_text(encoding="utf-8").strip().casefold() if alias_file.exists() else ""
    stored = json.loads(seen_file.read_text(encoding="utf-8")) if seen_file.exists() else []
    if not isinstance(stored, list) or not all(isinstance(mid, str) for mid in stored):
        raise ValueError("invalid seen state")
    seen = set(stored)
    initial_count = len(seen)
    replies = []
    decisions = {}
    failed = 0
    for mid in search_ids():
        if mid in seen:
            continue
        try:
            reply = read_reply(mid, alias)
        except (subprocess.SubprocessError, OSError, ValueError, KeyError, AttributeError, TypeError):
            failed += 1
            continue  # Leave transient failures unseen for the next poll.
        if reply:
            if use_decision_api:
                reply, metadata = refine_reply(reply)
                if metadata:
                    decisions[mid] = metadata
            replies.append((mid, reply))
        seen.add(mid)

    if dry_run:
        print(digest(replies, decisions) if replies else "No new human messages.")
    elif len(seen) > initial_count:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if replies:
            save(root / "science_gmail_latest.md", digest(replies, decisions))
            if use_decision_api:
                save(root / "science_gmail_decisions.json", json.dumps(decisions) + "\n")
        save(seen_file, json.dumps(sorted(seen)) + "\n")
    if failed:
        print(f"Could not read {failed} messages. Will retry on the next poll.", file=sys.stderr)
    return int(bool(failed))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="poll once and exit")
    parser.add_argument("--dry-run", action="store_true", help="preview once without writing files")
    parser.add_argument("--use-decision-api", action="store_true",
                        default=os.environ.get("SCIENCE_POLLER_USE_DECISION_API") == "1",
                        help="send ambiguous sender, subject and unquoted reply to Gemini, including "
                             "in previews (also SCIENCE_POLLER_USE_DECISION_API=1)")
    args = parser.parse_args(argv)
    while True:
        try:
            status = poll(args.dry_run, args.use_decision_api)
        except (subprocess.SubprocessError, OSError, ValueError) as exc:
            # CLI output can include private message data or auth details.
            print(f"Poll failed ({type(exc).__name__}). Check Gmail CLI access and local state.", file=sys.stderr)
            status = 1
        if args.once or args.dry_run:
            return status
        time.sleep(INTERVAL)


if __name__ == "__main__":
    sys.exit(main())
