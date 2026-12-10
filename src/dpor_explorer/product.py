"""Finite asynchronous product of isolated actor-local instruction sequences.

Each step changes exactly one program counter. Replies and monitor events
depend only on the actor's own instruction and are delivered to that actor.
The state constructor supplies these semantics for all input programs.
"""
from dataclasses import dataclass
from .models import EventFootprint


@dataclass(frozen=True)
class Instruction:
    action: str
    reply: str = "ack"
    violations: tuple = ()


class LocalProduct:
    def __init__(self, name, programs):
        self.name = name
        self.actors = tuple(programs)
        self.programs = tuple(tuple(programs[a]) for a in self.actors)
        self.max_depth = sum(map(len, self.programs))
        self.has_violations = any(i.violations for p in self.programs for i in p)

    def initial_state(self):
        return (0,) * len(self.programs)

    def enabled_actions(self, positions):
        return [(actor, program[pos].action) for actor, program, pos in
                zip(self.actors, self.programs, positions, strict=True) if pos < len(program)]

    def step_with_footprint(self, state, actor, action):
        idx = self.actors.index(actor)
        ins = self.programs[idx][state[idx]]
        if ins.action != action:
            raise ValueError((actor, action))
        updated = list(state)
        updated[idx] += 1
        key = frozenset({actor})
        writes = key | {"$monitor"} if ins.violations else key
        fp = EventFootprint(key, writes, key, writes, key, action)
        return tuple(updated), ins.reply, ins.violations, fp

    def has_unfinished_work(self, state):
        return any(pos < len(p) for pos, p in zip(state, self.programs, strict=True))
