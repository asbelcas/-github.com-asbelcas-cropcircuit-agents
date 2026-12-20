"""CropCircuit commercial fulfillment ledger. No external side effects.
Only authorized, funded assignments may enter fulfillment.
Payment evidence must be verified externally before recording.
"""
import sqlite3
import json
from decimal import Decimal

class Commerce:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("""CREATE TABLE IF NOT EXISTS orders (
            id TEXT PRIMARY KEY, scope TEXT NOT NULL, cents INTEGER NOT NULL,
            agreement TEXT NOT NULL, state TEXT NOT NULL,
            deliverable TEXT, receipt TEXT UNIQUE)""")
        self.db.commit()

    def accept(self, order_id, scope, cents, agreement):
        if not all(isinstance(x, str) and x.strip() for x in (order_id, scope, agreement)):
            raise ValueError("Documented buyer agreement and scope required")
        if type(cents) is not int or cents <= 0:
            raise ValueError("Positive agreed price in cents required")
        with self.db:
            self.db.execute("INSERT INTO orders VALUES (?,?,?,?, 'accepted',NULL,NULL)",
                            (order_id, scope, cents, agreement))

    def deliver(self, order_id, artifact):
        if not artifact.strip():
            raise ValueError("Deliverable evidence required")
        with self.db:
            cur = self.db.execute("UPDATE orders SET state='delivered', deliverable=? WHERE id=? AND state='accepted'", (artifact, order_id))
            if cur.rowcount != 1:
                raise ValueError("Order not accepted or already delivered")

    def reconcile(self, order_id, receipt, cents, verifier):
        # Caller supplies an independently authorized provider lookup, not buyer claims.
        evidence = verifier(receipt)
        if not evidence or evidence.get("order_id") != order_id or evidence.get("cents") != cents or evidence.get("status") != "settled":
            raise ValueError("Payment not independently confirmed")
        with self.db:
            cur = self.db.execute("UPDATE orders SET state='settled', receipt=? WHERE id=? AND state='delivered' AND cents=?", (receipt, order_id, cents))
            if cur.rowcount != 1:
                raise ValueError("Order state or amount mismatch")

    def total(self):
        return self.db.execute("SELECT COALESCE(SUM(cents),0) FROM orders WHERE state='settled'").fetchone()[0]

def self_test():
    c = Commerce(":memory:")
    c.accept("synthetic-1", "synthetic report", 10000, "synthetic agreement")
    c.deliver("synthetic-1", "synthetic artifact")
    assert c.total() == 0
    try:
        c.reconcile("synthetic-1", "fake", 10000, lambda _: None)
    except ValueError:
        pass
    else:
        raise AssertionError("Unverified payment accepted")
    c.reconcile("synthetic-1", "synthetic-receipt", 10000, lambda _: {"order_id":"synthetic-1","cents":10000,"status":"settled"})
    assert c.total() == 10000
    print("Synthetic tests passed; no real payment or delivery occurred.")

if __name__ == "__main__":
    self_test()
