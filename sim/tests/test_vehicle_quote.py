from sim.core.cost import propellant_needed_for_delta_v, total_tank_capacity_kg

def test_propellant_math_smoke():
    prop, m0 = propellant_needed_for_delta_v(4200, 450, 2500, 1000)
    assert prop > 0 and m0 > 0

def test_tank_sum():
    tanks = [{"name": "LH2", "capacity_kg": 1500}, {"name": "LOX", "capacity_kg": 8000}]
    assert total_tank_capacity_kg(tanks) == 9500
