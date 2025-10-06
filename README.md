# Open Cislunar Lab

A cislunar logistics optimization tool for calculating spacecraft routing, propellant requirements, and mission costs in the Earth-Moon system.

## Quick Start

### 1. Clone and Setup Environment

```bash
git clone <repository-url>
cd open-cislunar-lab

# Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate  # On macOS/Linux
# .venv\Scripts\activate   # On Windows
```

### 2. Install Dependencies

```bash
# Install the package and dependencies
pip install -e .

# Or install from requirements if available
pip install -r requirements.txt  # if requirements.txt exists
```

### 3. Run Example Calculations

```bash
# Basic payload delivery calculation (LEO to GEO)
cislunar data/examples/scenario_refuel.json p2 \
  --vehicles data/examples/vehicles.json \
  --vehicle-id tug-chem-001 \
  --depots data/examples/depots.json

# Two-leg mission with refueling at NRHO
cislunar data/examples/scenario_refuel.json p2 \
  --vehicles data/examples/vehicles.json \
  --vehicle-id tug-chem-001 \
  --depots data/examples/depots.json \
  --refuel-at NRHO \
  --dwell-days 50

# Auto-optimize for cheapest route
cislunar data/examples/scenario_refuel.json p2 \
  --vehicles data/examples/vehicles.json \
  --vehicle-id tug-chem-001 \
  --depots data/examples/depots.json \
  --opt-one-stop
```

### 4. Understanding the Output

The tool outputs mission plans with:
- **Route details** (from/to locations, delta-v requirements)
- **Propellant calculations** (fuel needed, tank capacity)
- **Cost analysis** (launch costs, refueling costs)
- **Feasibility assessment** (can the vehicle complete the mission?)

Example output:
```json
{
    "payload": "p2",
    "vehicle_id": "tug-chem-001",
    "total_estimated_cost_usd": 8566396.79,
    "est_usd_per_kg_payload": 8566.4,
    "feasible_plan": true,
    "legs": [...]
}
```

---

# Cislunar Logistics Terminology Guide

## Propellant Abbreviations

**LOX - Liquid Oxygen**
- The oxidizer component of rocket fuel
- Combined with fuel to create combustion
- Stored as a cryogenic liquid at very cold temperatures

**LH2 - Liquid Hydrogen**
- The fuel component (burns with LOX)
- Also cryogenic, even colder than LOX
- Very efficient but requires large tanks due to low density

**MMH - Monomethylhydrazine**
- Alternative fuel, toxic but storable at room temperature

**NTO - Nitrogen Tetroxide**
- Alternative oxidizer, also storable at room temperature

**Xe - Xenon**
- Used in electric/ion propulsion systems
- Much more efficient but very low thrust

## Physics/Performance Terms

**Delta-V (Δv) - Change in Velocity**
- Measured in meters per second (m/s)
- The total speed change needed for a mission
- Think of it as your "fuel budget" - more delta-v = more fuel needed

**ISP - Specific Impulse**
- Measured in seconds
- How efficiently an engine uses propellant
- Higher ISP = more efficient = less fuel needed
- Like "miles per gallon" for rockets

**Thrust - Force the engine produces**
- Measured in kilonewtons (kN)
- Higher thrust = faster acceleration
- But doesn't affect fuel efficiency

## Orbital Locations

**LEO - Low Earth Orbit**
- ~200-2000 km altitude
- Where most satellites and space stations orbit

**GEO - Geostationary Earth Orbit**
- ~35,786 km altitude
- Satellites appear stationary above Earth
- Where communication satellites live

**NRHO - Near-Rectilinear Halo Orbit**
- Special orbit around the Moon
- NASA's planned location for lunar space station

**EML1/EML2 - Earth-Moon Lagrange Points**
- Special gravitational balance points
- EML1 is between Earth and Moon
- EML2 is behind the Moon from Earth's perspective

## Mission Operations Terms

**Boil-off - Propellant Loss**
- Cryogenic fuels (LOX/LH2) naturally evaporate over time
- Must account for this loss during long missions

**Burn Time - How long the engine fires**
- Longer burns = more stress on engine
- Your code limits this to 1200 seconds (20 minutes)

**Mix Ratio - LOX to LH2 ratio**
- Typically 5.5:1 or 6:1 (5.5 kg LOX per 1 kg LH2)
- Optimal ratio for complete combustion

**Residuals - Extra fuel margin**
- Buffer propellant (typically 2-5%)
- Accounts for uncertainties and reserves

## Cost/Economics Terms

**Launch Cost - Cost to get mass to orbit**
- Typically $1000-10000 per kg to LEO
- Your code uses $1000/kg as baseline

**Throughput - Depot refueling rate**
- How much fuel a depot can transfer per day
- Limits how much you can refuel during a stop

**Dwell Time - How long you stay at a depot**
- More time = more fuel you can load
- But also more boil-off losses

## Application Overview

Your cislunar logistics app is essentially a **space trucking simulator**! It calculates:

1. **Route Planning** - Which path through space is cheapest
2. **Fuel Management** - How much propellant needed for each leg
3. **Depot Operations** - Where to stop and refuel
4. **Economic Optimization** - Minimize total mission cost

The physics is based on the **Tsiolkovsky Rocket Equation**:
```
Δv = ISP × g × ln(m_initial / m_final)
```

Where more delta-v requires exponentially more fuel! This is why the app considers refueling stops - sometimes it's cheaper to refuel in space than to launch all the fuel from Earth.
