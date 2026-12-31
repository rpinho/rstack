#!/usr/bin/env python3
"""author_notify.py — Automated Fatal-Error Author Right-of-Reply Email Pipeline.

Enforces Ricardo's standing scientific-integrity policy (Poteto's hierarchy: code > prose):
  - ONLY triggers for verified Fatal conclusion reversals (ERROR error.reviews standard -> COPE Expression of Concern or Retraction; never wastes authors' time on Minor/Major errors).
  - Sends a neutral, collegial, humble email signed `Ricardo Pinho, PhD` via bare `gmail mutate send`,
    with a polite, flexible 2-day right-of-reply notice (explicitly offering to wait whenever an author asks for more time).
  - Idempotent ledger at `~/.local/state/author-notify/sent.jsonl` prevents double-emailing the same DOI.
  - Automatically stamps `author_notified_at` in `state/publish_backlog.json` and runs `rstate.py sync`.

Usage:
  python3 tools/author_notify.py --backlog-id <id> --doi <doi> --to <email1,email2> \
    --greeting "Dear Dr. X," --paper-title "..." --journal "..." --summary-file <path> \
    --zenodo-url "https://doi.org/10.5281/zenodo.XXXX" [--dry-run]
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(os.environ.get("RSTACK_ROOT", Path(__file__).resolve().parent.parent))
STATE_DIR = Path(os.environ.get("RSTATE_DIR", REPO_ROOT / "state"))
BACKLOG_PATH = STATE_DIR / "publish_backlog.json"
LEDGER_PATH = Path.home() / ".local" / "state" / "author-notify" / "sent.jsonl"

sys.path.insert(0, str(REPO_ROOT / "tools"))
try:
    import backlog_ranker as _br
except Exception:
    _br = None


def _already_notified(doi: str) -> bool:
    if not LEDGER_PATH.exists():
        return False
    target = doi.strip().lower()
    for line in LEDGER_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            if str(row.get("doi", "")).strip().lower() == target:
                return True
        except Exception:
            continue
    return False


def _compose_body(greeting: str, paper_title: str, journal: str, doi: str, summary: str, zenodo_url: str, wait_days: int) -> str:
    # Strictly zero em dashes, neutral, collegial, cold academic sign-off: Ricardo Pinho, PhD
    clean_summary = summary.replace("\u2014", " - ").replace("\u2013", "-").strip()
    clean_title = paper_title.replace("\u2014", " - ").replace("\u2013", "-").strip()
    lines = [
        greeting.strip(),
        "",
        f"I am writing regarding a statistical discrepancy I noticed while running an automated open-access audit of clinical trials that included your {journal} paper, \"{clean_title}\" (DOI: {doi}).",
        "",
        clean_summary,
        "",
        f"Because this affects a primary reported finding, I wanted to share the exact recomputation with you first so you have an opportunity to clarify whether there is an unreported analysis detail, data-entry typo, or planned correction, and to confirm whether the overall conclusion of the paper still stands or changes. The full reproducible script and archived XML are available at {zenodo_url}.",
        "",
        f"I plan to share a brief, neutral technical note in {wait_days} days. If you have any clarification or need more time to check your files, just let me know and I will be glad to wait and include your response in full.",
        "",
        "Best regards,",
        "Ricardo Pinho, PhD",
    ]
    body = "\n".join(lines) + "\n"
    if "\u2014" in body:
        raise ValueError("Em dash detected in email body")
    return body


def _stamp_backlog(backlog_id: str, notified_iso: str, doi: str, recipients: list[str], wait_days: int) -> None:
    if not BACKLOG_PATH.exists():
        return
    data = json.loads(BACKLOG_PATH.read_text(encoding="utf-8"))
    for it in data.get("items", []):
        if it.get("id") == backlog_id:
            if not it.get("author_notified_at"):
                it["author_notified_at"] = notified_iso
            it["author_wait_days"] = wait_days
            notified_list = it.setdefault("author_notifications", [])
            notified_list.append({"doi": doi, "to": recipients, "sent_at": notified_iso})
            break
    if _br is not None:
        _br.save_backlog(data, channel="x", ready_only=False)
    else:
        BACKLOG_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="Automated Fatal-Error Author Right-of-Reply Email Pipeline")
    ap.add_argument("--backlog-id", required=True, help="Backlog ID in publish_backlog.json")
    ap.add_argument("--doi", required=True, help="Target paper DOI")
    ap.add_argument("--to", required=True, help="Comma-separated corresponding author email(s)")
    ap.add_argument("--greeting", default="Dear Authors,", help="Salutation line")
    ap.add_argument("--paper-title", required=True, help="Paper title")
    ap.add_argument("--journal", required=True, help="Journal name")
    ap.add_argument("--summary-file", required=True, help="Path to plain-text factual summary of the Fatal discrepancy")
    ap.add_argument("--zenodo-url", required=True, help="Archived Zenodo DOI URL")
    ap.add_argument("--wait-days", type=int, default=2, help="Polite flexible right-of-reply window in days (default: 2)")
    ap.add_argument("--from-email", default="", help="Optional verified Gmail send-as alias (defaults to SCIENCE_AUDIT_FROM_EMAIL or ~/.config/rstack/audit_from_email)")
    ap.add_argument("--dry-run", action="store_true", help="Print email without sending")
    args = ap.parse_args()

    wait_days = max(1, min(3, args.wait_days))
    if _already_notified(args.doi) and not args.dry_run:
        print(f"SKIP: DOI {args.doi} already notified in {LEDGER_PATH}")
        return 0

    summary = Path(args.summary_file).read_text(encoding="utf-8").strip()
    body = _compose_body(args.greeting, args.paper_title, args.journal, args.doi, summary, args.zenodo_url, wait_days)
    subject = f"Question regarding statistical check in your {args.journal} paper ({args.doi})"
    recipients = [e.strip() for e in args.to.split(",") if e.strip()]

    if args.dry_run:
        print("TO:", ", ".join(recipients))
        print("SUBJECT:", subject)
        print("-" * 60)
        print(body)
        return 0

    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
        tf.write(body)
        body_path = tf.name

    try:
        from_email = args.from_email.strip() or os.environ.get("SCIENCE_AUDIT_FROM_EMAIL", "").strip()
        if not from_email:
            cfg = Path.home() / ".config" / "rstack" / "audit_from_email"
            if cfg.exists():
                from_email = cfg.read_text(encoding="utf-8").strip()
        cmd = ["gmail", "mutate", "send", "--to", ",".join(recipients), "--subject", subject, "--body-file", body_path]
        if from_email:
            cmd.extend(["--from", from_email])
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
        if proc.returncode != 0:
            print(f"ERROR sending email to {recipients}: {proc.stderr or proc.stdout}", file=sys.stderr)
            return proc.returncode
        now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LEDGER_PATH.open("a", encoding="utf-8") as lf:
            lf.write(json.dumps({
                "sent_at": now_iso,
                "backlog_id": args.backlog_id,
                "doi": args.doi,
                "to": recipients,
                "subject": subject,
                "wait_days": wait_days,
                "gmail_out": proc.stdout.strip()[:300],
            }) + "\n")
        _stamp_backlog(args.backlog_id, now_iso, args.doi, recipients, wait_days)
        print(f"SENT: {args.doi} -> {recipients} (wait={wait_days}d, backlog={args.backlog_id} stamped & synced)")
        return 0
    finally:
        try:
            os.unlink(body_path)
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
