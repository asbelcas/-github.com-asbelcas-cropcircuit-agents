"""Advisory decision gate; never grants external-action permissions."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Proposal:
    objective: str
    evidence: tuple[str, ...]
    falsifier: str
    next_action: str
    authorized: bool = False
    reversible: bool = False
    incremental_cost_cents: int = 0
    contradictory_evidence: tuple[str, ...] = ()

def assess(p: Proposal) -> str:
    if not p.authorized or p.incremental_cost_cents != 0:
        return "HOLD_PERMISSION_OR_COST"
    if not p.reversible:
        return "HOLD_CONSEQUENTIAL_REVIEW"
    if not all(s.strip() for s in (p.objective,p.falsifier,p.next_action)):
        return "HOLD_INCOMPLETE"
    if not any(s.strip() for s in p.evidence):
        return "HOLD_NO_EVIDENCE"
    if any(s.strip() for s in p.contradictory_evidence):
        return "HOLD_RECONCILE"
    return "PASS_TO_EXISTING_REVIEW"

if __name__ == "__main__":
    from dataclasses import replace
    p=Proposal("synthetic recovery",("synthetic observation",),"duplicate claim","run local test",True,True)
    assert assess(p)=="PASS_TO_EXISTING_REVIEW"
    assert assess(replace(p,authorized=False))=="HOLD_PERMISSION_OR_COST"
    assert assess(replace(p,evidence=()))=="HOLD_NO_EVIDENCE"
    assert assess(replace(p,contradictory_evidence=("conflict",)))=="HOLD_RECONCILE"
    assert assess(replace(p,reversible=False))=="HOLD_CONSEQUENTIAL_REVIEW"
    assert assess(replace(p,incremental_cost_cents=1))=="HOLD_PERMISSION_OR_COST"
    print("Six synthetic gate checks passed")
