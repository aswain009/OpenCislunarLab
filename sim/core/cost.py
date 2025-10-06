# sim/core/cost.py
from __future__ import annotations
import math
from typing import Iterable, Dict, Tuple

G0 = 9.80665  # m/s^2

# -----------------------
# Rocket equation helpers
# -----------------------

def propellant_needed_for_delta_v(
    delta_v_m_s: float,
    isp_s: float,
    dry_mass_kg: float,
    payload_mass_kg: float,
) -> tuple[float, float]:
    """
    Tsiolkovsky rocket equation:
      Δv = Isp * g0 * ln(m0 / mf)
    m0 = dry + payload + propellant
    mf = dry + payload
    returns: (propellant_needed_kg, launch_mass_m0_kg)
    """
    if isp_s <= 0:
        raise ValueError("Isp must be > 0")
    if delta_v_m_s < 0:
        raise ValueError("delta_v must be >= 0")

    mf = dry_mass_kg + payload_mass_kg
    if delta_v_m_s == 0:
        return 0.0, mf

    mass_ratio = math.exp(delta_v_m_s / (isp_s * G0))
    m0 = mf * mass_ratio
    propellant = m0 - mf
    return propellant, m0

# -----------------------
# Tank / mixture handling
# -----------------------

def _tank_mass_by_name(tankage: Iterable[Dict]) -> Dict[str, float]:
    # Sum capacities by propellant name
    sums: Dict[str, float] = {}
    for t in tankage:
        name = str(t.get("name"))
        cap = float(t.get("capacity_kg", 0.0))
        sums[name] = sums.get(name, 0.0) + cap
    return sums

def usable_capacity_kg(tankage: Iterable[Dict], mix_ratio_lox_to_lh2: float | None = 5.5) -> float:
    """
    Maximum *usable* prop mass given tanks and (optional) LOX/LH2 mixture ratio.
    If both LOX and LH2 present and a ratio is provided, enforce stoichiometry.
    Otherwise, fall back to simple sum of capacities.
    """
    by = _tank_mass_by_name(tankage)
    has_lox = "LOX" in by
    has_lh2 = "LH2" in by

    if mix_ratio_lox_to_lh2 and has_lox and has_lh2:
        # Given R = LOX/LH2 by mass
        R = float(mix_ratio_lox_to_lh2)
        max_lh2_by_lox = by["LOX"] / R
        lh2_used = min(by["LH2"], max_lh2_by_lox)
        lox_used = lh2_used * R
        return lh2_used + lox_used

    # Otherwise treat as monoprop / other biprops without stoich enforcement
    return float(sum(float(t.get("capacity_kg", 0.0)) for t in tankage))

def feasible_for_leg(
    prop_needed_kg: float, tankage: Iterable[Dict], mix_ratio_lox_to_lh2: float | None = 5.5
) -> bool:
    return prop_needed_kg <= usable_capacity_kg(tankage, mix_ratio_lox_to_lh2) + 1e-6

# add near the other tank helpers
def mixture_usage(tankage: Iterable[Dict], mix_ratio_lox_to_lh2: float | None = 5.5) -> Dict[str, float | str]:
    """
    Return how much LOX/LH2 can actually be loaded under the mass ratio R = LOX/LH2.
    If ratio or one of props is missing, falls back to simple sums.
    """
    by = _tank_mass_by_name(tankage)
    out = {"limiting": "none", "lox_used_kg": 0.0, "lh2_used_kg": 0.0, "total_usable_kg": 0.0}
    if not (mix_ratio_lox_to_lh2 and "LOX" in by and "LH2" in by):
        # fallback: whatever tanks say (not enforcing stoich)
        out["lox_used_kg"] = float(by.get("LOX", 0.0))
        out["lh2_used_kg"] = float(by.get("LH2", 0.0))
        out["total_usable_kg"] = float(sum(by.values()))
        return out
    R = float(mix_ratio_lox_to_lh2)
    max_lh2_from_lox = by["LOX"] / R
    if by["LH2"] <= max_lh2_from_lox:
        # LH2 runs out first
        lh2_used = by["LH2"]
        lox_used = lh2_used * R
        limiting = "LH2"
    else:
        # LOX runs out first
        lox_used = by["LOX"]
        lh2_used = lox_used / R
        limiting = "LOX"
    out.update({
        "limiting": limiting,
        "lox_used_kg": float(lox_used),
        "lh2_used_kg": float(lh2_used),
        "total_usable_kg": float(lox_used + lh2_used),
    })
    return out


# -----------------------
# Cost models (toy but useful)
# -----------------------

def launch_cost_physics_based(
    launch_provider_cost_usd_per_kg: float,
    launch_mass_kg: float,
    reuse_factor: float = 1.0,
    stages: int = 1,
) -> float:
    """
    Physics-based launch cost model:
    - launch_provider_cost_usd_per_kg: baseline cost per kg to LEO
    - launch_mass_kg: total mass to launch
    - reuse_factor: <1 for reusable vehicles (e.g., 0.7 for 30% cost reduction)
    - stages: number of stages (can affect cost, e.g., staging losses)
    """
    stage_penalty = 1.0 + 0.05 * max(stages - 1, 0)  # 5% cost penalty per extra stage
    return launch_provider_cost_usd_per_kg * launch_mass_kg * reuse_factor * stage_penalty

def inspace_prop_cost(inspace_cost_usd_per_kg: float, propellant_kg: float) -> float:
    """Cost of propellant purchased/produced in space."""
    return inspace_cost_usd_per_kg * propellant_kg

# -----------------------
# Burn time helpers
# -----------------------

def mass_flow_kg_s(thrust_kN: float, isp_s: float) -> float:
    """ṁ = T / (Isp * g0)."""
    return (float(thrust_kN) * 1000.0) / (float(isp_s) * G0)

def burn_time_s(propellant_kg: float, thrust_kN: float, isp_s: float) -> float:
    mf = mass_flow_kg_s(thrust_kN, isp_s)
    return float(propellant_kg) / max(mf, 1e-12)


# python
def native_cost_from_earth_launch(
    launch_mass_kg: float,
    cost_per_kg_usd: float = 3000.0,
) -> float:
    """
    Naive launch cost estimate: total launch mass * cost per kg to LEO.
    Default cost per kg is $3000 (typical for commercial launches).
    """
    return float(launch_mass_kg) * float(cost_per_kg_usd)

