"""Topic embargoes for social posting, read from a local file.

The file (default ~/.config/rstack/embargo.txt, or $RSTACK_EMBARGO_FILE) has one rule per line:

    <topic>  <regex>          # comment

A topic may have several lines. Matching is case-insensitive. Text that matches a topic is blocked
unless that topic is passed with --allow-embargo TOPIC, which the owner's explicit green light alone
justifies. No file means no embargo; a file that cannot be read or parsed blocks everything.
"""
import os
import re

DEFAULT_FILE = os.path.expanduser(os.environ.get("RSTACK_EMBARGO_FILE", "~/.config/rstack/embargo.txt"))


class EmbargoConfigError(ValueError):
    pass


def load(path: str | None = None) -> dict[str, list[re.Pattern]]:
    path = os.path.expanduser(path or DEFAULT_FILE)
    rules: dict[str, list[re.Pattern]] = {}
    if not os.path.exists(path):
        return rules
    try:
        with open(path, encoding="utf-8") as f:
            for n, raw in enumerate(f, 1):
                line = raw.split("#", 1)[0].strip() if not raw.lstrip().startswith("#") else ""
                if not line:
                    continue
                parts = line.split(None, 1)
                if len(parts) != 2:
                    raise EmbargoConfigError(f"{path}:{n}: expected '<topic> <regex>'")
                rules.setdefault(parts[0].lower(), []).append(re.compile(parts[1], re.I))
    except (OSError, re.error) as e:
        raise EmbargoConfigError(f"{path}: {e}") from e
    return rules


def check(text: str, allow: list[str] | None = None, path: str | None = None) -> list[str]:
    """Return one failure message per embargoed topic found in text (empty list = clear)."""
    allowed = {a.lower() for a in (allow or [])}
    fails = []
    for topic, pats in load(path).items():
        if topic not in allowed and any(p.search(text) for p in pats):
            fails.append(f"social embargo on '{topic}' is active: pass --allow-embargo {topic} "
                         "only after the owner's explicit green light")
    return fails
