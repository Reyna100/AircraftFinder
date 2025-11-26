import numpy as np
from pathlib import Path

# Load the generated mask (360 x 720)
# Get the path relative to this file
_mask_path = Path(__file__).parent.parent / "data" / "land_water_mask.npy"
MASK = np.load(str(_mask_path))  # your generated file

NLAT, NLON = MASK.shape  # should be (360, 720)

def latlon_to_idx(lat, lon):
    """
    Convert latitude/longitude in degrees into indices for the 360x720 mask.
    
    Mask grid:
        lat index 0 → -90 degrees
        lat index 359 → +90 degrees
        lon index 0 → -180 degrees
        lon index 719 → +180 degrees
    """

    # normalize longitude to [-180,180)
    lon = ((lon + 180) % 360) - 180

    # map lat/lon to pixel positions
    i = int((lat + 90) / 180 * (NLAT - 1))     # 0..359
    j = int((lon + 180) / 360 * (NLON - 1))    # 0..719

    # boundary check
    i = max(0, min(NLAT - 1, i))
    j = max(0, min(NLON - 1, j))

    return i, j


def is_water(lat, lon):
    """Return True if the given point is in water/ocean."""
    i, j = latlon_to_idx(lat, lon)
    return MASK[i, j] == 0


def water_weight(lat, lon, water_mult=0.6):
    """
    Return probability multiplier depending on water or land:
    
        If water → multiply posterior by water_mult (e.g., 0.6)
        If land  → multiply posterior by 1.0
    """
    return water_mult if is_water(lat, lon) else 1.0
