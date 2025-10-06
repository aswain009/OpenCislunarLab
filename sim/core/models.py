# Pydantic mirrors of schemas
from pydantic import BaseModel, Field
from typing import List, Literal

class Propellant(BaseModel):
    name: Literal["LH2", "LOX", "MMH", "NTO", "Xe"]
    capacity_kg: float

class Propulsion(BaseModel):
    type: Literal["chemical", "electric", "ntr"]
    isp_s: float
    thrust_kN: float

class Vehicle(BaseModel):
    id: str
    name: str
    propulsion: Propulsion
    dry_mass_kg: float = Field(ge=0)
    tankage: List[Propellant]
    max_payload_kg: float = Field(ge=0)
    interfaces: List[str] = []

class Depot(BaseModel):
    id: str
    location: str
    capacity_kg: float = Field(ge=0)
    interfaces: List[str] = []

class Payload(BaseModel):
    id: str
    origin: str
    destination: str
    mass_kg: float = Field(ge=0)

class NetworkRoute(BaseModel):
    from_: str = Field(..., alias="from")
    to: str
    delta_v_m_s: float = Field(ge=0)

class Network(BaseModel):
    routes: List[NetworkRoute]

class ScenarioAssumptions(BaseModel):
    launch_cost_usd_per_kg_to_LEO: float = Field(ge=0)
    fuel_cost_usd_per_kg: float = Field(ge=0)

class Scenario(BaseModel):
    payloads: List[Payload]
    network: Network
    assumptions: ScenarioAssumptions = None
