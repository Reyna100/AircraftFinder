"""
Alert Logic Module for Aircraft Finder
Detects when flights go silent, altitude drops, speed drops, etc.
"""
from datetime import datetime, timedelta
from typing import Dict, Optional, List, Tuple
import json
from pathlib import Path


class AircraftAlert:
    """Represents an alert for an aircraft"""
    
    def __init__(self, icao: str, alert_type: str, severity: str, message: str, 
                 timestamp: datetime, metadata: Optional[Dict] = None):
        self.icao = icao
        self.alert_type = alert_type  # 'silence', 'altitude_zero', 'speed_zero', 'rapid_descent'
        self.severity = severity  # 'warning', 'critical'
        self.message = message
        self.timestamp = timestamp
        self.metadata = metadata or {}
    
    def to_dict(self):
        """Convert alert to dictionary for JSON serialization"""
        return {
            'icao': self.icao,
            'alert_type': self.alert_type,
            'severity': self.severity,
            'message': self.message,
            'timestamp': self.timestamp.isoformat(),
            'metadata': self.metadata
        }


class AircraftStateTracker:
    """Tracks aircraft state over time for alert detection"""
    
    # Default thresholds (in seconds)
    DEFAULT_SILENCE_THRESHOLD = 300  # 5 minutes
    DEFAULT_ALTITUDE_ZERO_THRESHOLD = 100  # 100 meters (consider as ground/zero)
    DEFAULT_SPEED_ZERO_THRESHOLD = 5  # 5 m/s (consider as stationary)
    
    def __init__(self, storage_path: Optional[Path] = None):
        """
        Initialize the tracker.
        
        Args:
            storage_path: Path to store aircraft state history (optional)
        """
        self.storage_path = storage_path
        self.aircraft_history: Dict[str, Dict] = {}
        self.alerts: Dict[str, List[AircraftAlert]] = {}
        
        # Load existing history if storage path exists
        if storage_path and storage_path.exists():
            self._load_history()
    
    def _load_history(self):
        """Load aircraft history from storage"""
        if not self.storage_path or not self.storage_path.exists():
            return
            
        try:
            # Check if file is empty
            if self.storage_path.stat().st_size == 0:
                self.aircraft_history = {}
                return

            with open(self.storage_path, 'r') as f:
                try:
                    data = json.load(f)
                except json.JSONDecodeError:
                    print(f"Warning: Aircraft history file at {self.storage_path} is corrupt. Initializing new history.")
                    self.aircraft_history = {}
                    return

                # Convert timestamp strings back to datetime objects
                for icao, history in data.items():
                    if 'last_seen' in history and history['last_seen']:
                        try:
                            history['last_seen'] = datetime.fromisoformat(history['last_seen'])
                        except ValueError:
                            # If ISO format fails, use current time as fallback
                            history['last_seen'] = datetime.utcnow()
                    
                    if 'first_seen' in history and history['first_seen'] and isinstance(history['first_seen'], str):
                        try:
                            history['first_seen'] = datetime.fromisoformat(history['first_seen'])
                        except ValueError:
                            pass
                            
                    self.aircraft_history[icao] = history
        except Exception as e:
            print(f"Error loading aircraft history: {e}")
    
    def _save_history(self):
        """Save aircraft history to storage"""
        if not self.storage_path:
            return
        
        try:
            # Create directory if it doesn't exist
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Convert datetime to ISO format for JSON
            data = {}
            for icao, history in self.aircraft_history.items():
                data[icao] = history.copy()
                if 'last_seen' in data[icao] and isinstance(data[icao]['last_seen'], datetime):
                    data[icao]['last_seen'] = data[icao]['last_seen'].isoformat()
            
            with open(self.storage_path, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"Error saving aircraft history: {e}")
    
    def update_aircraft_state(self, icao: str, state: Dict, current_time: Optional[datetime] = None):
        """
        Update aircraft state and check for alerts.
        
        Args:
            icao: Aircraft ICAO hex code
            state: Aircraft state dictionary with keys: lat, lon, altitude, speed, heading, timestamp
            current_time: Current time (defaults to now)
        """
        if current_time is None:
            current_time = datetime.utcnow()
        
        # Get previous state if exists
        prev_state = self.aircraft_history.get(icao, {})
        
        # Update history
        self.aircraft_history[icao] = {
            'last_seen': current_time,
            'last_state': state,
            'first_seen': prev_state.get('first_seen', current_time),
            'last_altitude': state.get('altitude'),
            'last_speed': state.get('speed'),
            'last_lat': state.get('lat'),
            'last_lon': state.get('lon'),
            'last_heading': state.get('heading')
        }
        
        # Check for alerts
        alerts = self._check_alerts(icao, state, prev_state, current_time)
        
        # Store alerts
        if icao not in self.alerts:
            self.alerts[icao] = []
        self.alerts[icao].extend(alerts)
        
        # Keep only last 100 alerts per aircraft
        if len(self.alerts[icao]) > 100:
            self.alerts[icao] = self.alerts[icao][-100:]
        
        # Save history
        self._save_history()
        
        return alerts
    
    def _check_alerts(self, icao: str, current_state: Dict, prev_state: Dict, 
                     current_time: datetime) -> List[AircraftAlert]:
        """Check for various alert conditions"""
        alerts = []
        
        # Extract values
        altitude = current_state.get('altitude')
        speed = current_state.get('speed')
        prev_altitude = prev_state.get('last_altitude')
        prev_speed = prev_state.get('last_speed')
        
        # 1. Check altitude dropping to zero
        if altitude is not None:
            if altitude <= self.DEFAULT_ALTITUDE_ZERO_THRESHOLD:
                if prev_altitude is None or prev_altitude > self.DEFAULT_ALTITUDE_ZERO_THRESHOLD:
                    alerts.append(AircraftAlert(
                        icao=icao,
                        alert_type='altitude_zero',
                        severity='critical',
                        message=f"Aircraft altitude dropped to {altitude:.0f}m (near ground/zero)",
                        timestamp=current_time,
                        metadata={'altitude': altitude, 'previous_altitude': prev_altitude}
                    ))
                elif prev_altitude is not None and (prev_altitude - altitude) > 500:
                    # Rapid descent (>500m drop)
                    alerts.append(AircraftAlert(
                        icao=icao,
                        alert_type='rapid_descent',
                        severity='warning',
                        message=f"Rapid descent detected: {prev_altitude:.0f}m → {altitude:.0f}m",
                        timestamp=current_time,
                        metadata={'altitude': altitude, 'previous_altitude': prev_altitude}
                    ))
        
        # 2. Check speed dropping to zero
        if speed is not None:
            if speed <= self.DEFAULT_SPEED_ZERO_THRESHOLD:
                if prev_speed is None or prev_speed > self.DEFAULT_SPEED_ZERO_THRESHOLD:
                    alerts.append(AircraftAlert(
                        icao=icao,
                        alert_type='speed_zero',
                        severity='critical',
                        message=f"Aircraft speed dropped to {speed:.1f} m/s (stationary/stall)",
                        timestamp=current_time,
                        metadata={'speed': speed, 'previous_speed': prev_speed}
                    ))
        
        return alerts
    
    def check_silence_alerts(self, current_aircraft: Dict[str, Dict], 
                            silence_threshold: Optional[int] = None,
                            current_time: Optional[datetime] = None) -> List[AircraftAlert]:
        """
        Check for aircraft that have gone silent (not seen in recent data).
        
        Args:
            current_aircraft: Dictionary of {icao: state_dict} for currently visible aircraft
            silence_threshold: Seconds since last contact to trigger alert (default: 5 minutes)
            current_time: Current time (defaults to now)
        
        Returns:
            List of silence alerts
        """
        if current_time is None:
            current_time = datetime.utcnow()
        
        if silence_threshold is None:
            silence_threshold = self.DEFAULT_SILENCE_THRESHOLD
        
        alerts = []
        current_icaos = set(current_aircraft.keys())
        
        # Check all tracked aircraft
        for icao, history in self.aircraft_history.items():
            # Skip if aircraft is currently visible
            if icao in current_icaos:
                continue
            
            last_seen = history.get('last_seen')
            if last_seen:
                if isinstance(last_seen, str):
                    try:
                        last_seen = datetime.fromisoformat(last_seen)
                    except:
                        last_seen = None
                elif not isinstance(last_seen, datetime):
                    last_seen = None
            
            if last_seen:
                time_since_last_contact = (current_time - last_seen).total_seconds()
                
                if time_since_last_contact >= silence_threshold:
                    # CHECK FOR LANDED FLIGHTS (Refinement)
                    # If aircraft was at low altitude and speed, it likely landed normally
                    last_state = history.get('last_state') or {}
                    last_alt = last_state.get('altitude')
                    last_spd = last_state.get('speed')
                    
                    is_likely_landed = (
                        last_alt is not None and last_alt < 300 and  # Below 300m
                        last_spd is not None and last_spd < 70       # Below 70 m/s (~136 knots)
                    )
                    
                    if is_likely_landed:
                        # Log or skip silentalert for likely landed aircraft
                        continue

                    # Check if we already have a recent silence alert for this aircraft
                    existing_alerts = self.alerts.get(icao, [])
                    recent_silence = any(
                        a.alert_type == 'silence' and 
                        (current_time - a.timestamp).total_seconds() < 60
                        for a in existing_alerts
                    )
                    
                    if not recent_silence:
                        severity = 'critical' if time_since_last_contact >= silence_threshold * 2 else 'warning'
                        
                        alerts.append(AircraftAlert(
                            icao=icao,
                            alert_type='silence',
                            severity=severity,
                            message=f"Aircraft silent for {int(time_since_last_contact / 60)} minutes",
                            timestamp=current_time,
                            metadata={
                                'time_since_last_contact': time_since_last_contact,
                                'last_seen': last_seen.isoformat(),
                                'last_state': history.get('last_state')
                            }
                        ))
                        
                        # Store alert
                        if icao not in self.alerts:
                            self.alerts[icao] = []
                        self.alerts[icao].append(alerts[-1])
        
        return alerts
    
    def get_active_alerts(self, icao: Optional[str] = None, 
                         alert_type: Optional[str] = None) -> List[AircraftAlert]:
        """
        Get active alerts for aircraft.
        
        Args:
            icao: Filter by specific aircraft (None for all)
            alert_type: Filter by alert type (None for all)
        
        Returns:
            List of active alerts
        """
        all_alerts = []
        
        if icao:
            aircraft_list = [icao] if icao in self.alerts else []
        else:
            aircraft_list = list(self.alerts.keys())
        
        for a_icao in aircraft_list:
            for alert in self.alerts.get(a_icao, []):
                if alert_type is None or alert.alert_type == alert_type:
                    all_alerts.append(alert)
        
        # Sort by timestamp (newest first)
        all_alerts.sort(key=lambda x: x.timestamp, reverse=True)
        
        return all_alerts
    
    def get_aircraft_status(self, icao: str, current_time: Optional[datetime] = None) -> Dict:
        """
        Get status information for an aircraft.
        
        Returns:
            Dictionary with status information including time since last contact
        """
        if current_time is None:
            current_time = datetime.utcnow()
        
        history = self.aircraft_history.get(icao, {})
        last_seen = history.get('last_seen')
        
        if last_seen:
            if isinstance(last_seen, str):
                try:
                    last_seen = datetime.fromisoformat(last_seen)
                except:
                    last_seen = None
            elif not isinstance(last_seen, datetime):
                last_seen = None
        
        time_since_last_contact = None
        if last_seen:
            time_since_last_contact = (current_time - last_seen).total_seconds()
        
        return {
            'icao': icao,
            'last_seen': last_seen.isoformat() if last_seen else None,
            'time_since_last_contact': time_since_last_contact,
            'is_missing': time_since_last_contact is not None and time_since_last_contact >= self.DEFAULT_SILENCE_THRESHOLD if time_since_last_contact else False,
            'last_state': history.get('last_state'),
            'first_seen': history.get('first_seen').isoformat() if history.get('first_seen') else None
        }


# Global tracker instance
_tracker_instance: Optional[AircraftStateTracker] = None

def get_tracker(storage_path: Optional[Path] = None) -> AircraftStateTracker:
    """Get or create the global aircraft tracker instance"""
    global _tracker_instance
    
    if _tracker_instance is None:
        if storage_path is None:
            # Default storage path
            storage_path = Path(__file__).parent.parent.parent / 'data' / 'aircraft_history.json'
        _tracker_instance = AircraftStateTracker(storage_path=storage_path)
    
    return _tracker_instance

