"""Current digest ideas from the append-only lane ledgers."""
from datetime import datetime, timezone

import idea_policy
import rh


def utc(stamp):
    return stamp.astimezone(timezone.utc) if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def created_at(row):
    return utc(datetime.fromisoformat(row['created'].replace('Z', '+00:00')))


def merge_states(ledgers):
    """Append order within a ledger, event time between copies of the same lane."""
    current = {}
    for history in ledgers:
        for key, row in rh.latest(history).items():
            if key not in current or utc(idea_policy.parse_event_time(row)) > utc(idea_policy.parse_event_time(current[key])):
                current[key] = row
    return current.values()
