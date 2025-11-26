# project/src/fusion.py
import numpy as np
from shapely.geometry import MultiPoint, mapping
from shapely.ops import unary_union
from project.src.ekf import ekf_likelihood_on_grid
from project.src.watermask import MASK, latlon_to_idx, water_weight

# ----------------------------------------------------
# Custom Gaussian Filter (Replaces SciPy)
# ----------------------------------------------------
def gaussian_filter(data, sigma):
    size = int(6 * sigma + 1)
    if size % 2 == 0:
        size += 1

    x = np.linspace(-(size // 2), size // 2, size)
    kernel = np.exp(-0.5 * (x / sigma) ** 2)
    kernel /= kernel.sum()

    out = np.apply_along_axis(lambda m: np.convolve(m, kernel, mode='same'), axis=0, arr=data)
    out = np.apply_along_axis(lambda m: np.convolve(m, kernel, mode='same'), axis=1, arr=out)

    return out


# -------------------------
# Utilities
# -------------------------
def build_grid_around(mean_xy, span_m=50000.0, res_m=500.0):
    x0, y0 = mean_xy
    xs = np.arange(x0 - span_m, x0 + span_m + 1e-9, res_m)
    ys = np.arange(y0 - span_m, y0 + span_m + 1e-9, res_m)
    GX, GY = np.meshgrid(xs, ys)
    return GX, GY, xs, ys


def grid_xy_to_latlon_grid(GX, GY, transformer_inv):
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
def compute_posterior_from_ekf(
    means, covs, transformer_inv,
    use_time_aggregation=True,
    steps_to_use=None,
    time_decay_lambda=0.1,
    span_m=50000.0, res_m=500.0,
    apply_water_mask=True,
    water_multiplier=0.6,
    smooth_sigma=None
):
    T = means.shape[0] - 1
    if steps_to_use is None:
        steps_to_use = list(range(max(0, T-5), T+1)) if use_time_aggregation else [T]

    selected_means = means[steps_to_use]
    center = selected_means[-1][:2]

    GX, GY, xs, ys = build_grid_around(center, span_m=span_m, res_m=res_m)

    lik_total = np.zeros_like(GX, dtype=float)

    if len(steps_to_use) == 1:
        weights = [1.0]
    else:
        rel_idx = np.arange(len(steps_to_use))[::-1]
        weights = np.exp(-time_decay_lambda * rel_idx)
        weights /= weights.sum()

    for w, idx in zip(weights, steps_to_use):
        mean = means[idx][:2]
        cov = covs[idx][:2, :2]
        lik = ekf_likelihood_on_grid(mean, cov, GX, GY)
        lik_total += w * lik

    LAT_GRID, LON_GRID = grid_xy_to_latlon_grid(GX, GY, transformer_inv)

    if apply_water_mask:
        from project.src.watermask import NLAT, NLON

        i_idx = np.clip(np.round((LAT_GRID + 90) / 180 * (NLAT - 1)).astype(int), 0, NLAT - 1)

        lon_norm = ((LON_GRID + 180) % 360) - 180
        j_idx = np.clip(np.round((lon_norm + 180) / 360 * (NLON - 1)).astype(int), 0, NLON - 1)

        weights_grid = np.where(MASK[i_idx, j_idx] == 0, water_multiplier, 1.0)
        posterior = lik_total * weights_grid
    else:
        posterior = lik_total

    if smooth_sigma:
        posterior = gaussian_filter(posterior, sigma=smooth_sigma)

    s = posterior.sum()
    if s <= 0:
        raise ValueError("Posterior sum is zero. Increase grid span or check EKF outputs.")

    posterior /= s

    return posterior, LAT_GRID, LON_GRID, GX, GY


# -------------------------
# Confidence rings & Top-X% cover
# -------------------------
def compute_confidence_rings(posterior, LAT_GRID, LON_GRID, levels=[0.5, 0.75, 0.95]):
    flat = posterior.ravel()
    idx_sort = np.argsort(flat)[::-1]
    cumsum = np.cumsum(flat[idx_sort])
    results = {}

    for level in levels:
        sel = idx_sort[cumsum <= level]
        if sel.size == 0:
            sel = idx_sort[:1]

        mask = np.zeros_like(flat, dtype=bool)
        mask[sel] = True
        mask_grid = mask.reshape(posterior.shape)
        results[level] = mask_grid

    return results


def top_x_polygon_from_posterior(posterior, LAT_GRID, LON_GRID, target_prob=0.75):
    flat = posterior.ravel()
    idx_sort = np.argsort(flat)[::-1]
    cumsum = np.cumsum(flat[idx_sort])
    k = np.searchsorted(cumsum, target_prob) + 1
    sel_idx = idx_sort[:k]

    nrows, ncols = posterior.shape
    r = sel_idx // ncols
    c = sel_idx % ncols

    points = [(float(LON_GRID[rr, cc]), float(LAT_GRID[rr, cc])) for rr, cc in zip(r, c)]

    if len(points) == 0:
        return None

    mp = MultiPoint(points)
    hull = mp.convex_hull
    return hull


# -------------------------
# Area helper (in km^2)
# -------------------------
def compute_area_of_cells(posterior, res_m):
    nonzero = np.count_nonzero(posterior > 0)
    area_km2 = nonzero * (res_m ** 2) / 1e6
    return area_km2
