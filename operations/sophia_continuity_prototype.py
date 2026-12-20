"""Local single-host task ledger prototype. No external actions or network."""
import sqlite3
import time
import uuid

class Ledger:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=10)
        self.db.execute("""CREATE TABLE IF NOT EXISTS tasks (
          id TEXT PRIMARY KEY, objective TEXT NOT NULL, state TEXT NOT NULL,
          token TEXT, lease REAL, evidence TEXT, next_action TEXT NOT NULL,
          attempts INTEGER NOT NULL DEFAULT 0)""")
        self.db.commit()

    def enqueue(self, task_id, objective, next_action):
        if not all(x.strip() for x in (task_id, objective, next_action)):
            raise ValueError("nonempty fields required")
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO tasks(id,objective,state,next_action) VALUES(?,?,'queued',?)",
                            (task_id, objective, next_action))
            row = self.db.execute("SELECT objective FROM tasks WHERE id=?", (task_id,)).fetchone()
            if row[0] != objective:
                raise ValueError("task ID conflict")

    def claim(self, task_id, seconds=60):
        if not 0 < seconds <= 3600:
            raise ValueError("invalid lease")
        token = uuid.uuid4().hex
        with self.db:
            cur = self.db.execute("""UPDATE tasks SET state='running', token=?, lease=?, attempts=attempts+1
              WHERE id=? AND state='queued' AND attempts<3""", (token,time.time()+seconds,task_id))
            return token if cur.rowcount else None

    def recover(self):
        # Expiry is uncertainty, not permission to repeat a side effect.
        with self.db:
            return self.db.execute("""UPDATE tasks SET state='reconcile',token=NULL,lease=NULL
              WHERE state='running' AND lease<=?""",(time.time(),)).rowcount

    def finish(self, task_id, token, evidence):
        # Evidence is supplied by an authorized verifier; this does not authenticate it.
        if not evidence.strip():
            raise ValueError("evidence required")
        with self.db:
            return bool(self.db.execute("""UPDATE tasks SET state='complete', evidence=?,token=NULL,lease=NULL
              WHERE id=? AND state='running' AND token=? AND lease>?""",
              (evidence,task_id,token,time.time())).rowcount)

    def reconcile(self, task_id, evidence, retry=False):
        # Caller must verify prior external effects before authorizing retry.
        if not evidence.strip():
            raise ValueError("reconciliation evidence required")
        with self.db:
            return bool(self.db.execute("""UPDATE tasks SET state=CASE WHEN ? AND attempts<3 THEN 'queued' ELSE 'held' END,
              evidence=? WHERE id=? AND state='reconcile'""",(retry,evidence,task_id)).rowcount)

    def status(self, task_id):
        return self.db.execute("SELECT state,attempts,evidence FROM tasks WHERE id=?",(task_id,)).fetchone()

if __name__ == "__main__":
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as tmp:
        path = str(Path(tmp)/"test.db")
        a,b = Ledger(path),Ledger(path)
        a.enqueue("demo","synthetic task","verify synthetic result")
        b.enqueue("demo","synthetic task","verify synthetic result")
        token=a.claim("demo")
        assert token and b.claim("demo") is None
        assert not b.finish("demo","wrong","synthetic")
        assert a.finish("demo",token,"synthetic verification")
        assert b.status("demo")[0]=="complete"
        a.enqueue("expiry","synthetic timeout","reconcile")
        token=a.claim("expiry",0.001)
        time.sleep(0.02)
        assert b.recover()==1
        assert not a.finish("expiry",token,"late")
        assert b.claim("expiry") is None
        assert b.reconcile("expiry","synthetic no side effect",retry=True)
        assert a.claim("expiry")
        print("Synthetic continuity checks passed")
