"""Finite guarded bit-vector operations with dependency sets derived from their semantics."""
from dataclasses import dataclass

from .models import EventFootprint


@dataclass(frozen=True)
class BitOp:
    actor: str
    action: str
    require_set: int = 0
    require_clear: int = 0
    set_bits: int = 0
    clear_bits: int = 0
    observe_bits: int = 0
    ack: str = "ack"

    def __post_init__(self):
        masks = (self.require_set,self.require_clear,self.set_bits,self.clear_bits,self.observe_bits)
        if any(not isinstance(v,int) or v<0 for v in masks) or (self.set_bits & self.clear_bits):
            raise ValueError("Invalid bit operation")
        if self.require_set & self.require_clear:
            raise ValueError("Unsatisfiable bit guard")

    @property
    def reads(self):
        return self.require_set | self.require_clear | self.observe_bits

    @property
    def writes(self):
        return self.set_bits | self.clear_bits


class BitWorkflow:
    """Only the supplied masks affect guards, replies or world state. No implicit monitor."""
    def __init__(self, name, operations, initial, max_depth):
        self.name,self.initial,self.max_depth=name,initial,max_depth
        self.operations={(op.actor,op.action):op for op in operations}
        if len(self.operations)!=len(operations):
            raise ValueError("Duplicate action key")

    def initial_state(self):
        return self.initial

    def enabled_actions(self,state):
        return [key for key,op in self.operations.items()
                if (state & op.require_set)==op.require_set and not (state & op.require_clear)]

    def step_with_footprint(self,state,actor,action):
        op=self.operations[actor,action]
        if (state & op.require_set)!=op.require_set or state & op.require_clear:
            raise ValueError("Disabled action")
        nxt=(state | op.set_bits) & ~op.clear_bits
        def keys(mask):
            return frozenset(str(i) for i in range(mask.bit_length()) if mask & (1<<i))
        r,w=keys(op.reads),keys(op.writes)
        reply=(op.ack,state & op.observe_bits) if op.observe_bits else op.ack
        return nxt,reply,(),EventFootprint(r,w,r,w,w,action)

    def has_unfinished_work(self,state):
        return bool(self.enabled_actions(state))

    def persistent_choices(self):
        """Singleton persistent sets for one-shot, actor-exclusive operations.

        Enabling and observation masks include every future operation, including
        disabled ones. Only admit finite monotone systems: a competing infinite
        path could omit the singleton at the horizon.
        """
        ops=self.operations
        writes_set=0
        writes_clear=0
        for op in ops.values():
            writes_set |= op.set_bits
            writes_clear |= op.clear_bits
            if not ((op.require_clear & op.set_bits) or (op.require_set & op.clear_bits)):
                return frozenset()
        if writes_set & writes_clear:
            return frozenset()
        return frozenset(key for key,op in ops.items() if all(
            key==other_key or (op.actor!=other.actor and
            not op.writes & (other.writes | other.reads) and not other.writes & op.reads)
            for other_key,other in ops.items()))
