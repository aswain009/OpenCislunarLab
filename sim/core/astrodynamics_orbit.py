from poliastro.bodies import Earth, Moon
from poliastro.twobody import Orbit
from poliastro.maneuver import Maneuver
from astropy import units as u

# Example: compute delta-v for Hohmann transfer between two circular orbits around Earth
def hohmann_delta_v(r1_km: float, r2_km: float, body=Earth) -> float:
    """
    Returns total delta-v (m/s) for a Hohmann transfer between two circular orbits of radius r1_km and r2_km.
    """
    r1 = r1_km * u.km
    r2 = r2_km * u.km
    orb1 = Orbit.circular(body, r1)
    orb2 = Orbit.circular(body, r2)
    man = Maneuver.hohmann(r1, r2)
    # Get total delta-v in m/s
    return man.get_total_cost().to(u.m / u.s).value

# Example: compute delta-v for Earth-Moon transfer (simplified)
def earth_moon_transfer_delta_v() -> float:
    """
    Returns estimated delta-v (m/s) for a transfer from LEO to lunar orbit (approximate).
    """
    r_leo = 6678  # km (200 km altitude)
    r_lunar = 384400  # km (distance to Moon)
    dv_earth = hohmann_delta_v(r_leo, r_lunar, Earth)
    # Assume lunar orbit insertion ~0.8 km/s
    dv_lunar_insertion = 800.0
    return dv_earth + dv_lunar_insertion

