# cislunar logistics simulator
from sim.core.astrodynamics import route_delta_v

def test_route():
    routes = [
        {"from": "LEO", "to": "NRHO", "delta_v_m_s": 4200},
        {"from": "LEO", "to": "GEO", "delta_v_m_s": 3900}
    ]
    assert route_delta_v(routes, "LEO", "NRHO") == 4200


