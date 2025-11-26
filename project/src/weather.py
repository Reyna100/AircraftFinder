import requests
import math

def get_metar(station="VOMM"):
    url = f"https://tgftp.nws.noaa.gov/data/observations/metar/stations/{station}.TXT"
    resp = requests.get(url, timeout=10)

    # print("RAW:", resp.text)  # Commented out for production

    lines = resp.text.strip().split("\n")
    if len(lines) < 2:
        return None

    metar = lines[1]
    parts = metar.split()

    # Find wind part (e.g., 07006KT)
    wind_part = [p for p in parts if "KT" in p]
    if not wind_part:
        return None

    wind = wind_part[0]  # Example: 07006KT
    direction = int(wind[0:3])
    speed = int(wind[3:5])

    # Convert knots → m/s
    speed_ms = speed * 0.514444
    rad = math.radians(direction)

    u = speed_ms * math.sin(rad) * -1
    v = speed_ms * math.cos(rad) * -1

    return {
        "dir_deg": direction,
        "speed_kt": speed,
        "speed_ms": speed_ms,
        "u": u,
        "v": v
    }
