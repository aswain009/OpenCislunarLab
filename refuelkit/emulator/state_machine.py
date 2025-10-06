# State machine for emulator
from __future__ import annotations
from dataclasses import dataclass

@dataclass
class Session:
    session_id: str
    state: str = "idle"
    cumulative_kg: float = 0.0

def step(session: Session, msg: dict) -> dict:
    t = msg.get("type")
    if session.state == "idle" and t == "confirm_dock":
        session.state = "docked"
    elif session.state == "docked" and t == "start_flow":
        session.state = "flowing"
    elif session.state == "flowing" and t == "flow_update":
        session.cumulative_kg += float(msg.get("mass_flow_kg_s", 0.0)) * 1.0  # 1s tick
    elif t in ("stop_flow", "abort"):
        session.state = "idle"
    return {"state": session.state, "cumulative_kg": session.cumulative_kg}


