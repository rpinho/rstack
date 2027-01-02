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
from datetime import datetime, timedelta, timezone
import email
from email.header import decode_header
from email.message import EmailMessage
from email.utils import parseaddr
import hashlib
import html
import imaplib
import json
import os
from pathlib import Path
import re
import smtplib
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


def load_imap_env(env_path=None):
    """Load GMAIL_USER and GMAIL_APP_PASSWORD from ~/.config/rstack/gmail_imap.env or save-token gmail-app."""
    path = Path(env_path) if env_path else (Path.home() / ".config/rstack/gmail_imap.env")
    cfg = {}
    if path.exists():
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
                v = v[1:-1]
            if k:
                cfg[k] = v
    if not cfg.get("GMAIL_APP_PASSWORD"):
        tok_path = Path.home() / ".config/rstack/gmail_app_password"
        if tok_path.exists():
            pw = tok_path.read_text(encoding="utf-8").strip()
            if pw:
                cfg["GMAIL_APP_PASSWORD"] = pw
                if not cfg.get("GMAIL_USER"):
                    alias_path = Path.home() / ".config/rstack/audit_from_email"
                    if alias_path.exists():
                        addr = alias_path.read_text(encoding="utf-8").strip()
                        cfg["GMAIL_USER"] = re.sub(r"\+[^@]+@", "@", addr)
    if not cfg.get("GMAIL_USER") or not cfg.get("GMAIL_APP_PASSWORD"):
        return None
    return cfg


def _decode_mime_header(value):
    if not value:
        return ""
    parts = []
    for chunk, charset in decode_header(value):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(charset or "utf-8", "replace"))
        else:
            parts.append(str(chunk))
    return "".join(parts)


def _extract_email_body(msg):
    plain_parts = []
    html_parts = []
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_disposition() == "attachment" or part.get_filename():
                continue
            ctype = (part.get_content_type() or "").lower()
            if ctype not in ("text/plain", "text/html"):
                continue
            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            charset = part.get_content_charset() or "utf-8"
            decoded = payload.decode(charset, "replace")
            if ctype == "text/plain":
                plain_parts.append(decoded)
            else:
                html_parts.append(decoded)
    else:
        payload = msg.get_payload(decode=True)
        if payload is not None:
            charset = msg.get_content_charset() or "utf-8"
            decoded = payload.decode(charset, "replace")
            if (msg.get_content_type() or "").lower() == "text/html":
                html_parts.append(decoded)
            else:
                plain_parts.append(decoded)
    return "\n".join(plain_parts) if plain_parts else "\n".join(html_parts)


def draft_warm_reply(label):
    """Build a concise, warm, zero-em-dash reply for CONFIRMED or INVESTIGATING."""
    if label == "INVESTIGATING":
        return (
            "Thank you for looking into this. Please take all the time you need to check "
            "with your co-authors and review your files. I am glad to hold any public note "
            "until you have had a chance to finish.\n\n"
            "Best regards,\n"
            "Ricardo Pinho, PhD"
        )
    if label == "CONFIRMED":
        return (
            "Thank you very much for checking this so quickly and confirming. I appreciate "
            "your transparency and will note your response accurately. Please let me know "
            "if there is anything else from my verification scripts that would be helpful.\n\n"
            "Best regards,\n"
            "Ricardo Pinho, PhD"
        )
    return None


def passes_voice_gate(body, recipient=""):
    """Enforce zero em dashes and email-voice-gate.py before any outbound SMTP send."""
    if not body or "\u2014" in body:
        return False
    gate = Path(__file__).resolve().parent / "email-voice-gate.py"
    if not gate.exists():
        return True
    try:
        proc = subprocess.run(
            [sys.executable, str(gate), "--academic", "--text", body],
            capture_output=True,
            text=True,
            timeout=15,
        )
        return proc.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _send_smtp_reply(cfg, from_addr, to_addr, subject, body, in_reply_to="", references=""):
    msg = EmailMessage()
    msg["From"] = from_addr
    msg["To"] = to_addr
    subj = subject.strip()
    msg["Subject"] = subj if subj.lower().startswith("re:") else f"Re: {subj or 'Technical note'}"
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        refs = f"{references} {in_reply_to}".strip() if references else in_reply_to
        msg["References"] = refs
    msg.set_content(body)
    smtp_host = cfg.get("GMAIL_SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(cfg.get("GMAIL_SMTP_PORT", "465"))
    with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=30) as smtp:
        smtp.login(cfg["GMAIL_USER"], cfg["GMAIL_APP_PASSWORD"])
        smtp.send_message(msg)


def _append_ledger(root, entry):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    ledger_path = root / "science_gmail_ledger.jsonl"
    with open(ledger_path, "a", encoding="utf-8") as fp:
        fp.write(json.dumps(entry, ensure_ascii=False) + "\n")
    try:
        os.chmod(ledger_path, 0o600)
    except OSError:
        pass


def poll_imap(cfg, dry_run=False, use_decision_api=False, auto_reply=True):
    """Poll Gmail via standalone IMAP/SMTP App Password (100% launchd-compatible)."""
    root = Path.home() / ".local/state/rstack"
    seen_file = root / "science_gmail_seen.json"
    alias_file = Path.home() / ".config/rstack/audit_from_email"
    alias = alias_file.read_text(encoding="utf-8").strip().casefold() if alias_file.exists() else ""
    self_addrs = {a for a in (cfg["GMAIL_USER"].strip().casefold(), alias) if a}
    stored = json.loads(seen_file.read_text(encoding="utf-8")) if seen_file.exists() else []
    if not isinstance(stored, list) or not all(isinstance(mid, str) for mid in stored):
        raise ValueError("invalid seen state")
    seen = set(stored)
    initial_count = len(seen)

    imap_host = cfg.get("GMAIL_IMAP_HOST", "imap.gmail.com")
    imap_port = int(cfg.get("GMAIL_IMAP_PORT", "993"))
    target_label = cfg.get("GMAIL_OPEN_SCIENCE_LABEL", "Open Science")
    since_str = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%d-%b-%Y")

    replies = []
    decisions = {}
    failed = 0

    with imaplib.IMAP4_SSL(imap_host, imap_port, timeout=30) as imap:
        imap.login(cfg["GMAIL_USER"], cfg["GMAIL_APP_PASSWORD"])
        mailboxes = ["INBOX", f'"{target_label}"']
        for box in mailboxes:
            typ, _ = imap.select(box, readonly=dry_run)
            if typ != "OK":
                continue
            typ, data = imap.search(None, f"(SINCE {since_str})")
            if typ != "OK" or not data or not data[0]:
                continue
            nums = data[0].split()[-40:]
            archive_nums = []
            for num in nums:
                try:
                    typ_f, fetched = imap.fetch(num, "(X-GM-MSGID RFC822)")
                    if typ_f != "OK" or not fetched:
                        continue
                    raw_bytes = None
                    gm_msgid = None
                    for item in fetched:
                        if isinstance(item, tuple):
                            meta_str = item[0].decode("utf-8", "replace")
                            m_gid = re.search(r"X-GM-MSGID\s+(\d+)", meta_str)
                            if m_gid:
                                gm_msgid = f"imap-{m_gid.group(1)}"
                            raw_bytes = item[1]
                    if not raw_bytes:
                        continue
                    msg = email.message_from_bytes(raw_bytes)
                    msg_id_hdr = (msg.get("Message-ID") or "").strip()
                    mid = gm_msgid or (
                        "imap-" + hashlib.sha256((msg_id_hdr or str(num)).encode("utf-8")).hexdigest()[:16]
                    )
                    if mid in seen:
                        continue

                    sender = _decode_mime_header(msg.get("From", ""))
                    subject = _decode_mime_header(msg.get("Subject", ""))
                    sender_addr = parseaddr(sender)[1].casefold()
                    if (
                        not sender.strip()
                        or sender_addr in self_addrs
                        or AUTOMATED_SENDER.search(sender)
                        or AUTOMATED_SUBJECT.search(subject)
                        or (msg.get("Auto-Submitted", "no").lower() != "no")
                        or (msg.get("Precedence", "").lower() in ("bulk", "list", "junk"))
                        or (msg.get("List-Unsubscribe") is not None)
                    ):
                        seen.add(mid)
                        continue

                    body = reply_text(_extract_email_body(msg))
                    if AUTOMATED_BODY.search(body[:500]):
                        seen.add(mid)
                        continue

                    reply = (classify(sender, subject, body), sender, subject, body)
                    metadata = None
                    if use_decision_api:
                        reply, metadata = refine_reply(reply)
                        if metadata:
                            decisions[mid] = metadata

                    label = reply[0]
                    replied = False
                    scam = bool(metadata and metadata.get("likely_scam_or_phishing"))
                    if (
                        auto_reply
                        and not dry_run
                        and not scam
                        and label in ("CONFIRMED", "INVESTIGATING")
                        and sender_addr
                    ):
                        draft = draft_warm_reply(label)
                        if draft and passes_voice_gate(draft, sender_addr):
                            from_addr = alias or cfg["GMAIL_USER"].strip()
                            _send_smtp_reply(
                                cfg,
                                from_addr,
                                sender_addr,
                                subject,
                                draft,
                                in_reply_to=msg_id_hdr,
                                references=(msg.get("References") or "").strip(),
                            )
                            replied = True

                    if not dry_run and box == "INBOX":
                        imap.copy(num, f'"{target_label}"')
                        archive_nums.append(num)

                    if not dry_run:
                        _append_ledger(
                            root,
                            {
                                "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                "mid": mid,
                                "label": label,
                                "subject": subject[:160],
                                "sender_domain": sender_addr.partition("@")[2],
                                "auto_replied": replied,
                                "archived_from_inbox": box == "INBOX",
                                "decision": metadata,
                            },
                        )

                    replies.append((mid, reply))
                    seen.add(mid)
                except Exception:
                    failed += 1
                    continue

            if archive_nums and not dry_run and box == "INBOX":
                for num in archive_nums:
                    imap.store(num, "+FLAGS", r"(\Deleted)")
                imap.expunge()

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
        print(f"Could not read {failed} IMAP messages. Will retry on the next poll.", file=sys.stderr)
    return int(bool(failed))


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
    parser.add_argument("--imap-env", default=os.environ.get("SCIENCE_POLLER_IMAP_ENV", ""),
                        help="path to gmail_imap.env (default: ~/.config/rstack/gmail_imap.env)")
    parser.add_argument("--prefer-imap", action="store_true",
                        default=os.environ.get("SCIENCE_POLLER_PREFER_IMAP") == "1",
                        help="use standalone IMAP/SMTP when gmail_imap.env exists; exit cleanly with a note if missing")
    parser.add_argument("--no-auto-reply", action="store_true",
                        help="disable automatic warm replies in IMAP/SMTP mode")
    args = parser.parse_args(argv)
    while True:
        imap_cfg = load_imap_env(args.imap_env or None)
        if imap_cfg:
            try:
                status = poll_imap(
                    imap_cfg,
                    dry_run=args.dry_run,
                    use_decision_api=args.use_decision_api,
                    auto_reply=not args.no_auto_reply,
                )
            except (imaplib.IMAP4.error, smtplib.SMTPException, OSError, ValueError) as exc:
                print(f"IMAP poll failed ({type(exc).__name__}). Check gmail_imap.env and network.", file=sys.stderr)
                status = 1
        elif args.prefer_imap:
            print(
                "science_gmail_poller: ~/.config/rstack/gmail_imap.env not found; "
                "create it with GMAIL_USER and GMAIL_APP_PASSWORD to enable standalone IMAP/SMTP polling."
            )
            status = 0
        else:
            try:
                status = poll(args.dry_run, args.use_decision_api)
            except FileNotFoundError:
                print(
                    "science_gmail_poller: neither ~/.config/rstack/gmail_imap.env nor standalone 'gmail' CLI found; "
                    "create gmail_imap.env with GMAIL_USER and GMAIL_APP_PASSWORD to enable polling."
                )
                status = 0
            except (subprocess.SubprocessError, OSError, ValueError) as exc:
                # CLI output can include private message data or auth details.
                print(f"Poll failed ({type(exc).__name__}). Check Gmail CLI access and local state.", file=sys.stderr)
                status = 1
        if args.once or args.dry_run:
            return status
        time.sleep(INTERVAL)


if __name__ == "__main__":
    sys.exit(main())
