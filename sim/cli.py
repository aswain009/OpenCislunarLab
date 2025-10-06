from __future__ import annotations
import pathlib
import typer
from rich import print
from sim.io.loaders import load_json
from sim.io.validators import validate
from sim.core.astrodynamics import route_delta_v, route_delta_v_physics
from sim.core.cost import (
    propellant_needed_for_delta_v,
    usable_capacity_kg,
    feasible_for_leg,
    native_cost_from_earth_launch,
    inspace_prop_cost,
    mixture_usage,
    burn_time_s,
)
from sim.core.models import Scenario, Vehicle, Depot, ScenarioAssumptions
from sim.core.cost import launch_cost_physics_based
from sim.validate.sanity import check_burn_time

app = typer.Typer(help="Cislunar logistics toy CLI")
SCHEMA_DIR = pathlib.Path(__file__).resolve().parents[1] / "data" / "schemas"

def _validate_each(items: list[dict], schema_name: str) -> None:
    schema_path = SCHEMA_DIR / schema_name
    for i, item in enumerate(items):
        try:
            validate(item, str(schema_path))
        except Exception as e:
            raise typer.BadParameter(f"{schema_name} validation failed for index {i}: {e}") from e

@app.command()
def quote(
    scenario: str = typer.Argument(..., help="Path to scenario JSON"),
    payload_id: str = typer.Argument(..., help="Payload id in scenario"),
    vehicles: pathlib.Path = typer.Option(None, "--vehicles", exists=True, file_okay=True, dir_okay=False, help="Path to vehicles.json"),
    vehicle_id: str = typer.Option(None, "--vehicle-id", help="Vehicle id to use when vehicles.json is provided"),
    depots: pathlib.Path = typer.Option(None, "--depots", exists=True, file_okay=True, dir_okay=False, help="Path to depots.json (for validation & refuel candidates)"),
    refuel_at: str = typer.Option(None, "--refuel-at", help="Node to refuel at (manual two-leg)"),
    opt_one_stop: bool = typer.Option(False, "--opt-one-stop", help="Auto-pick cheapest feasible plan among no-refuel and one-stop at depot locations"),
    exclude_origin_stop: bool = typer.Option(True, "--exclude-origin-stop/--include-origin-stop",help="By default, do not consider refueling at the origin node."),
    exclude_destination_stop: bool = typer.Option(True, "--exclude-destination-stop/--include-destination-stop", help="By default, do not consider refueling at the destination node (degenerate leg)."),
    dwell_days: float = typer.Option(None, "--dwell-days", help="If set, cap refuel mass by depot throughput*dwell_days (and inventory, if provided)."),
    mix_ratio: float = typer.Option(5.5, "--mix-ratio", help="Override LOX/LH2 mass ratio. If vehicle has a ratio, that wins. Set 0 to disable."),
    inspace_fuel_cost_usd_per_kg: float = typer.Option(None, "--inspace-fuel-cost-kg", help="Override scenario assumptions.fuel_cost_usd_per_kg"),
    use_physics_dv: bool = typer.Option(False, "--use-physics-dv", help="Use poliastro for physics-based delta-v calculations where possible."),
    residuals_pct: float = typer.Option( 2.0, "--residuals-pct", help="Percent extra prop loaded as residuals/ullage margin for each leg."),
):
    scenario_path = pathlib.Path(scenario).resolve()
    scen_dict = load_json(scenario_path)
    validate(scen_dict, str(SCHEMA_DIR / "scenario.schema.json"))
    scen = Scenario.parse_obj(scen_dict)

    # ---- build depot index early (works for manual and auto-opt paths) ----
    dep_idx = {}
    if depots is not None:
        depots_list = load_json(depots)
        if not isinstance(depots_list, list):
            raise typer.BadParameter("--depots must be a JSON array of Depot objects")
        _validate_each(depots_list, "depot.schema.json")

        def _index_depots(depots_list: list[dict]) -> dict[str, dict]:
            idx = {}
            for d in depots_list:
                loc = getattr(d, "location", None)
                if not loc:
                    continue
                if loc not in idx:
                    idx[loc] = d
                elif "price_usd_per_kg" in d and "price_usd_per_kg" not in idx[loc]:
                    idx[loc] = d
            return idx

        dep_idx = _index_depots(depots_list)

    def _price_for_stop(stop: str, dep_idx: dict[str, dict], origin: str) -> float:
        dep = dep_idx.get(stop, None)
        if dep and dep.get("price_usd_per_kg", None) is not None:
            return float(dep["price_usd_per_kg"])
        # If refueling at origin is explicitly allowed and no depot price given, assume Earth-lift price
        if stop == origin:
            return base_launch_cost
        # Fallback to global in-space fuel price assumption
        return fuel_cost_inspace

    def _refuel_cap_kg(stop: str, dep_idx: dict[str, dict], dwell_days: float | None) -> float:
        dep = dep_idx.get( stop, None)
        cap = float("inf")
        if dep and dwell_days is not None and dep.get( "throughput_kg_per_day", None) is not None:
            cap = min(cap, float(dep["throughput_kg_per_day"]) * float(dwell_days))
        if dep and dep.get("inventory_kg") is not None:
            cap = min(cap, float(dep["inventory_kg"]))
        return cap

    p = next((x for x in scen.payloads if x.id == payload_id), None)
    if not p:
        raise typer.BadParameter(f"payload {payload_id} not found.")
    assumptions = scen.assumptions or ScenarioAssumptions(launch_cost_usd_per_kg_to_LEO=0.0, fuel_cost_usd_per_kg=0.0)
    base_launch_cost = float(assumptions.launch_cost_usd_per_kg_to_LEO)
    fuel_cost_inspace = float(
        inspace_fuel_cost_usd_per_kg
        if inspace_fuel_cost_usd_per_kg is not None
        else assumptions.fuel_cost_usd_per_kg
    )

    dv_func = route_delta_v_physics if use_physics_dv else route_delta_v
    routes = [r.dict(by_alias=True) for r in scen.network.routes]
    origin, destination = p.origin, p.destination
    single_leg_dv = dv_func(routes, origin, destination)


    out: dict = {"payload": payload_id, "delta_v_m_s": float(single_leg_dv)}

    # Legacy non-vehicle path
    if vehicles is None or vehicle_id is None:
        cpk = launch_cost_physics_based(base_launch_cost, float(p.mass_kg))
        out["estimated_usd_per_kg"] = float(cpk)
        print(out)
        return

    # Load vehicle
    vehicles_list = [Vehicle.parse_obj(v) for v in load_json(vehicles)]
    v = next((x for x in vehicles_list if x.id == vehicle_id), None)
    if not v:
        raise typer.BadParameter(f"vehicle_id {vehicle_id} not found in {vehicles}")
    dry = float(v.dry_mass_kg)
    payload_mass = float(p.mass_kg)
    isp = float(v.propulsion.isp_s)
    thrust_kN = float(v.propulsion.thrust_kN)
    tankage = [t.dict() for t in v.tankage]

    # Mix ratio precedence: vehicle field > CLI > disabled
    vehicle_ratio = getattr(v, "mix_ratio_lox_to_lh2", None)
    effective_ratio = None
    if vehicle_ratio:
        effective_ratio = float(vehicle_ratio)
    elif mix_ratio and mix_ratio > 0:
        effective_ratio = float(mix_ratio)

    out["vehicle_id"] = vehicle_id

    # Helper to evaluate a two-leg plan (or single-leg if stop is None)
    def eval_plan(stop: str | None) -> dict:
        # Δv segments
        reasons = []  # top-level plan reasons
        leg1_reasons, leg2_reasons = [], []
        depot = dep_idx.get(stop, None)
        if stop:
            dv1 = dv_func(routes, origin, stop)
            dv2 = dv_func(routes, stop, destination)
            # also compute the direct (no-stop) dv for reference
            dv_direct = dv_func(routes, origin, destination)
            dv_total = float(dv1 + (dv2 if stop else 0.0))

        else:
            dv1 = dv_func(routes, origin, destination)
            dv2 = 0.0
            # also compute the direct (no-stop) dv for reference
            dv_direct = dv_func(routes, origin, destination)
            dv_total = float(dv1 + (dv2 if stop else 0.0))

        cap_usable = usable_capacity_kg(tankage, effective_ratio)
        mix = mixture_usage(tankage, effective_ratio)

        # ---- Leg 1 (Earth launch) ----
        prop1, m0_leg1 = propellant_needed_for_delta_v(dv1, isp, dry, payload_mass)
        feasible1 = feasible_for_leg(prop1, tankage, effective_ratio)
        burn1 = burn_time_s(prop1, thrust_kN, isp) if dv1 > 0 else 0.0
        launch_mass_leg1 = dry + payload_mass + prop1

        # use your physics-based cost; fall back if not available
        try:
            cost_earth = launch_cost_physics_based(
                base_launch_cost, launch_mass_leg1, reuse_factor=1.0, stages=1
            )
        except NameError:
            # fallback to naive cost if you haven’t wired physics-based cost yet
            cost_earth = base_launch_cost * launch_mass_leg1

        # ---- Determine if a real second leg exists ----
        has_second_leg = bool(stop and stop not in (origin, destination) and dv2 > 0.0)

        if has_second_leg and depots is not None and stop not in dep_idx:
            available = ", ".join(sorted(dep_idx.keys()))
            raise typer.BadParameter(
                f"No depot found at location '{stop}' in {depots}. "
                f"Available depot locations: [{available}]"
            )

        # Defaults for leg 2 / refuel
        prop2 = burn2 = cost_inspace = 0.0
        feasible2 = True
        refuel_price = 0.0
        prop2_available = 0.0
        throughput_limited = False
        tank_limited = False
        boiloff_multiplier = 1.0
        # capacity+mixture feasibility
        tank_feasible1 = feasible_for_leg(prop1, tankage, effective_ratio)

        cost_inspace = inspace_prop_cost(refuel_price, prop2_available)
        total_cost = cost_earth + cost_inspace
        if feasible1 and not has_second_leg:
            feasible_plan = True

        tank_feasible2 = feasible_for_leg(prop2, tankage, effective_ratio)

        # operational feasibility (includes throughput/boiloff caps)
        op_feasible2 = bool(tank_feasible2 and not throughput_limited and not tank_limited)

        if has_second_leg:
            # rocket eqn requirement to execute leg 2 (what you actually BURN)
            prop2, _m0_leg2 = propellant_needed_for_delta_v(dv2, isp, dry, payload_mass)
            feasible2 = feasible_for_leg(prop2, tankage, effective_ratio)
            burn2 = burn_time_s(prop2, thrust_kN, isp) if dv2 > 0 else 0.0
            # capacity+mixture feasibility
            tank_feasible1 = feasible_for_leg(prop1, tankage, effective_ratio)
            # for leg 2:
            tank_feasible2 = feasible_for_leg(prop2, tankage, effective_ratio)

            # operational feasibility (includes throughput/boiloff caps)
            op_feasible2 = bool(tank_feasible2 and not throughput_limited and not tank_limited)

            # ---- NEW: boil-off during dwell at the depot ----
            if depot is None:
                raise typer.BadParameter(f"No depot meta for stop '{stop}'. Check depots.json.")

            boiloff_rate = float(getattr(depot, "boiloff_rate_per_day", 0.0))
            boiloff_multiplier = 1.0 + boiloff_rate * float(dwell_days or 0.0)

            residuals_factor = 1.0 + (float(residuals_pct) / 100.0)

            # prop mass you must HAVE ONBOARD at departure (to burn after losing some to boil-off)
            prop2_required_at_departure = prop2 * boiloff_multiplier

            prop2_requested = prop2_required_at_departure * residuals_factor
            # capacity check (tank-limited if request > usable capacity)
            cap_usable = usable_capacity_kg(tankage, effective_ratio)

            limit = float(getattr(assumptions, "burn_time_limit_s", 1200))
            _ = check_burn_time(prop1, thrust_kN, isp, limit)
            if has_second_leg:
                _ = check_burn_time(prop2, thrust_kN, isp, limit)

            if prop2_requested > cap_usable + 1e-6:
                tank_limited = True
                feasible2 = False

            # pricing + throughput/inventory limits
            refuel_price = _price_for_stop(stop, dep_idx, origin) if 'dep_idx' in locals() else fuel_cost_inspace
            cap_kg = _refuel_cap_kg(stop, dep_idx, dwell_days) if 'dep_idx' in locals() else float("inf")

            prop2_available = min(prop2_requested, cap_kg)
            throughput_limited = prop2_available + 1e-6 < prop2_requested
            if throughput_limited:
                feasible2 = False

            cost_inspace = inspace_prop_cost(refuel_price, prop2_available)
            total_cost = cost_earth + cost_inspace
            # ---- after computing: prop2_requested, cap_usable, cap_kg, prop2_available, throughput_limited, tank_limited ----

            # Capacity/mixture feasibility must use the *requested* mass (includes residuals & boiloff)
            tank_feasible2 = (prop2_requested <= cap_usable + 1e-6)

            # Operational feasibility includes both tank and throughput/inventory constraints
            op_feasible2 = bool(tank_feasible2 and not throughput_limited)

            # (optional) keep legacy flag consistent with operational feasibility
            feasible2 = op_feasible2

            # At the end of eval_plan()
            if has_second_leg:
                feasible_plan = feasible1 and feasible2 and not throughput_limited and not tank_limited
            else:
                feasible_plan = feasible1

        # ---- Assemble legs ----
        legs = [
            {
                "from": origin,
                "to": (stop or destination),
                "delta_v_m_s": float(dv1),
                "propellant_needed_kg": round(prop1, 3), # burn mass
                "usable_capacity_kg": round(cap_usable, 3),
                "feasible_single_stage": bool(feasible1),
                "burn_time_s": round(burn1, 1),
                "launch_mass_kg": round(launch_mass_leg1, 3),
                "earth_launch_cost_usd": round(cost_earth, 2),
                "tank_feasible": bool(tank_feasible1),
                "operational_feasible": bool(tank_feasible1), # leg-1 has no throughput constraint in your model
            }
        ]

        if has_second_leg:
            legs.append(
                {
                    "from": stop,
                    "to": destination,
                    "delta_v_m_s": float(dv2),
                    "propellant_needed_kg": round(prop2, 3),  # burn mass
                    "usable_capacity_kg": round(cap_usable, 3),
                    "feasible_single_stage": bool(feasible2),
                    "burn_time_s": round(burn2, 1),
                    "refuel_price_usd_per_kg": round(refuel_price, 2),
                    "boiloff_rate_per_day": round(boiloff_rate, 6),
                    "boiloff_multiplier": round(boiloff_multiplier, 6),
                    "residuals_pct": round(float(residuals_pct), 3),
                    "refuel_requested_kg": round(prop2_requested, 3),  # what you try to load
                    "refuel_delivered_kg": round(prop2_available, 3),  # what depot actually provides
                    "tank_limited": bool(tank_limited),
                    "throughput_limited": bool(throughput_limited),
                    "refuel_cost_usd": round(cost_inspace, 2),
                    "tank_feasible": bool(tank_feasible2),
                    "operational_feasible": bool(tank_feasible2),  # leg-1 has no throughput constraint in your model
                }

            )
            # when you detect a condition, append:
        if not legs[0]["feasible_single_stage"]:
            leg1_reasons.append("tank_capacity_insufficient_leg1")
            feasible_plan = False

        # attach to leg dicts:
        legs[0]["reasons"] = leg1_reasons
        if has_second_leg:
            # leg-2:
            if legs[1]["take_limited"]:
                leg2_reasons.append("tank_capacity_insufficient_leg2")
            if throughput_limited:
                leg2_reasons.append("throughput_insufficient_leg2")

            legs[1]["reasons"] = leg2_reasons
            # burn time guard you already call; if it raises in dev, you can degrade to reason instead:
            try:
                _ = check_burn_time(prop2, thrust_kN, isp, float(getattr(assumptions, "burn_time_limit_s", 1200)))
            except Exception:
                leg2_reasons.append("burn_time_exceeds_limit_leg2")
                op_feasible2 = False

        # plan-level reasons:
        if not feasible1:
            reasons.append("leg1_infeasible")
            feasible_plan = False
        if has_second_leg and not op_feasible2:
            reasons.append("leg2_infeasible")
            feasible_plan = False

        return {
            "stop": stop or "NO_REFUEL",
            "has_second_leg": has_second_leg,  # <— explicit flag
            "legs": legs,
            "reasons": reasons,
            "mixture": {
                "limiting": mix["limiting"],
                "lox_used_kg": round(float(mix["lox_used_kg"]), 3),
                "lh2_used_kg": round(float(mix["lh2_used_kg"]), 3),
                "total_usable_kg": round(float(mix["total_usable_kg"]), 3),
                "ratio_used": effective_ratio,
            },
            "feasible_plan": feasible_plan,
            "total_estimated_cost_usd": round(total_cost, 2),
            "est_usd_per_kg_payload": round(total_cost / max(payload_mass, 1e-9), 2),
            "delta_v_direct_m_s": float(dv_direct),
            "delta_v_total_m_s": float(dv_total),
        }

    # Manual single/two-leg (back-compat)
    if refuel_at and not opt_one_stop:
        plan = eval_plan(refuel_at)
        out.update(plan)
        print(out)
        return

    if not opt_one_stop and not refuel_at:
        plan = eval_plan(None)
        out.update(plan)
        print(out)
        return

    # Auto one-stop: candidates from depots.json locations (+ NO_REFUEL)
    if not depots:
        raise typer.BadParameter("--opt-one-stop requires --depots (for candidate stops)")
    depots_list = load_json(depots)
    if not isinstance(depots_list, list):
        raise typer.BadParameter("--depots must be a JSON array of Depot objects")
    _validate_each(depots_list, "depot.schema.json")
    dep_idx = _index_depots(depots_list)

    candidates = []
    for loc in sorted({getattr(d, "location", None) for d in depots_list if getattr(d, "location", None)}):
        if exclude_origin_stop and loc == origin:
            continue
        if exclude_destination_stop and loc == destination:
            continue
        # Respect per-depot guard if present
        dep = dep_idx.get(loc, None)
        if loc == origin and dep and getattr(dep, "allow_origin_refuel", None) is False:
            continue
        candidates.append(loc)

    plans = [eval_plan(None)]
    for stop in candidates:
        try:
            plans.append(eval_plan(stop))
        except Exception:
            # Ignore stops that aren't connected by routes in this scenario
            continue

    # pick cheapest among feasible; fall back to cheapest overall if none feasible
    feasibles = [p for p in plans if p["feasible_plan"]]
    ranked = sorted(feasibles or plans, key=lambda x: x["total_estimated_cost_usd"])
    best = ranked[0]

    out.update({
        "auto_one_stop": True,
        "best_stop": best["stop"],
        "best_total_estimated_cost_usd": best["total_estimated_cost_usd"],
        "best_feasible": best["feasible_plan"],
        "best_plan": best,
        "candidates_considered": [p["stop"] for p in plans],
    })
    print(out)

if __name__ == "__main__":
    app()
