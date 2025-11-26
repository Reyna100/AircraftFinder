import numpy as np
from pyproj import Transformer
from math import radians, pi

def make_transformers(ref_lat, ref_lon):
    proj_str = f"+proj=aeqd +lat_0={ref_lat} +lon_0={ref_lon} +datum=WGS84 +units=m +no_defs"
    transformer = Transformer.from_crs("EPSG:4326", proj_str, always_xy=True)
    transformer_inv = Transformer.from_crs(proj_str, "EPSG:4326", always_xy=True)
    return transformer, transformer_inv

def latlon_to_xy(lat, lon, transformer):
    x, y = transformer.transform(lon, lat)
    return np.array([x, y])

def xy_to_latlon(x, y, transformer_inv):
    lon, lat = transformer_inv.transform(x, y)
    return lat, lon

def parse_opensky_state(state):
    lon = state[5]
    lat = state[6]
    alt = state[7]
    speed = state[9]
    heading = state[10]
    ts = state[4] or state[3]
    return {
        "lat": lat,
        "lon": lon,
        "alt_m": alt,
        "speed_mps": speed,
        "heading_deg": heading,
        "timestamp": ts
    }

def speed_heading_to_vxy(speed_mps, heading_deg):
    if speed_mps is None or heading_deg is None:
        return np.array([0.0, 0.0])
    th = radians(heading_deg)
    vx = speed_mps * np.sin(th)
    vy = speed_mps * np.cos(th)
    return np.array([vx, vy])

def make_matrices(dt, process_noise_pos=5.0, process_noise_vel=1.0):
    F = np.array([
        [1, 0, dt, 0],
        [0, 1, 0, dt],
        [0, 0, 1, 0],
        [0, 0, 0, 1]
    ], dtype=float)
    B = np.array([
        [0, 0],
        [0, 0],
        [1, 0],
        [0, 1]
    ], dtype=float)
    q_pos = process_noise_pos ** 2
    q_vel = process_noise_vel ** 2
    Q = np.diag([q_pos, q_pos, q_vel, q_vel])
    return F, B, Q

def initialize_state_from_opensky(state, ref_lat=None, ref_lon=None):
    s = parse_opensky_state(state)
    lat = s["lat"]
    lon = s["lon"]
    if lat is None or lon is None:
        raise ValueError("State missing lat/lon")
    if ref_lat is None:
        ref_lat = lat
    if ref_lon is None:
        ref_lon = lon
    transformer, transformer_inv = make_transformers(ref_lat, ref_lon)
    xy = latlon_to_xy(lat, lon, transformer)
    speed = s["speed_mps"] or 0.0
    heading = s["heading_deg"] or 0.0
    vx, vy = speed_heading_to_vxy(speed, heading)
    mean = np.array([xy[0], xy[1], vx, vy], dtype=float)
    P = np.diag([500.0**2, 500.0**2, 20.0**2, 20.0**2])
    return mean, P, transformer, transformer_inv

def predict_trajectory(mean0, P0, transformer, wind_func=None, dt=60.0, steps=30,
                       process_noise_pos=5.0, process_noise_vel=1.0):
    F, B, Q = make_matrices(dt, process_noise_pos, process_noise_vel)
    means = [mean0.copy()]
    covs = [P0.copy()]
    mean = mean0.copy()
    P = P0.copy()
    for k in range(steps):
        if wind_func:
            u = np.array(wind_func(k, mean), dtype=float)
        else:
            u = np.array([0.0, 0.0], dtype=float)
        mean = F @ mean + B @ u
        P = F @ P @ F.T + Q
        means.append(mean.copy())
        covs.append(P.copy())
    return np.array(means), np.array(covs)

def _multivariate_normal_pdf(pts, mean, cov):
    mean = np.asarray(mean, dtype=float)
    cov = np.asarray(cov, dtype=float)
    d = mean.size
    eps = 1e-8
    cov_reg = cov + np.eye(d) * eps
    sign, logdet = np.linalg.slogdet(cov_reg)
    if sign <= 0:
        cov_reg = cov_reg + np.eye(d) * 1e-6
        sign, logdet = np.linalg.slogdet(cov_reg)
    inv_cov = np.linalg.inv(cov_reg)
    diff = pts - mean.reshape(1, -1)
    mahal = np.einsum('ij,jk,ik->i', diff, inv_cov, diff)
    log_norm = -0.5 * (d * np.log(2 * pi) + logdet)
    log_pdf = log_norm - 0.5 * mahal
    return np.exp(log_pdf)

def ekf_likelihood_on_grid(mean_xy, cov_xy, grid_x, grid_y):
    pts = np.stack([grid_x.ravel(), grid_y.ravel()], axis=1)
    pdf = _multivariate_normal_pdf(pts, mean_xy, cov_xy)
    return pdf.reshape(grid_x.shape)

def cov_ellipse(mean_xy, cov_xy, nsig=2, npoints=64):
    vals, vecs = np.linalg.eigh(cov_xy)
    order = vals.argsort()[::-1]
    vals = vals[order]
    vecs = vecs[:, order]
    a = nsig * np.sqrt(max(vals[0], 0.0))
    b = nsig * np.sqrt(max(vals[1], 0.0))
    t = np.linspace(0, 2*np.pi, npoints)
    circle = np.stack([a*np.cos(t), b*np.sin(t)], axis=1)
    ellipse = circle.dot(vecs.T) + mean_xy
    return ellipse
