# sim/validate/sanity.py
from __future__ import annotations
import math

G0 = 9.80665

def require(cond: bool, msg: str):
    if not cond:
        raise ValueError(msg)

def check_routes(routes: list[dict]):
    nodes = set()
    for r in routes:
        require(r["delta_v_m_s"] >= 0, f"negative delta_v on {r}")
        nodes.add(r["from"]); nodes.add(r["to"])
    require("LEO" in nodes, "network must include LEO")

def check_vehicle(vehicle: dict):
    prop = vehicle["propulsion"]
    isp = float(prop["isp_s"])
    thrust = float(prop["thrust_kN"])
    require(isp > 100, "Isp too low for orbital vehicle")
    require(thrust >= 0, "thrust must be >= 0")
    if prop["type"] == "chemical":
        # dry mass fraction sanity (very rough)
        require(vehicle["dry_mass_kg"] >= 500, "dry mass suspiciously low for a tug")
        # mixture present?
        if "mix_ratio_lox_to_lh2" in vehicle:
            R = float(vehicle["mix_ratio_lox_to_lh2"])
            require(4.5 <= R <= 7.0, f"LOX/LH2 ratio out of practical range: {R}")

def check_burn_time(propellant_kg: float, thrust_kN: float, isp_s: float, limit_s: float):
    # ṁ = T/(Isp*g0); t = m/ṁ
    mdot = (thrust_kN * 1000.0) / (isp_s * G0)
    t = propellant_kg / max(mdot, 1e-9)
    require(t <= limit_s, f"burn time {t:.1f}s exceeds limit {limit_s:.1f}s")
    return t
