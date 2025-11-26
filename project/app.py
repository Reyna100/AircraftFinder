from flask import Flask, render_template, request, jsonify, redirect, url_for, session, flash
import os
import sys
import uuid
from datetime import datetime
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Import project modules
from project.src.opensky_auth import get_opensky_token
from project.src.ingest import get_latest_states, filter_states_by_region
from project.src.ekf import initialize_state_from_opensky, predict_trajectory, cov_ellipse
from project.src.weather import get_metar
from project.src.fusion import (
    compute_posterior_from_ekf,
    top_x_polygon_from_posterior,
    compute_confidence_rings
)
from project.visualize_and_generate_map import create_map, REGIONS
from project.src.alerts import get_tracker, AircraftAlert
from project.src.ekf import parse_opensky_state

# Get the base directory
BASE_DIR = Path(__file__).parent.parent
TEMPLATE_DIR = BASE_DIR / 'project' / 'templates'
STATIC_DIR = BASE_DIR / 'static'

app = Flask(__name__, 
            template_folder=str(TEMPLATE_DIR),
            static_folder=str(STATIC_DIR))
app.secret_key = os.urandom(24)  # For session management

# Ensure static/maps directory exists
maps_dir = STATIC_DIR / 'maps'
maps_dir.mkdir(parents=True, exist_ok=True)

# Initialize aircraft alert tracker
alert_tracker = get_tracker(storage_path=BASE_DIR / 'data' / 'aircraft_history.json')
(BASE_DIR / 'data').mkdir(exist_ok=True)


@app.route("/")
def home():
    """Homepage - Region selection"""
    return render_template('home.html', regions=REGIONS)


@app.route("/region/<region_id>")
def region_flights(region_id):
    """Display aircraft list for selected region"""
    if region_id not in REGIONS:
        flash("Invalid region selected.", "error")
        return redirect(url_for('home'))
    
    region_name, region_bbox = REGIONS[region_id]
    
    try:
        # Fetch OpenSky token and states
        token = get_opensky_token()
        states_json = get_latest_states(token)
        
        # Filter by region
        states_list = states_json.get("states", [])
        region_flights = filter_states_by_region(states_list, region_bbox)
        
        # Format flights for display and update tracker
        flights = []
        current_aircraft_states = {}
        current_time = datetime.utcnow()
        
        for s in region_flights[:500]:  # Limit to 500 for performance
            try:
                icao = s[0] or "Unknown"
                callsign = (s[1] or "").strip() or "Unknown"
                lat = s[6]
                lon = s[5]
                alt = s[7]
                speed = s[9]
                heading = s[10]
                
                if lat is not None and lon is not None and icao != "Unknown":
                    # Update tracker with current state
                    current_aircraft_states[icao] = {
                        'lat': lat,
                        'lon': lon,
                        'altitude': alt,
                        'speed': speed,
                        'heading': heading
                    }
                    
                    # Update tracker (tracks state over time)
                    alert_tracker.update_aircraft_state(icao, {
                        'lat': lat,
                        'lon': lon,
                        'altitude': alt,
                        'speed': speed,
                        'heading': heading
                    }, current_time=current_time)
                    
                    # Get alerts for this aircraft
                    aircraft_alerts = alert_tracker.get_active_alerts(icao=icao)
                    recent_alerts = [a for a in aircraft_alerts 
                                   if (current_time - a.timestamp).total_seconds() < 3600]  # Last hour
                    
                    # Determine alert status
                    has_critical = any(a.severity == 'critical' for a in recent_alerts)
                    has_warning = any(a.severity == 'warning' for a in recent_alerts)
                    
                    flights.append({
                        'icao': icao,
                        'callsign': callsign,
                        'lat': lat,
                        'lon': lon,
                        'altitude': alt,
                        'speed': speed,
                        'has_alert': len(recent_alerts) > 0,
                        'has_critical_alert': has_critical,
                        'has_warning_alert': has_warning,
                        'alerts': [a.to_dict() for a in recent_alerts[:3]]  # Latest 3 alerts
                    })
            except:
                continue
        
        # Check for silence alerts (aircraft that disappeared)
        silence_alerts = alert_tracker.check_silence_alerts(
            current_aircraft_states, 
            silence_threshold=300,  # 5 minutes
            current_time=current_time
        )
        
        # Add missing aircraft to the list with alerts
        for alert in silence_alerts:
            if alert.icao not in [f['icao'] for f in flights]:
                status = alert_tracker.get_aircraft_status(alert.icao, current_time)
                last_state = status.get('last_state') or {}
                
                flights.append({
                    'icao': alert.icao,
                    'callsign': last_state.get('callsign', 'Unknown'),
                    'lat': last_state.get('lat'),
                    'lon': last_state.get('lon'),
                    'altitude': last_state.get('altitude'),
                    'speed': last_state.get('speed'),
                    'has_alert': True,
                    'has_critical_alert': alert.severity == 'critical',
                    'has_warning_alert': alert.severity == 'warning',
                    'is_missing': True,
                    'time_since_last_contact': status.get('time_since_last_contact'),
                    'alerts': [alert.to_dict()]
                })
        
        if not flights:
            flash(f"No aircraft found in {region_name} region.", "warning")
            return redirect(url_for('home'))
        
        session['region_id'] = region_id
        session['region_name'] = region_name
        
        return render_template('aircraft_list.html', 
                             flights=flights, 
                             region_name=region_name)
    
    except Exception as e:
        flash(f"Error fetching aircraft data: {str(e)}", "error")
        return redirect(url_for('home'))


@app.route("/predict/<icao>")
def predict_aircraft(icao):
    """Generate crash prediction map for selected aircraft"""
    try:
        # Fetch current aircraft states
        token = get_opensky_token()
        states_json = get_latest_states(token)
        
        # Find the aircraft by ICAO
        chosen_state = None
        for s in states_json.get("states", []):
            if s[0] and s[0].upper() == icao.upper():
                chosen_state = s
                break
        
        if not chosen_state:
            flash(f"Aircraft {icao} not found in current data.", "error")
            return redirect(url_for('home'))
        
        # Initialize EKF
        mean0, P0, transformer, transformer_inv = initialize_state_from_opensky(chosen_state)
        
        # Get weather data (default to Chennai/VOMM, but could be made dynamic)
        # In a real system, you'd determine nearest METAR station based on aircraft location
        met = get_metar("VOMM")
        wind_u = met["u"] if met else 0.0
        wind_v = met["v"] if met else 0.0
        
        def wind_func(k, mean_vec):
            return (wind_u, wind_v)
        
        # Predict trajectory (10 minutes ahead, 60-second intervals)
        means, covs = predict_trajectory(mean0, P0, transformer, wind_func, dt=60.0, steps=10)
        
        # Compute posterior probability distribution
        posterior, LAT_GRID, LON_GRID, GX, GY = compute_posterior_from_ekf(
            means, covs, transformer_inv,
            use_time_aggregation=True,
            time_decay_lambda=0.2,
            span_m=20000.0,
            res_m=300.0,
            apply_water_mask=True,
            water_multiplier=0.6,
            smooth_sigma=1.0
        )
        
        # Generate search polygons and ellipses
        hull = top_x_polygon_from_posterior(posterior, LAT_GRID, LON_GRID, 0.75)
        final_cov = covs[-1][:2, :2]
        ell = cov_ellipse(means[-1][:2], final_cov, nsig=2)
        
        # Generate unique filename
        map_filename = f"map_{icao}_{uuid.uuid4().hex[:8]}.html"
        map_path = str(maps_dir / map_filename)
        
        # Create map
        center_lat = chosen_state[6]
        center_lon = chosen_state[5]
        
        create_map(
            center_lat, center_lon,
            posterior, LAT_GRID, LON_GRID,
            means,
            transformer_inv,
            last_state=chosen_state,
            hull=hull,
            ellipses=[ell],
            out_html=map_path
        )
        
        # Store aircraft info in session
        session['icao'] = icao
        session['callsign'] = (chosen_state[1] or "").strip() or "Unknown"
        session['map_filename'] = map_filename
        
        return redirect(url_for('view_map', map_file=map_filename))
    
    except Exception as e:
        flash(f"Error generating prediction: {str(e)}", "error")
        return redirect(url_for('home'))


@app.route("/map/<map_file>")
def view_map(map_file):
    """Display generated map"""
    map_path = maps_dir / map_file
    
    if not map_path.exists():
        flash("Map file not found.", "error")
        return redirect(url_for('home'))
    
    icao = session.get('icao', 'Unknown')
    callsign = session.get('callsign', 'Unknown')
    
    return render_template('map_viewer.html', 
                         map_file=map_file,
                         icao=icao,
                         callsign=callsign)


@app.route("/api/aircraft/<icao>")
def api_aircraft_info(icao):
    """API endpoint to get aircraft current state with alerts"""
    try:
        token = get_opensky_token()
        states_json = get_latest_states(token)
        current_time = datetime.utcnow()
        
        aircraft_data = None
        for s in states_json.get("states", []):
            if s[0] and s[0].upper() == icao.upper():
                # Parse state
                state_dict = parse_opensky_state(s)
                
                # Update tracker
                alert_tracker.update_aircraft_state(icao, {
                    'lat': s[6],
                    'lon': s[5],
                    'altitude': s[7],
                    'speed': s[9],
                    'heading': s[10]
                }, current_time=current_time)
                
                # Get alerts
                alerts = alert_tracker.get_active_alerts(icao=icao)
                recent_alerts = [a.to_dict() for a in alerts 
                               if (current_time - a.timestamp).total_seconds() < 3600]
                
                # Get status
                status = alert_tracker.get_aircraft_status(icao, current_time)
                
                aircraft_data = {
                    'icao': s[0],
                    'callsign': (s[1] or "").strip(),
                    'lat': s[6],
                    'lon': s[5],
                    'altitude': s[7],
                    'speed': s[9],
                    'heading': s[10],
                    'status': status,
                    'alerts': recent_alerts,
                    'has_alert': len(recent_alerts) > 0,
                    'has_critical': any(a['severity'] == 'critical' for a in recent_alerts),
                    'has_warning': any(a['severity'] == 'warning' for a in recent_alerts)
                }
                break
        
        if not aircraft_data:
            # Check if we have history for this aircraft (might be missing)
            status = alert_tracker.get_aircraft_status(icao, current_time)
            alerts = alert_tracker.get_active_alerts(icao=icao)
            recent_alerts = [a.to_dict() for a in alerts 
                           if (current_time - a.timestamp).total_seconds() < 3600]
            
            if status.get('last_state'):
                return jsonify({
                    'icao': icao,
                    'status': status,
                    'alerts': recent_alerts,
                    'has_alert': len(recent_alerts) > 0,
                    'is_missing': True,
                    'error': 'Aircraft not in current data feed'
                })
            
            return jsonify({'error': 'Aircraft not found'}), 404
        
        return jsonify(aircraft_data)
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route("/api/regions")
def api_regions():
    """API endpoint to get all regions"""
    regions_data = {}
    for key, (name, bbox) in REGIONS.items():
        regions_data[key] = {
            'name': name,
            'bbox': bbox
        }
    return jsonify(regions_data)


@app.route("/api/alerts/<icao>")
def api_aircraft_alerts(icao):
    """API endpoint to get alerts for a specific aircraft"""
    try:
        alerts = alert_tracker.get_active_alerts(icao=icao)
        
        # Get only recent alerts (last hour)
        current_time = datetime.utcnow()
        recent_alerts = [
            a.to_dict() for a in alerts 
            if (current_time - a.timestamp).total_seconds() < 3600
        ]
        
        # Get aircraft status
        status = alert_tracker.get_aircraft_status(icao, current_time)
        
        return jsonify({
            'icao': icao,
            'status': status,
            'alerts': recent_alerts,
            'alert_count': len(recent_alerts),
            'has_critical': any(a['severity'] == 'critical' for a in recent_alerts),
            'has_warning': any(a['severity'] == 'warning' for a in recent_alerts)
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route("/api/alerts")
def api_all_alerts():
    """API endpoint to get all active alerts"""
    try:
        alerts = alert_tracker.get_active_alerts()
        
        # Get only recent alerts (last hour)
        current_time = datetime.utcnow()
        recent_alerts = [
            a.to_dict() for a in alerts 
            if (current_time - a.timestamp).total_seconds() < 3600
        ]
        
        # Group by aircraft
        alerts_by_aircraft = {}
        for alert in recent_alerts:
            icao = alert['icao']
            if icao not in alerts_by_aircraft:
                alerts_by_aircraft[icao] = []
            alerts_by_aircraft[icao].append(alert)
        
        return jsonify({
            'total_alerts': len(recent_alerts),
            'aircraft_count': len(alerts_by_aircraft),
            'alerts_by_aircraft': alerts_by_aircraft,
            'all_alerts': recent_alerts
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.errorhandler(404)
def not_found(error):
    return render_template('error.html', 
                         error_code=404, 
                         error_message="Page not found"), 404


@app.errorhandler(500)
def internal_error(error):
    return render_template('error.html', 
                         error_code=500, 
                         error_message="Internal server error"), 500


if __name__ == "__main__":
    app.run(debug=True, host='0.0.0.0', port=5000)
