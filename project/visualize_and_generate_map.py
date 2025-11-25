# project/visualize_and_generate_map.py

import folium
import numpy as np
import branca.colormap as cm
from shapely.geometry import Polygon, Point

from project.src.ingest import get_latest_states
from project.src.opensky_auth import get_opensky_token
from project.src.weather import get_metar
from project.src.ekf import initialize_state_from_opensky, predict_trajectory, cov_ellipse
from project.src.fusion import (
    compute_posterior_from_ekf,
    top_x_polygon_from_posterior,
    compute_confidence_rings
)

# ---------------------------
# Region definitions (rectangular bboxes)
# ---------------------------
REGIONS = {
    "1": ("India",       {"lamin": 5.0,  "lamax": 38.0, "lomin": 65.0,  "lomax": 100.0}),
    "2": ("Europe",      {"lamin": 35.0, "lamax": 70.0, "lomin": -10.0, "lomax": 40.0}),
    "3": ("USA East",    {"lamin": 24.0, "lamax": 50.0, "lomin": -90.0, "lomax": -60.0}),
    "4": ("USA West",    {"lamin": 24.0, "lamax": 50.0, "lomin": -130.0,"lomax": -100.0}),
    "5": ("Middle East", {"lamin": 10.0, "lamax": 40.0, "lomin": 30.0,  "lomax": 60.0}),
    "6": ("SE Asia",     {"lamin": -10.0,"lamax": 25.0, "lomin": 95.0,  "lomax": 140.0})
}

# ---------------------------
# Helper: filter states by region
# ---------------------------
def filter_states_by_region(states_json, region_bbox):
    out = []
    for s in states_json.get("states", []):
        try:
            lat = s[6]
            lon = s[5]
            if lat is None or lon is None:
                continue
            if (
                region_bbox["lamin"] <= lat <= region_bbox["lamax"]
                and region_bbox["lomin"] <= lon <= region_bbox["lomax"]
            ):
                out.append(s)
        except:
            continue
    return out

# ---------------------------
# Create Map
# ---------------------------
def create_map(center_lat, center_lon, posterior, lat_grid, lon_grid,
               means_array, transformer_inv, last_state, hull=None, ellipses=None,
               out_html="map.html"):

    m = folium.Map(location=[center_lat, center_lon], zoom_start=7)
    colormap = cm.linear.magma.scale(0, 1)
    colormap.caption = 'Posterior probability (normalized)'
    m.add_child(colormap)

    # --- Aircraft marker ---
    try:
        callsign = (last_state[1] or "").strip()
        icao = last_state[0]
        popup_html = f"""
        <b>ICAO:</b> {icao}<br>
        <b>Callsign:</b> {callsign}<br>
        <b>Lat:</b> {last_state[6]}<br>
        <b>Lon:</b> {last_state[5]}<br>
        <b>Altitude:</b> {last_state[7]} m<br>
        <b>Speed:</b> {last_state[9]} m/s<br>
        <b>Track:</b> {last_state[10]}°
        """
    except:
        popup_html = "Aircraft info unavailable."

    folium.Marker(
        location=[center_lat, center_lon],
        popup=popup_html,
        tooltip="Last known position",
        icon=folium.Icon(color="blue", icon="plane", prefix="fa")
    ).add_to(m)

    # --- Heatmap (posterior) ---
    H, W = posterior.shape
    normalized = posterior / posterior.max()

    for i in range(H):
        for j in range(W):
            val = float(normalized[i, j])
            if val < 0.01:
                continue
            lat = float(lat_grid[i, j])
            lon = float(lon_grid[i, j])
            folium.CircleMarker(
                location=[lat, lon],
                radius=2,
                color=colormap(val),
                fill=True,
                fill_opacity=0.4 + val * 0.5
            ).add_to(m)

    # --- NEW: Smooth Trajectory Line instead of dots ---
    traj_points = []
    for mean in means_array:
        x, y = float(mean[0]), float(mean[1])
        lon, lat = transformer_inv.transform(x, y)
        traj_points.append([lat, lon])

    folium.PolyLine(
        traj_points,
        color="cyan",
        weight=4,
        opacity=0.9,
        tooltip="Predicted trajectory"
    ).add_to(m)

    # --- EKF ellipse ---
    if ellipses:
        for ell in ellipses:
            poly_pts = []
            for (x, y) in ell:
                lon, lat = transformer_inv.transform(x, y)
                poly_pts.append([lat, lon])
            folium.PolyLine(poly_pts, color="yellow", weight=2).add_to(m)

    # --- Top-X% polygon ---
    if hull is not None:
        hull_pts = []
        for (x, y) in hull.exterior.coords:
            lon, lat = transformer_inv.transform(x, y)
            hull_pts.append([lat, lon])
        folium.Polygon(
            hull_pts,
            color="red",
            fill=True,
            fill_opacity=0.15,
            weight=3,
            popup="Top-75% crash region"
        ).add_to(m)

    # --- Legend ---
    legend_html = """
    <div style="position: fixed; bottom: 10px; left: 10px; width: 260px;
    z-index:9999; font-size:12px; background:white; padding:8px;
    border-radius:6px; box-shadow:2px 2px 6px rgba(0,0,0,0.3);">
    <b>Legend</b><br>
    <i style="color:cyan">━━</i> Predicted trajectory <br>
    <i style="color:yellow">—</i> 95% EKF ellipse<br>
    <i style="color:red">■</i> Top-X% search polygon<br>
    Heatmap = crash probability<br>
    </div>
    """
    m.get_root().html.add_child(folium.Element(legend_html))

    m.save(out_html)
    print(f"\nMap saved to {out_html}")
    return m

# ---------------------------
# MAIN PROGRAM
# ---------------------------
if __name__ == "__main__":
    print("\n===== Aircraft Crash Prediction Map Generator =====\n")

    # 1. Choose region
    print("Select a region:")
    for key, (name, _) in REGIONS.items():
        print(f"[{key}] {name}")

    region_choice = input("\nEnter region number: ").strip()
    region_name, region_bbox = REGIONS[region_choice]

    # 2. Fetch states
    print(f"\nFetching flights for {region_name} ...")
    token = get_opensky_token()
    states_json = get_latest_states(token)

    region_flights = filter_states_by_region(states_json, region_bbox)

    # 3. User selects flight
    print("\nAvailable flights:\n")
    display_list = region_flights[:200]
    for i, s in enumerate(display_list, start=1):
        print(f"[{i}] {s[0]} — {(s[1] or '').strip()}")

    sel = input("\nEnter option or ICAO hex: ").strip().lower()
    chosen_state = None
    if sel.isdigit():
        chosen_state = display_list[int(sel)-1]
    else:
        for s in display_list:
            if (s[0] or "").lower() == sel:
                chosen_state = s
                break

    # 4. EKF init
    mean0, P0, transformer, transformer_inv = initialize_state_from_opensky(chosen_state)

    # 5. Weather
    met = get_metar("VOMM")
    wind_u = met["u"] if met else 0.0
    wind_v = met["v"] if met else 0.0

    def wind_func(k, mean_vec):
        return (wind_u, wind_v)

    # 6. Predict 10 min
    means, covs = predict_trajectory(mean0, P0, transformer, wind_func, dt=60.0, steps=10)

    # 7. Smaller heatmap area here ↓
    posterior, LAT_GRID, LON_GRID, GX, GY = compute_posterior_from_ekf(
        means, covs, transformer_inv,
        use_time_aggregation=True,
        time_decay_lambda=0.2,
        span_m=20000.0,   # << reduced from 50 km
        res_m=300.0,      # << sharper resolution
        apply_water_mask=True,
        water_multiplier=0.6,
        smooth_sigma=1.0
    )

    hull = top_x_polygon_from_posterior(posterior, LAT_GRID, LON_GRID, 0.75)
    final_cov = covs[-1][:2, :2]
    ell = cov_ellipse(means[-1][:2], final_cov, nsig=2)

    # 8. Generate map
    create_map(
        chosen_state[6], chosen_state[5],
        posterior, LAT_GRID, LON_GRID,
        means,
        transformer_inv,
        last_state=chosen_state,
        hull=hull,
        ellipses=[ell],
        out_html="map.html"
    )

    print("\nDONE — Open map.html\n")
