import numpy as np
from global_land_mask import globe

# Define 360 x 720 grid (i.e., resolution 0.5°)
nlat = 360
nlon = 720

lats = np.linspace(-89.75, 89.75, nlat)   # centres approx every 0.5°
lons = np.linspace(-179.75, 179.75, nlon)

# Create mesh
LAT, LON = np.meshgrid(lats, lons, indexing='ij')

# Use globe.is_land to get boolean mask
mask_land = globe.is_land(LAT, LON)   # True where land

# Convert to uint8: 1=land, 0=water
mask = mask_land.astype(np.uint8)

# Save to file
np.save("project/data/land_water_mask_360x720.npy", mask)
print("Mask saved shape:", mask.shape)
