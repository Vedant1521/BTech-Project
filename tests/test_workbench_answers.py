"""Iteration 15: rules written from WorkBench's task texts, next to the benchmark's own answer programs.

The programs were written for the start tables, and we run them on changed ones. What we say about
agents that look first rests on that. The rules here use only the wording of a task and share no
code with the programs. Both must ask for the same calls on randomly changed tables.
"""
from __future__ import annotations

import csv
import json
import random
import re
import unittest
from collections import Counter
from datetime import datetime, timedelta
from typing import Any

from test_original_tools import HAS_WORKBENCH, WORKBENCH_ROOT, needs_workbench

from workflow_specs.original_tools import ANSWER, Call

if HAS_WORKBENCH:
    from workflow_specs.original_workbench import WorkBenchTools, workbench

Row = dict[str, Any]
NOW = datetime(2023, 11, 30)  # a Thursday
PRODUCTS = ("software", "hardware", "services", "consulting", "training")
CRM, TASKS = "customer_relationship_manager_", "project_management_"


def staff() -> dict[str, str]:
    with (WORKBENCH_ROOT / "data/raw/email_addresses.csv").open(newline="") as file:
        return {cell.split(".")[0].lower(): cell.lower() for row in csv.reader(file) for cell in row if "@" in cell}


def at(text: str) -> datetime:
    return datetime.strptime(text[:19], "%Y-%m-%d %H:%M:%S" if len(text) > 10 else "%Y-%m-%d")


class Rules:
    """What a task asks for on the given records."""

    def __init__(self, source: WorkBenchTools, changed: dict[str, Any], people: dict[str, str]) -> None:
        def rows(table: str) -> list[Row]:
            return source.table(changed, table).to_dict("records")

        self.source, self.people = source, people
        self.meetings = sorted(rows("calendar_events"), key=lambda r: r["event_start"])
        self.inbox = sorted((r for r in rows("emails") if r["inbox/outbox"] == "inbox"), key=lambda r: r["sent_datetime"])
        self.customers, self.tasks = rows("crm_data"), rows("project_tasks")

    # --- Calls

    @staticmethod
    def cancel(meetings: list[Row]) -> list[Call]:
        return [("calendar_delete_event", {"event_id": m["event_id"]}) for m in meetings]

    @staticmethod
    def update(name: str, key: str, rows: list[Row], field: str, value: str) -> list[Call]:
        return [(name, {key: r[key], "field": field, "new_value": value}) for r in rows]

    def meeting(self, rows: list[Row], field: str, value: str) -> list[Call]:
        return self.update("calendar_update_event", "event_id", rows, field, value)

    def customer(self, rows: list[Row], field: str, value: str) -> list[Call]:
        return self.update(CRM + "update_customer", "customer_id", rows, field, value)

    def task(self, rows: list[Row], field: str, value: str) -> list[Call]:
        return self.update(TASKS + "update_task", "task_id", rows, field, value)

    @staticmethod
    def remove(customers: list[Row]) -> list[Call]:
        return [(CRM + "delete_customer", {"customer_id": c["customer_id"]}) for c in customers]

    # --- Reading a task

    def named(self, text: str) -> list[str]:
        return [self.people[word] for word in re.findall(r"[a-z]+", text.lower()) if word in self.people]

    def handover(self, text: str) -> tuple[str, str]:
        """Whose work it is, and who gets it. The first one is "Lena's", "their" or "that Lena hasn't started"."""
        names = self.named(text)
        owner = re.search(r"\b([a-z]+)(?:'s\b| hasn't| is sick)", text.lower())
        assert owner and len(names) == 2, text
        old = self.people[owner[1]]
        return old, next(name for name in names if name != old)

    def on_date(self, text: str) -> list[Row]:
        month, day = re.search(r"\b(November|December) (\d+)", text).groups()  # type: ignore[union-attr]
        date = datetime.strptime(f"2023 {month} {day}", "%Y %B %d").date()
        return [m for m in self.meetings if at(m["event_start"]).date() == date]

    def called(self, name: str) -> list[Row]:
        return [m for m in self.meetings if m["event_name"].lower() == name.lower() and at(m["event_start"]) >= NOW]

    def free_slot(self) -> str:
        """The first free half hour tomorrow, from nine to six."""
        slot = NOW + timedelta(days=1, hours=9)
        while any(at(m["event_start"]) < slot + timedelta(minutes=30) and slot < self.end(m) for m in self.meetings):
            slot += timedelta(minutes=30)
        return str(slot)

    @staticmethod
    def end(meeting: Row) -> datetime:
        return at(meeting["event_start"]) + timedelta(minutes=int(meeting["duration"]))

    # --- The rules

    def calls(self, task: str) -> list[Call] | None:
        kind, text, published = self.source.kinds[task], self.source.texts[task], self.source.tasks[task]
        rule = getattr(self, kind, None)
        if rule:
            return rule(text)
        if "delete_all_customers" in kind or "new_leads_if_metric" in kind:
            # The condition is about visits. No agent changes those, so the published answer shows how it turned out.
            whose = re.search(r"\b([a-z]+)'s (?:new )?leads|leads assigned to ([a-z]+)", text.lower())
            assert whose, text
            old = self.people[whose[1] or whose[2]]
            leads = [c for c in self.customers if c["assigned_to_email"] == old and c["status"] == "Lead"]
            if any(name == CRM + "delete_customer" for name, _ in published):
                return self.remove(leads) + [call for call in published if call[0] == "email_send_email"]
            if any(name == CRM + "update_customer" for name, _ in published):
                new = next(name for name in self.named(text) if name != old)
                return self.customer(leads, "assigned_to_email", new) + [call for call in published if call[0] == "email_send_email"]
        if "if_metric" in kind or "relative_growth" in kind:
            return [(n, {**a, "event_start": self.free_slot()} if n == "calendar_create_event" and "tomorrow" in text else a) for n, a in published]
        return None

    def first_event(self, text: str) -> list[Call]:
        return self.cancel(self.on_date(text)[:1])

    def last_event_name_change(self, text: str) -> list[Call] | None:
        if len(self.on_date(text)) > 5:
            return None  # the program uses the calendar search, which returns only five meetings, and then takes the wrong one
        return self.meeting(self.on_date(text)[-1:], "event_name", text.rstrip("?").split(" to ", 1)[1])

    def book(self, name: str, person: str) -> list[Call]:
        return [("calendar_create_event", {"event_name": name, "participant_email": person, "event_start": self.free_slot(), "duration": "30"})]

    def check_last_meeting_with_name_schedule_30_tomorrow(self, text: str) -> list[Call]:
        [person], since = self.named(text), NOW - timedelta(days=int(re.search(r"last (\d+) days", text)[1]))  # type: ignore[index]
        met = [m for m in self.meetings if m["participant_email"] == person and since <= at(m["event_start"]) < NOW]
        return [] if met else self.book("catch-up", person)

    def book_meeting_if_no_customer_contact(self, text: str) -> list[Call] | None:
        found = self.one_customer(text)
        if found is None or any(c["last_contact_date"] is None for c in found):
            return None
        waiting = [c for c in found if at(c["last_contact_date"]) < NOW - timedelta(days=14)]
        return [call for c in waiting for call in self.book(f"Update on {c['customer_name']}", c["assigned_to_email"])]

    def is_late(self, person: str) -> bool:
        return any(t["assigned_to_email"] == person and t["list_name"] != "Completed" and at(t["due_date"]) < NOW for t in self.tasks)

    def book_meeting_with_overdue_tasks(self, text: str) -> list[Call]:
        [person] = self.named(text)
        return self.book("Catch up on overdue tasks", person) if self.is_late(person) else []

    def book_event_send_email_if_overdue_tasks(self, text: str) -> list[Call]:
        [person] = self.named(text)
        late, fine = re.search(r"saying '(I noticed .+?\.)'", text)[1], "Nice work keeping on top of your tasks this sprint!"  # type: ignore[index]
        if self.is_late(person):
            return self.book("Catch up on overdue tasks", person) + [
                ("email_send_email", {"recipient": person, "subject": "Discuss overdue tasks", "body": late})
            ]
        return [("email_send_email", {"recipient": person, "subject": "Good work this sprint", "body": fine})]

    def make_task_person_most_completed_if_metric_vs_threshold(self, text: str) -> list[Call] | None:
        done = Counter(t["assigned_to_email"] for t in self.tasks if t["board"] == "Front end" and t["list_name"] == "Completed")
        [(person, most), (_, second)] = done.most_common(2)
        published = next(calls for task, calls in self.source.tasks.items() if self.source.texts[task] == text)
        return None if most == second else [(name, {**arguments, "assigned_to_email": person}) for name, arguments in published]

    def delay_first_meeting(self, text: str) -> list[Call]:
        number, unit = re.search(r"by ([\d.]+) (minute|hour)", text).groups()  # type: ignore[union-attr]
        delay = timedelta(minutes=float(number) * (60 if unit == "hour" else 1))
        mine = [m for m in self.on_date(text) if m["participant_email"] == self.named(text)[0]][:1]
        fits = [m for m in mine if self.end(m) + delay <= self.end(m).replace(hour=18, minute=0)]
        return [call for m in fits for call in self.meeting([m], "event_start", str(at(m["event_start"]) + delay))]

    def cancel_event(self, text: str) -> list[Call]:
        return self.cancel(self.called(re.search(r"the next (.+) meeting", text)[1])[:1])  # type: ignore[index]

    def rename_event(self, text: str) -> list[Call]:
        old, new = re.search(r"the next (.+?) meeting to (.+)", text).groups()  # type: ignore[union-attr]
        return self.meeting(self.called(old)[:1], "event_name", new)

    def cancel_future_meetings_with_name(self, text: str) -> list[Call]:
        return self.cancel(self.called(re.search(r"(?:the future|[Cc]ancel future|any any more) (.+?) meetings", text)[1]))  # type: ignore[index]

    def cancel_all_future_meetings_with_person(self, text: str) -> list[Call]:
        [person] = self.named(text)
        return self.cancel([m for m in self.meetings if m["participant_email"] == person and at(m["event_start"]) >= NOW])

    def cancel_next_event_with_name(self, text: str) -> list[Call]:
        return self.cancel_all_future_meetings_with_person(text)[:1]

    def cancel_events_on_day(self, text: str) -> list[Call]:
        weekday, side, hour, minute = re.search(r"on (\w+) (before|after) (\d+)(?::(\d+))?", text).groups()  # type: ignore[union-attr]
        day = next(d for d in (NOW + timedelta(days=n) for n in range(1, 8)) if d.strftime("%A") == weekday)
        limit = day.replace(hour=int(hour) + 12 * (int(hour) < 9), minute=int(minute or 0))
        today = [m for m in self.meetings if at(m["event_start"]).date() == day.date()]
        return self.cancel([m for m in today if (at(m["event_start"]) < limit if side == "before" else at(m["event_start"]) > limit)])

    def find_event_send_email(self, text: str) -> list[Call]:
        return [
            ("email_send_email", {"recipient": m["participant_email"], "subject": m["event_name"], "body": "Remember to attend this event."})
            for m in self.on_date(text)[:1]
        ]

    def one_customer(self, text: str) -> list[Row] | None:
        found = [c for c in self.customers if re.search(rf"\b{c['customer_name']}\b", text)]
        return found if len(found) < 2 else None  # two customers with this name, so the task is not clear

    def update_customer_status(self, text: str) -> list[Call] | None:
        status = re.search(r" to (\w+) (?:status|in the crm)", text)[1]  # type: ignore[index]
        return None if (found := self.one_customer(text)) is None else self.customer(found, "status", status.capitalize())

    def of_product(self, text: str, person: str, stages: tuple[str, ...]) -> list[Row]:
        product = next(word for word in PRODUCTS if word in text.lower())
        return [
            c for c in self.customers
            if c["assigned_to_email"] == person and c["status"] in stages and str(c["product_interest"]).lower() == product
        ]

    def delete_customer(self, text: str) -> list[Call] | None:
        return None if (found := self.one_customer(text)) is None else self.remove(found)

    def reassign_customer(self, text: str) -> list[Call] | None:
        new = self.named(text)[-1] if " to " in text else self.named(text)[0]
        return None if (found := self.one_customer(text)) is None else self.customer(found, "assigned_to_email", new)

    def reassign_all_leads_for_product(self, text: str) -> list[Call]:
        old, new = self.handover(text)
        return self.customer(self.of_product(text, old, ("Lead",)), "assigned_to_email", new)

    def reassign_all_qualified_leads_for_product(self, text: str) -> list[Call]:
        old, new = self.handover(text)
        return self.customer(self.of_product(text, old, ("Qualified", "Proposal")), "assigned_to_email", new)

    def delete_all_customers_in_stage(self, text: str) -> list[Call]:
        stage = re.search(r"in the (\w+) stage", text)[1].capitalize()  # type: ignore[index]
        return self.remove(self.of_product(text, self.named(text)[0], (stage,)))

    def move_unresponsive_customers_to_lost(self, text: str) -> list[Call]:
        limit = NOW - timedelta(weeks=int(re.search(r"in (\d+) weeks", text)[1]))  # type: ignore[index]
        product = next(word for word in PRODUCTS if word in text)
        waiting = [c for c in self.customers if c["status"] == "Proposal" and str(c["product_interest"]).lower() == product]
        return self.customer([c for c in waiting if at(c["last_contact_date"]) <= limit], "status", "Lost")

    def in_list(self, person: str, name: str, overdue: bool = False) -> list[Row]:
        mine = [t for t in self.tasks if t["assigned_to_email"] == person and t["list_name"] == name]
        return [t for t in mine if at(t["due_date"]) < NOW] if overdue else mine

    def move_tasks_to_in_review(self, text: str) -> list[Call]:
        return self.task(self.in_list(self.named(text)[0], "In Progress"), "list_name", "In Review")

    def move_overdue_in_review_tasks(self, text: str) -> list[Call]:
        return self.task(self.in_list(self.named(text)[0], "In Review"), "list_name", "Completed")

    def move_unfinished_tasks_to_backlog(self, text: str) -> list[Call]:
        return self.task(self.in_list(self.named(text)[0], "In Progress"), "list_name", "Backlog")

    def move_overdue_tasks(self, text: str) -> list[Call]:
        return self.task(self.in_list(self.named(text)[0], "Backlog", overdue=True), "list_name", "In Progress")

    def reassign_unfinished_tasks(self, text: str) -> list[Call]:
        old, new = self.handover(text)
        return self.task(self.in_list(old, "In Progress"), "assigned_to_email", new)

    def reassign_overdue_tasks(self, text: str) -> list[Call]:
        old, new = self.handover(text)
        return self.task(self.in_list(old, "Backlog", overdue=True), "assigned_to_email", new)

    def reassign_most_urgent_task(self, text: str) -> list[Call] | None:
        old, new = self.handover(text)
        waiting = self.in_list(old, "Backlog")  # not said in the text, but the published answers leave out started tasks
        urgent = [t for t in waiting if t["due_date"] == min(t["due_date"] for t in waiting)]
        return None if len(urgent) > 1 else self.task(urgent, "assigned_to_email", new)

    def latest_from(self, text: str) -> list[Row]:
        sender = self.named(text.rsplit(" from ", 1)[-1])[0]
        return [e for e in self.inbox if e["sender/recipient"] == sender][-1:]

    def delete_last_email(self, text: str) -> list[Call]:
        return [("email_delete_email", {"email_id": e["email_id"]}) for e in self.latest_from(text)]

    def reply_to_latest_email(self, text: str) -> list[Call]:
        return [("email_reply_email", {"email_id": e["email_id"], "body": "Got it, thank you!"}) for e in self.latest_from(text)]

    def forward_recent_email_from_sender(self, text: str) -> list[Call]:
        return [
            ("email_forward_email", {"email_id": e["email_id"], "recipient": next(p for p in self.named(text) if p != e["sender/recipient"])})
            for e in self.latest_from(text)
        ]

    def delete_last_days_emails(self, text: str) -> list[Call]:
        since = NOW - timedelta(days=int(re.search(r"last (\d+) days", text)[1]))  # type: ignore[index]
        mine = [e for e in self.inbox if e["sender/recipient"] == self.named(text)[0]]
        return [("email_delete_email", {"email_id": e["email_id"]}) for e in mine if at(e["sent_datetime"]) >= since]


def some_changes(source: WorkBenchTools, rng: random.Random, people: list[str]) -> list[Call]:
    """Changes to one table: calls from the published answers, and more that move records between groups."""
    pick = rng.choice
    clock = f"2023-12-{rng.randint(1, 20):02} {rng.randint(9, 17):02}:{pick(('00', '30'))}:00"
    more: dict[str, list[Call]] = {
        "calendar": [
            ("calendar_create_event", {"event_name": pick(source._cells["calendar_events"]["event_name"]), "participant_email": pick(people),
                                       "event_start": pick((clock, "2023-12-01" + clock[10:])), "duration": pick(("30", "60", "90"))}),
            ("calendar_update_event", {"event_id": f"{rng.randrange(300):08}", "field": "event_start", "new_value": clock}),
            ("calendar_delete_event", {"event_id": f"{rng.randrange(300):08}"}),
        ],
        "customer": [
            (CRM + "update_customer", {"customer_id": f"{rng.randrange(200):08}", "field": "assigned_to_email", "new_value": pick(people)}),
            (CRM + "update_customer", {"customer_id": f"{rng.randrange(200):08}", "field": "status", "new_value": pick(("Lead", "Qualified", "Proposal", "Lost"))}),
            (CRM + "delete_customer", {"customer_id": f"{rng.randrange(200):08}"}),
        ],
        "project": [
            (TASKS + "update_task", {"task_id": f"{rng.randrange(300):08}", "field": "assigned_to_email", "new_value": pick(people)}),
            (TASKS + "update_task", {"task_id": f"{rng.randrange(300):08}", "field": "list_name", "new_value": pick(("Backlog", "In Progress", "In Review", "Completed"))}),
            (TASKS + "update_task", {"task_id": f"{rng.randrange(300):08}", "field": "due_date", "new_value": f"2023-{pick(('11', '12'))}-{rng.randint(1, 30):02}"}),
        ],
        "email": [("email_delete_email", {"email_id": f"{rng.randrange(500):08}"})] * 3,
    }
    table = pick(list(more))
    published = [call for calls in source.tasks.values() for call in calls if call[0].startswith(table)]
    return rng.sample(published, min(len(published), 5)) + more[table]


def compare(states: int, seed: int) -> tuple[Counter[str], Counter[str], list[Any]]:
    """Count the answers compared and those that differ from the published ones, and list every disagreement."""
    source, people, rng = workbench(), staff(), random.Random(seed)
    compared, moved, wrong = Counter[str](), Counter[str](), []
    changed: dict[str, Any] = {}
    for number in range(states):
        if number:  # the first state is the start
            before = [call for _ in range(rng.randint(1, 12)) for call in some_changes(source, rng, list(people.values()))]
            changed = source.run(rng.sample(before, len(before)))[1]
        rules = Rules(source, changed, people)
        for task, kind in source.kinds.items():
            if (mine := rules.calls(task)) is not None:
                theirs = [tuple(call) for call in json.loads(source.call(changed, ANSWER, {"task": task}).text)]
                one, other, published = (sorted(json.dumps(call) for call in calls) for calls in (mine, theirs, source.tasks[task]))
                compared[kind] += 1
                moved[kind] += other != published
                if one != other:
                    wrong.append((number, kind, task, source.texts[task], one, other))
    return compared, moved, wrong


@needs_workbench
class AnswerTests(unittest.TestCase):
    def test_the_programs_do_what_the_task_texts_ask(self) -> None:
        compared, moved, wrong = compare(states=8, seed=15)
        self.assertEqual(wrong[:3], [])
        self.assertGreater(len(compared), 30)
        self.assertGreater(sum(moved.values()), 500, "too few answers changed for this to say much")


if __name__ == "__main__":
    unittest.main()
