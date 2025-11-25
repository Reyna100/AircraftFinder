import requests
import json

from project.src.opensky_auth import get_opensky_token

OPENSKY_STATES_ALL = "https://opensky-network.org/api/states/all"


def filter_states_by_region(states, region_bbox):
    """
    region_bbox: {lamin, lamax, lomin, lomax}
    """
    result = []
    for s in states:
        try:
            lat = s[6]
            lon = s[5]
            if lat is None or lon is None:
                continue
            if (
                region_bbox["lamin"] <= lat <= region_bbox["lamax"]
                and region_bbox["lomin"] <= lon <= region_bbox["lomax"]
            ):
                result.append(s)
        except:
            continue
    return result

# ----------------------------------------------------------
# Fetch ALL aircraft states (no bbox)
# ----------------------------------------------------------
def get_latest_states(token):
    """
    Fetch all aircraft from OpenSky using OAuth token.
    Returns the full JSON including the "states" array.
    """

    headers = {"Authorization": f"Bearer {token}"}

    resp = requests.get(OPENSKY_STATES_ALL, headers=headers)

    if resp.status_code != 200:
        print("Error fetching /states/all:", resp.text)
        return {"states": []}

    return resp.json()


# ----------------------------------------------------------
# Let user choose aircraft from list
# ----------------------------------------------------------
def select_flight_from_states(states_json):
    """
    Shows a numbered list of aircraft:
    [1] ABC123 — Callsign
    Then user picks one.
    """

    states = states_json.get("states", [])
    if not states:
        print("No aircraft returned from OpenSky.")
        return None

    print("\nSelect an aircraft:\n")

    menu = []
    for i, s in enumerate(states, start=1):
        hexcode = s[0] or "??????"
        callsign = (s[1] or "").strip() or "Unknown"
        menu.append((hexcode, callsign, s))
        print(f"[{i}] {hexcode} — {callsign}")

    # Ask user for choice
    choice = input("\nEnter option number or ICAO hex: ").strip().lower()

    # If number
    if choice.isdigit():
        idx = int(choice)
        if 1 <= idx <= len(menu):
            return menu[idx - 1][2]
        print("Invalid option number.")
        return None

    # If hex code
    for hexcode, callsign, s in menu:
        if hexcode.lower() == choice:
            return s

    print("Invalid hex code entered.")
    return None

