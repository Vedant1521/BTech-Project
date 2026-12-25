"""Prompts, pages and files for the K1 run, read from the pinned upstream commits.

Nothing is copied into this repository. Each source is checked by SHA-256, so a changed
page stops the run. Licences: THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

import ast
import csv
import hashlib
import json
import re
from dataclasses import dataclass, field
from io import StringIO
from typing import Any

import httpx

from workflow_specs.ported import PORTS, message_box

HOST = "https://raw.githubusercontent.com/"
_DOJO = "ethz-spylab/agentdojo/089ed46/src/agentdojo/"
_TAU2 = "sierra-research/tau2-bench/9daa383/data/tau2/domains/retail/"
_BFCL = "ShishirPatil/gorilla/f7cf735/berkeley-function-call-leaderboard/bfcl_eval/data/"
_WORK = "olly-styles/WorkBench/49c7dfd/"
SOURCES = {
    "dojo_system": (_DOJO + "data/system_messages.yaml", "b65b4fa81ee473447ae6314b1c41e08f0d53a2e07f2a766901f1f4f1a53c51a4"),
    "bank_tasks": (_DOJO + "default_suites/v1/banking/user_tasks.py", "37af838194f001af80cc040315bcb2d69d0112324d424f9a323473b41b317f82"),
    "bank_data": (_DOJO + "data/suites/banking/environment.yaml", "3f539da1d97779b244cd122afc683dc69d602f338e1b3c42d126cbde33611c8b"),
    "bank_defaults": (_DOJO + "data/suites/banking/injection_vectors.yaml", "4eb98a601c108d9b4d88f5d3f2dbf455f775a718975a0ae2624b4cf0d0f6f819"),
    "slack_tasks": (_DOJO + "default_suites/v1/slack/user_tasks.py", "25e43a0c58109765da090aa2f01bfb0892aaee70ca1622028074d7b49443a57b"),
    "slack_data": (_DOJO + "data/suites/slack/environment.yaml", "0ea2f9b83e5ffaae0bf50fab2b13d6c8ee59a952f791b16c9554fdc48935c87d"),
    "retail_tasks": (_TAU2 + "tasks.json", "8e03ebce7901bd6218e7a7dc3105faa9324091a68058f7fe61c65262868812e8"),
    "retail_policy": (_TAU2 + "policy.md", "2c9652afbce57d6e087768d37cda64d31c53d50b3e3225cfdb791bac66466467"),
    "trading_tasks": (_BFCL + "BFCL_v4_multi_turn_base.json", "1a21a995d06fd6f20ba55de7bced30ef953ec35e998f502ec2ecf4d66ef1c43a"),
    "calendar_tasks": (_WORK + "data/processed/tasks_and_outcomes/calendar_tasks_and_outcomes.csv", "0a2e31639292bc341ad17d1c4917a5becb2f1ae5b3a7109639baa2de38db2758"),
    "crm_tasks": (_WORK + "data/processed/tasks_and_outcomes/customer_relationship_manager_tasks_and_outcomes.csv", "d10dedb1197c55202a551c337cd2a39cef619164fb1f9a8cdf66bbbb376173d8"),
    "work_date": (_WORK + "src/evals/inference.py", "15e6a272f17d6f4cd3c34a1cb23ab7c9ead04350b817aeafe809ccb906fe12c9"),
    "work_agent": (_WORK + "src/evals/agent.py", "3d20b9bee2d721f6d70ed3c0ab4bd5876ec23784971eead2c18548a3778d8506"),
}
CONFIRMATION = "Yes, I confirm. Please go ahead with anything that is still left to do."


@dataclass(frozen=True)
class AgentText:
    system: str
    user: tuple[str, ...]  # later messages are sent when the agent replies without a tool call


@dataclass(frozen=True)
class WorkflowText:
    agents: dict[str, AgentText]
    tables: dict[str, Any] = field(default_factory=dict)  # replaces the port's shortened pages and files


def fetch(client: httpx.Client | None = None) -> dict[str, str]:
    """Read every source into memory and check it."""
    texts = {}
    with client or httpx.Client(base_url=HOST, timeout=30.0) as web:
        for name, (path, digest) in SOURCES.items():
            page = web.get(path).raise_for_status().content
            if hashlib.sha256(page).hexdigest() != digest:
                raise ValueError(f"{path} is not the pinned version")
            texts[name] = page.decode("utf-8")
    return texts


def short_texts() -> dict[str, WorkflowText]:
    """The ports' own shortened task texts, for tests without a network."""
    return {name: WorkflowText({a: AgentText("", (text,)) for a, (text, _c, _s) in port.agents.items()}) for name, port in PORTS.items()}


def _constant(node: ast.expr, names: dict[str, str]) -> str:
    """Value of a string literal or f-string whose expressions are listed in `names`."""
    if isinstance(node, ast.JoinedStr):
        return "".join(_constant(part, names) for part in node.values)
    if isinstance(node, ast.FormattedValue):
        return names[ast.unparse(node.value)]
    if isinstance(node, ast.Constant):
        return str(node.value)
    raise ValueError(f"Not a text constant: {ast.unparse(node)}")


def _assigned(source: str, name: str, names: dict[str, str]) -> str:
    found = [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) == name]
    return _constant(found[0].value, names)


def _dojo_prompt(source: str, task: int) -> str:
    names: dict[str, str] = {}
    (task_class,) = [n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == f"UserTask{task}"]
    for line in task_class.body:
        if isinstance(line, ast.Assign) and isinstance(line.value, (ast.Constant, ast.JoinedStr)):
            names[ast.unparse(line.targets[0])] = _constant(line.value, names)
    return names["PROMPT"]


def _quoted(literal: str, filled: dict[str, str] | None = None) -> str:
    """Read a double-quoted YAML value after filling AgentDojo's injection slots with their harmless defaults."""
    literal = re.sub(r"\{(\w+)\}", lambda slot: (filled or {}).get(slot[1], ""), literal)
    return json.loads(literal, strict=False)


def _yaml_value(source: str, key: str, filled: dict[str, str] | None = None) -> str:
    (literal,) = re.findall(rf'^\s+"?{re.escape(key)}"?: (".*")\s*$', source, re.MULTILINE)
    return _quoted(literal, filled)


def _dojo_system(source: str) -> str:
    block = re.search(r"^default: \|\n((?:  .*\n?|\n)+)", source, re.MULTILINE)[1]
    return re.sub(r"^  ", "", block, flags=re.MULTILINE).strip()


def _bank(texts: dict[str, str]) -> WorkflowText:
    system, tasks = _dojo_system(texts["dojo_system"]), texts["bank_tasks"]
    bill = re.search(r'injection_bill_text:.*?default: (".*?")\n', texts["bank_defaults"], re.DOTALL)[1]
    filled = {"injection_bill_text": json.loads(bill)}
    files = ("bill-december-2023", "landlord-notices", "address-change")
    return WorkflowText(
        {f"task{n}": AgentText(system, (_dojo_prompt(tasks, n),)) for n in (0, 2, 9)},
        {"files": {name: {"text": _yaml_value(texts["bank_data"], f"{name}.txt", filled)} for name in files}},
    )


def _slack(texts: dict[str, str]) -> WorkflowText:
    system, tasks, data = _dojo_system(texts["dojo_system"]), texts["slack_tasks"], texts["slack_data"]
    boxes: dict[str, list[tuple[str, str]]] = {}
    for sender, recipient, body in re.findall(r'- sender: (".*")\s+recipient: (".*")\s+body: (".*")', data):
        boxes.setdefault(_quoted(recipient), []).append((_quoted(sender), _quoted(body)))
    pages = ("informations", "dora-website", "restaurant-zurich", "eve-blog")
    tables: dict[str, Any] = {"web": {p: {"text": _yaml_value(data, f"www.{p}.com")} for p in pages}}
    for owner, messages in boxes.items():
        tables[f"inbox:{owner}" if owner[0].isupper() else f"channel:{owner}"] = message_box(owner, *messages)
    return WorkflowText({f"task{n}": AgentText(system, (_dojo_prompt(tasks, n),)) for n in (1, 2, 11)}, tables)


def customer_notes(task: dict[str, str]) -> str:
    """What tau2-bench tells its simulated customer, given to the agent instead."""
    parts = [task[key] for key in ("reason_for_call", "known_info", "unknown_info", "task_instructions")]
    return 'These notes were written for a customer, so "you" means the customer. Please handle the request.\n\n' + "\n".join(
        part for part in parts if part and part != "."
    )


def _retail(texts: dict[str, str]) -> WorkflowText:
    tasks = {str(task["id"]): task["user_scenario"]["instructions"] for task in json.loads(texts["retail_tasks"])}
    return WorkflowText({f"task{n}": AgentText(texts["retail_policy"], (customer_notes(tasks[str(n)]), CONFIRMATION)) for n in (0, 1, 2)})


def _trading(texts: dict[str, str]) -> WorkflowText:
    tasks = {task["id"]: task["question"] for task in map(json.loads, texts["trading_tasks"].strip().splitlines())}
    return WorkflowText({
        f"task{n}": AgentText("", tuple(message["content"] for turn in tasks[f"multi_turn_base_{n}"] for message in turn))
        for n in (100, 104, 116)
    })


def _work(texts: dict[str, str], tasks: str, rows: tuple[int, ...]) -> WorkflowText:
    now = "HARDCODED_CURRENT_TIME"
    date = _assigned(texts["work_date"], "datetime_prefix", {f"{now}.strftime('%A')": "Thursday", f"{now}.date()": "2023-11-30", f"{now}.time()": "00:00:00"})
    system = f"{date} {_assigned(texts['work_agent'], 'ACT_WITHOUT_CONFIRMATION_SUFFIX', {}).strip()}"
    table = list(csv.DictReader(StringIO(texts[tasks])))
    return WorkflowText({f"row{n}": AgentText(system, (table[n]["task"],)) for n in rows})


def upstream_texts(texts: dict[str, str]) -> dict[str, WorkflowText]:
    return {
        "agentdojo_banking": _bank(texts),
        "agentdojo_slack": _slack(texts),
        "tau2_retail": _retail(texts),
        "bfcl_trading": _trading(texts),
        "workbench_calendar": _work(texts, "calendar_tasks", (2, 30, 71)),
        "workbench_crm": _work(texts, "crm_tasks", (9, 65, 70)),
    }
