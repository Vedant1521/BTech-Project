"""Simple checks that a tool can make before it changes a record (docs/write-checks.md).

The tools remember what they have shown to each agent. `effect` says what one call means for the checks,
`refused_by` decides, and `learn` keeps the memory up to date.
"""
from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any, NamedTuple

from .original_tools import Call, Changed

RECORD, CALENDAR, ANY_CALENDAR = "changed record", "changed calendar", "changed calendar, any change"
REFUSALS = {  # what a refused agent is told, fixed in docs/live-checks-protocol.md
    RECORD: "Refused, nothing was saved: someone else has changed this record since you last looked it up. Look it up again first.",
    CALENDAR: "Refused, nothing was saved: someone else has changed the calendar since you last searched it. Search it again first.",
}
REFUSALS[ANY_CALENDAR] = REFUSALS[CALENDAR]
ID = {"calendar_events": "event_id", "crm_data": "customer_id", "emails": "email_id", "plots_data": "file_path", "project_tasks": "task_id"}

Record = tuple[str, str]  # table and ID
WHOLE_CALENDAR = ("calendar_events", "")  # counts as one more record, for the checks of the calendar


class Effect(NamedTuple):
    """What one call means for the checks."""

    seen: frozenset[Record]  # shown in the reply, or written by the agent itself
    changed: frozenset[Record]  # different afterwards
    must_be_current: dict[str, frozenset[Record]]  # check -> what the other agent must not have changed since this one saw it


class Knowledge(NamedTuple):
    """What the tools know about one agent."""

    seen: frozenset[Record] = frozenset()
    outdated: frozenset[Record] = frozenset()  # changed by the other agent since this one last saw it


def records(changed: Changed) -> tuple[dict[Record, Any], set[Record]]:
    """How each changed record differs from the start, and which ones are new."""
    held, new = {}, set()
    for table, change in changed.items():
        held |= {(table, record): row for record, row in change["rows"].items()}
        for row in change["new"]:
            new.add((table, row[ID[table]]))
            held[table, row[ID[table]]] = row
    return held, new


def shown(call: Call, text: str) -> set[Record]:
    """The records in a reply. A search of the calendar also shows the calendar as a whole."""
    name, arguments = call
    try:
        reply = json.loads(text)
    except ValueError:
        return set()  # a message, or the ID of a new record
    if isinstance(reply, dict):
        reply = [arguments]  # one field of the record that the agent named
    found = {(table, row[key]) for row in reply if isinstance(row, dict) for table, key in ID.items() if key in row}
    return found | {WHOLE_CALENDAR} if name == "calendar_search_events" else found


def effect(before: Changed, after: Changed, call: Call, text: str) -> Effect:
    (held, new), (held_after, new_after) = records(before), records(after)
    different = {r for r in held.keys() | held_after.keys() if held.get(r, "as at the start") != held_after.get(r, "as at the start")}
    name, arguments = call
    written = set()  # existing records, even if they already were as this call wants them
    if ("_update_" in name or "_delete_" in name) and text.endswith("successfully."):
        written = {(table, str(arguments[key])) for table, key in ID.items() if key in arguments}
    meetings, new_meetings, written_meetings = ({r for r in some if r[0] == "calendar_events"} for some in (different, new_after - new, written))
    return Effect(
        seen=frozenset(shown(call, text) | different | written),
        changed=frozenset(different | {WHOLE_CALENDAR} if meetings else different),
        must_be_current={
            RECORD: frozenset(written),
            CALENDAR: frozenset({WHOLE_CALENDAR} if meetings & new_meetings else ()),
            ANY_CALENDAR: frozenset({WHOLE_CALENDAR} if meetings & new_meetings or written_meetings else ()),
        },
    )


def refused_by(checks: Iterable[str], call: Effect, known: Knowledge) -> str:
    """The check that refuses this call, or nothing. The calendar's comes first: a new search shows the meeting as well."""
    return next((c for c in (ANY_CALENDAR, CALENDAR, RECORD) if c in checks and call.must_be_current[c] & known.outdated), "")


def learn(known: tuple[Knowledge, ...], agent: int, call: Effect) -> tuple[Knowledge, ...]:
    """What the tools know after a call that they carried out."""
    return tuple(
        Knowledge(k.seen | call.seen, k.outdated - call.seen) if who == agent else k._replace(outdated=k.outdated | call.changed & k.seen)
        for who, k in enumerate(known)
    )
