#!/usr/bin/env python3
"""Master publication backlog ranker (X vs IG Reels vs TikTok vs Prestige vs Virality) + empirical backtest tracker."""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import benchmark_sanity_gate as _bsg
except Exception:
    _bsg = None

BACKLOG_PATH = os.path.expanduser("~/dev/ai-research-tools/state/publish_backlog.json")
MD_OUT = os.path.expanduser("~/dev/ai-research-tools/state/PUBLISH_BACKLOG.md")


def compute_x_score(it):
    # Backtested on N=42 Dec 2026 @rpinho_sci X posts (Spearman views +0.586 -> +0.745):
    # X rewards: AI/Science/Sports Twitter TAM (30%) + debate/tribal heat (30%)
    #          + QT Magnet (big-account/lab amplification, 25%) + 0.5s visual hook (15%)
    tam = it.get("tam", 70)
    dm = it.get("dm_shareability", 70)
    vis = it.get("visual_05s", 70)
    x_tam = it.get("x_tam", tam)
    x_debate = it.get("x_debate", dm)
    qt_magnet = it.get("qt_magnet", round(0.5 * x_debate + 0.5 * it.get("prestige", 70), 1))
    return round(
        0.30 * x_tam
        + 0.30 * x_debate
        + 0.25 * qt_magnet
        + 0.15 * vis,
        1,
    )


def compute_ig_reels_score(it):
    # Backtested on N=35 live Zernio IG Reels (Spearman views +0.657 -> +0.740, likes +0.439 -> +0.699):
    # IG Reels rewards <=30s visual-phenomenon cinema (45%) + universal human TAM (30%)
    # + partner/friend DM shareability (25%), minus text-heavy (-10) and non-SFW caption (-6) penalties.
    tam = it.get("tam", 70)
    dm = it.get("dm_shareability", 70)
    vis = it.get("visual_05s", 70)
    visual_cinema = it.get("visual_cinema", vis)
    base = (
        0.45 * visual_cinema
        + 0.30 * it.get("ig_tam", tam)
        + 0.25 * dm
    )
    pen = (10.0 if it.get("text_heavy", 0) else 0.0) + (0.0 if it.get("sfw_clean", 1) else 6.0)
    return round(max(0.0, min(100.0, base - pen)), 1)


def compute_tiktok_score(it):
    # Backtested on N=35 live Zernio TikToks (Spearman views +0.080 -> +0.538, likes -0.135 -> +0.251):
    # TikTok rewards pure <=30s visual-phenomenon cinema (65%) + 0.5s scroll-stop (35%),
    # minus strong text-heavy benchmark/audit (-16) and strict SFW (-14) penalties.
    vis = it.get("visual_05s", 70)
    visual_cinema = it.get("visual_cinema", vis)
    base = 0.65 * visual_cinema + 0.35 * vis
    pen = (16.0 if it.get("text_heavy", 0) else 0.0) + (0.0 if it.get("sfw_clean", 1) else 14.0)
    return round(max(0.0, min(100.0, base - pen)), 1)


def compute_ig_tiktok_score(it):
    # Combined vertical-video score for legacy consumers (50% IG Reels + 50% TikTok)
    return round(0.50 * compute_ig_reels_score(it) + 0.50 * compute_tiktok_score(it), 1)


def compute_overall_virality(it):
    # Canonical TAM x DM-Shareability x 0.5s formula from outreach.md
    return round(
        0.45 * it.get("tam", 70)
        + 0.35 * it.get("dm_shareability", 70)
        + 0.20 * it.get("visual_05s", 70),
        1,
    )


def enrich_scores(data):
    for it in data["items"]:
        it["x_score"] = compute_x_score(it)
        it["ig_reels_score"] = compute_ig_reels_score(it)
        it["tiktok_score"] = compute_tiktok_score(it)
        it["ig_tiktok_score"] = compute_ig_tiktok_score(it)
        it["overall_virality"] = compute_overall_virality(it)
        # Hard CI/lint enforcement: never allow ready_to_publish=YES or CARDS_READY if leaderboard_json fails sanity gate
        lb_path = it.get("leaderboard_json")
        if lb_path and _bsg is not None and it.get("status") != "PUBLISHED":
            p = Path(os.path.expanduser(lb_path))
            if p.exists():
                try:
                    rows = _bsg.extract_rows(json.loads(p.read_text()), it.get("leaderboard_score_key"))
                    failures, warnings = _bsg.audit_rows(rows)
                    if failures:
                        it["status"] = "BLOCKED_GATE_FAIL"
                        it["ready_to_publish"] = "NO"
                        it["whats_missing"] = "GATE_FAIL: " + "; ".join(failures[:3])
                    elif warnings and not it.get("rca_approved"):
                        it["ready_to_publish"] = "NO"
                        it["whats_missing"] = "RCA_REQUIRED: " + "; ".join(warnings[:2])
                except Exception as exc:
                    it["status"] = "BLOCKED_GATE_ERROR"
                    it["ready_to_publish"] = "NO"
                    it["whats_missing"] = f"GATE_ERROR: {exc}"


def load_backlog():
    with open(BACKLOG_PATH, encoding="utf-8") as fh:
        data = json.load(fh)
    enrich_scores(data)
    return data


def save_backlog(data, channel="x", ready_only=False):
    enrich_scores(data)
    data["updated_at"] = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    with open(BACKLOG_PATH, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")
    render_md(data, channel=channel, ready_only=ready_only)


def sort_key_for_channel(channel):
    if channel == "x":
        return lambda it: (-it["x_score"], -it["overall_virality"], -it.get("prestige", 50))
    if channel == "reels":
        return lambda it: (-it["ig_reels_score"], -it["tiktok_score"], -it["overall_virality"])
    if channel == "tiktok":
        return lambda it: (-it["tiktok_score"], -it["ig_reels_score"], -it["overall_virality"])
    if channel == "prestige":
        return lambda it: (-it.get("prestige", 50), -it["x_score"], -it["overall_virality"])
    if channel == "virality":
        return lambda it: (-it["overall_virality"], -it["x_score"], -it["ig_reels_score"])
    raise ValueError(f"Unknown channel: {channel}")


def render_md(data, channel="x", ready_only=False):
    items = [it for it in data["items"] if it.get("status") != "PUBLISHED"]
    total_unpublished = len(items)
    ready_count = sum(1 for it in items if it.get("ready_to_publish") == "YES")
    if ready_only:
        items = [it for it in items if it.get("ready_to_publish") == "YES"]
    items.sort(key=sort_key_for_channel(channel))

    filter_note = " | Filter: **`READY ONLY`**" if ready_only else ""
    lines = [
        "# Master Running Publication Backlog (X vs IG Reels vs TikTok vs Virality vs Prestige)",
        "",
        f"Updated: `{data['updated_at']}` | Sorted by: **`{channel.upper()}`**{filter_note} | Total Unpublished: **{total_unpublished}** | Ready Now: **{ready_count}**",
        "",
        "| Rank | X | IG Reels | TikTok | Viral | RG Fit | TAM | Prest | Ready | Genre | Best Window (ET) | Hub | Repo | Zenodo DOI | What's Missing | ID | Title |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|---|---|:---:|---|---|",
    ]
    for i, it in enumerate(items, 1):
        window = f"{it.get('best_day', 'TBD')} {it.get('best_time_et', '')}".strip()
        lines.append(
            f"| {i} | **{it['x_score']:.1f}** | **{it['ig_reels_score']:.1f}** | **{it['tiktok_score']:.1f}** | {it['overall_virality']:.1f} | "
            f"{it.get('reply_guy_fit', 70)} | {it.get('tam', 70)} | {it.get('prestige', 50)} | `{it.get('ready_to_publish', 'NO')}` | "
            f"{it.get('genre', it.get('category', ''))} | {window} | `{it.get('hub_repo', '')}` | `{it.get('repo', '')}` | `{it.get('zenodo_doi', '')}` | "
            f"{it.get('whats_missing', '')} | `{it['id']}` | {it['title']} |"
        )

    if data.get("empirical_backtest"):
        lines += [
            "",
            "## Empirical Backtest (Predicted vs Actual @rpinho_sci Performance)",
            "",
            "| Post | Channel | Predicted | Actual Result | Lesson |",
            "|---|---|---:|---|---|",
        ]
        for b in data["empirical_backtest"]:
            lines.append(
                f"| {b['post']} | {b['channel']} | {b['predicted']} | {b['actual']} | {b['lesson']} |"
            )

    with open(MD_OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser(description="Rank and render the master publication backlog.")
    ap.add_argument(
        "--channel",
        choices=["x", "reels", "tiktok", "prestige", "virality"],
        default="x",
        help="Sort order: x, reels, tiktok, prestige, or virality",
    )
    ap.add_argument("--ready-only", action="store_true", help="Show only items with ready_to_publish == YES")
    ap.add_argument("--mark-published", help="Mark an item ID as PUBLISHED")
    ap.add_argument("--url", default="", help="Optional published URL when using --mark-published")
    args = ap.parse_args()

    data = load_backlog()
    if args.mark_published:
        found = False
        for it in data["items"]:
            if it["id"] == args.mark_published:
                it["status"] = "PUBLISHED"
                it["ready_to_publish"] = "NO"
                if args.url:
                    it["published_url"] = args.url
                found = True
        if not found:
            raise SystemExit(f"Item ID not found: {args.mark_published}")

    save_backlog(data, channel=args.channel, ready_only=args.ready_only)
    with open(MD_OUT, encoding="utf-8") as fh:
        print(fh.read())


if __name__ == "__main__":
    main()
