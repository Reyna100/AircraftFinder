# project/src/fusion.py
import numpy as np
from shapely.geometry import MultiPoint, mapping
from shapely.ops import unary_union
from scipy.ndimage import gaussian_filter
from project.src.ekf import ekf_likelihood_on_grid
from project.src.watermask import MASK, latlon_to_idx, water_weight

# -------------------------
# Utilities
# -------------------------
def build_grid_around(mean_xy, span_m=50000.0, res_m=500.0):
    """
    Build a square grid (meters) centered at mean_xy (x,y in meters).
    span_m: half-width in meters (so total side = 2*span_m)
    res_m: grid resolution in meters
    Returns grid_x, grid_y (2D arrays) and xs, ys 1D arrays
    """
    x0, y0 = mean_xy
    xs = np.arange(x0 - span_m, x0 + span_m + 1e-9, res_m)
    ys = np.arange(y0 - span_m, y0 + span_m + 1e-9, res_m)
    GX, GY = np.meshgrid(xs, ys)
    return GX, GY, xs, ys

def grid_xy_to_latlon_grid(GX, GY, transformer_inv):
    """
    Convert grid of ENU x,y (meters) back to lat/lon using inverse transformer.
    transformer_inv: pyproj.Transformer from local proj -> EPSG:4326 (lon,lat)
    Returns LAT_GRID, LON_GRID arrays matching GX,GY
    """
    # transformer_inv.transform expects (x,y) -> (lon, lat)
    shape = GX.shape
    flat_x = GX.ravel()
    flat_y = GY.ravel()
    lons, lats = transformer_inv.transform(flat_x, flat_y)
    LAT = lats.reshape(shape)
    LON = lons.reshape(shape)
    return LAT, LON

# -------------------------
# Main fusion: likelihood -> posterior
# -------------------------
def compute_posterior_from_ekf(means, covs, transformer_inv,
                               use_time_aggregation=True,
                               steps_to_use=None,
                               time_decay_lambda=0.1,
                               span_m=50000.0, res_m=500.0,
                               apply_water_mask=True,
                               water_multiplier=0.6,
                               smooth_sigma=None):
    """
    means: (T+1, 4) EKF means from predict_trajectory (ENU coords)
    covs: (T+1, 4,4) EKF covariances
    transformer_inv: pyproj transformer to convert ENU->lon/lat (used for mask lookup)
    Steps:
      - build grid around the final mean (or around an average)
      - compute (time-aggregated) likelihood per cell
      - apply water mask weights and normalization
      - optional gaussian smoothing
    Returns:
      posterior (HxW), LAT_GRID, LON_GRID, GRID_X, GRID_Y
    """
    T = means.shape[0] - 1
    if steps_to_use is None:
        steps_to_use = list(range(max(0, T-5), T+1)) if use_time_aggregation else [T]  # last 6 steps default

    # Determine center: use weighted average of selected means or final mean
    selected_means = means[steps_to_use]
    center = selected_means[-1][:2]  # final mean xy (m)

    # Build grid
    GX, GY, xs, ys = build_grid_around(center, span_m=span_m, res_m=res_m)

    # Compute aggregated likelihood
    lik_total = np.zeros_like(GX, dtype=float)
    # time weights: newer times get higher weight (exponential)
    if len(steps_to_use) == 1:
        weights = [1.0]
    else:
        # use steps_to_use indices relative to their order
        rel_idx = np.arange(len(steps_to_use))[::-1]  # newer first
        weights = np.exp(-time_decay_lambda * rel_idx)
        weights = weights / weights.sum()

    for w, idx in zip(weights, steps_to_use):
        mean = means[idx][:2]
        cov = covs[idx][:2, :2]
        lik = ekf_likelihood_on_grid(mean, cov, GX, GY)
        lik_total += w * lik

    # Now apply environmental weighting (land/water)
    LAT_GRID, LON_GRID = grid_xy_to_latlon_grid(GX, GY, transformer_inv)

    if apply_water_mask:
        # vectorized mapping of lat/lon to mask index
        # compute i,j arrays
        from project.src.watermask import NLAT, NLON  # ensure same grid dims
        # reuse latlon_to_idx mapping in vectorized form:
        # map lat -> i : round((lat + 90)/180*(NLAT-1))
        i_idx = np.clip(np.round((LAT_GRID + 90) / 180 * (NLAT - 1)).astype(int), 0, NLAT-1)
        # map lon -> j : normalize then map
        lon_norm = ((LON_GRID + 180) % 360) - 180
        j_idx = np.clip(np.round((lon_norm + 180) / 360 * (NLON - 1)).astype(int), 0, NLON-1)

        weights_grid = np.where(MASK[i_idx, j_idx] == 0, water_multiplier, 1.0)
        posterior = lik_total * weights_grid
    else:
        posterior = lik_total

    # optional smoothing (helps remove tiny isolated pixels)
    if smooth_sigma:
        posterior = gaussian_filter(posterior, sigma=smooth_sigma)

    # normalization
    s = posterior.sum()
    if s <= 0:
        raise ValueError("Posterior sum is zero. Increase grid span or check EKF outputs.")
    posterior = posterior / s

    return posterior, LAT_GRID, LON_GRID, GX, GY

# -------------------------
# Confidence rings & Top-X% cover
# -------------------------
def compute_confidence_rings(posterior, LAT_GRID, LON_GRID, levels=[0.5, 0.75, 0.95]):
    """
    Computes contour polygons (approx) as sets of grid cell centers enclosing cumulative probabilities.
    Returns dict {level: indices_mask}
    """
    flat = posterior.ravel()
    idx_sort = np.argsort(flat)[::-1]  # descending
    cumsum = np.cumsum(flat[idx_sort])
    results = {}
    for level in levels:
        # find positions where cumsum <= level
        sel = idx_sort[cumsum <= level]
        # include the smallest index that pushes over the level (to ensure coverage)
        if sel.size == 0:
            sel = idx_sort[:1]
        mask = np.zeros_like(flat, dtype=bool)
        mask[sel] = True
        mask_grid = mask.reshape(posterior.shape)
        results[level] = mask_grid
    return results

def top_x_polygon_from_posterior(posterior, LAT_GRID, LON_GRID, target_prob=0.75):
    """
    Return a polygon (convex hull of selected cell centers) covering at least target_prob.
    For demo and speed we use convex hull of top cells.
    Returns shapely Polygon
    """
    flat = posterior.ravel()
    idx_sort = np.argsort(flat)[::-1]
    cumsum = np.cumsum(flat[idx_sort])
    # how many needed
    k = np.searchsorted(cumsum, target_prob) + 1
    sel_idx = idx_sort[:k]
    # convert to lat/lon centers
    nrows, ncols = posterior.shape
    r = sel_idx // ncols
    c = sel_idx % ncols
    points = []
    for rr, cc in zip(r, c):
        points.append((float(LON_GRID[rr, cc]), float(LAT_GRID[rr, cc])))
    if len(points) == 0:
        return None
    mp = MultiPoint(points)
    hull = mp.convex_hull
    return hull

# -------------------------
# Area helper (in km^2)
# -------------------------
def compute_area_of_cells(posterior, res_m):
    """
    Compute total area (km^2) of all cells with non-zero weight, or sum weighted area.
    For Top-X% selected cells we compute count * res_m^2
    """
    # simple: each cell area = res_m^2 (approx, valid for small grids)
    # For more accurate area on globe convert each cell to polygon and sum, but ok for demo
    nonzero = np.count_nonzero(posterior > 0)
    area_km2 = nonzero * (res_m**2) / 1e6
    return area_km2
