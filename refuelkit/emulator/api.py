# Headless emulator API
from __future__ import annotations
import json, sys, uuid
from refuelkit.emulator.state_machine import Session, step

def main():
    session = Session(session_id=str(uuid.uuid4()))
    for line in sys.stdin:
        msg = json.loads(line)
        out = step(session, msg)
        out["ts"] = "now"  # stub
        print(json.dumps(out), flush=True)

if __name__ == "__main__":
    main()


