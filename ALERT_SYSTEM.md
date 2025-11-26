# Aircraft Alert System

This document explains the alert logic implementation for detecting when flights go silent or show dangerous conditions.

## Overview

The alert system monitors aircraft state over time and triggers alerts when:
1. **Aircraft goes silent** - No contact for a specified threshold (default: 5 minutes)
2. **Altitude drops to zero** - Aircraft altitude drops to near-ground level (≤100m)
3. **Speed drops to zero** - Aircraft speed drops to near-zero (≤5 m/s)
4. **Rapid descent** - Altitude drops by more than 500m between updates

## Alert Types

### 1. Silence Alert
- **Type**: `silence`
- **Severity**: `warning` (5-10 min) or `critical` (>10 min)
- **Threshold**: 300 seconds (5 minutes) default
- **Trigger**: Aircraft not seen in current data feed for threshold duration
- **Message**: "Aircraft silent for X minutes"

### 2. Altitude Zero Alert
- **Type**: `altitude_zero`
- **Severity**: `critical`
- **Threshold**: ≤100 meters
- **Trigger**: Altitude drops to threshold or below
- **Message**: "Aircraft altitude dropped to X m (near ground/zero)"

### 3. Speed Zero Alert
- **Type**: `speed_zero`
- **Severity**: `critical`
- **Threshold**: ≤5 m/s
- **Trigger**: Speed drops to threshold or below
- **Message**: "Aircraft speed dropped to X m/s (stationary/stall)"

### 4. Rapid Descent Alert
- **Type**: `rapid_descent`
- **Severity**: `warning`
- **Threshold**: >500m drop between updates
- **Trigger**: Altitude decreases by more than 500m
- **Message**: "Rapid descent detected: Xm → Ym"

## Configuration

Alert thresholds can be configured in `project/src/alerts.py`:

```python
DEFAULT_SILENCE_THRESHOLD = 300  # 5 minutes in seconds
DEFAULT_ALTITUDE_ZERO_THRESHOLD = 100  # meters
DEFAULT_SPEED_ZERO_THRESHOLD = 5  # m/s
```

## Architecture

### Components

1. **AircraftStateTracker** (`project/src/alerts.py`)
   - Tracks aircraft state over time
   - Stores history in JSON file (`data/aircraft_history.json`)
   - Detects alert conditions
   - Manages alert storage

2. **Flask Integration** (`project/app.py`)
   - Updates tracker on each aircraft data fetch
   - Checks for silence alerts when loading aircraft list
   - Provides API endpoints for alert queries

3. **UI Integration**
   - **Aircraft List** (`project/templates/aircraft_list.html`)
     - Shows alert badges (Normal/Warning/Critical)
     - Highlights rows with alerts
     - Displays alert modals with details
     - Shows missing aircraft with time since last contact
   
   - **Map Viewer** (`project/templates/map_viewer.html`)
     - Displays active alerts banner
     - Auto-refreshes alerts every 30 seconds
     - Shows alert details

## API Endpoints

### Get Aircraft Alerts
```
GET /api/alerts/<icao>
```
Returns alerts for a specific aircraft.

**Response:**
```json
{
  "icao": "ABC123",
  "status": {
    "last_seen": "2024-01-15T10:30:00",
    "time_since_last_contact": 300,
    "is_missing": true
  },
  "alerts": [
    {
      "alert_type": "silence",
      "severity": "critical",
      "message": "Aircraft silent for 5 minutes",
      "timestamp": "2024-01-15T10:35:00"
    }
  ],
  "alert_count": 1,
  "has_critical": true,
  "has_warning": false
}
```

### Get All Alerts
```
GET /api/alerts
```
Returns all active alerts across all aircraft.

**Response:**
```json
{
  "total_alerts": 5,
  "aircraft_count": 3,
  "alerts_by_aircraft": {
    "ABC123": [...],
    "DEF456": [...]
  },
  "all_alerts": [...]
}
```

### Get Aircraft Info (with alerts)
```
GET /api/aircraft/<icao>
```
Returns current aircraft state including alert status.

## Usage Examples

### Checking for Silent Aircraft

When loading the aircraft list:
1. System tracks all visible aircraft
2. Compares with historical data
3. Identifies aircraft that were previously tracked but are now missing
4. Calculates time since last contact
5. Triggers silence alerts if threshold exceeded

### Monitoring Altitude/Speed Drops

On each aircraft state update:
1. System stores previous state
2. Compares current vs. previous altitude/speed
3. Triggers alerts if dangerous conditions detected
4. Stores alert with timestamp and metadata

## Data Storage

Aircraft history is stored in:
```
data/aircraft_history.json
```

Format:
```json
{
  "ABC123": {
    "last_seen": "2024-01-15T10:30:00",
    "last_state": {
      "lat": 12.3456,
      "lon": 77.8901,
      "altitude": 10000,
      "speed": 250
    },
    "first_seen": "2024-01-15T09:00:00",
    "last_altitude": 10000,
    "last_speed": 250
  }
}
```

## Real-time Monitoring

The system provides:
- **Automatic tracking** - All aircraft are tracked automatically
- **Persistent storage** - History survives server restarts
- **Real-time alerts** - Alerts are generated immediately
- **Auto-refresh** - UI updates alerts every 30 seconds

## Alert Priority

Alerts are prioritized by severity:
1. **Critical** - Immediate attention required (missing aircraft, zero altitude/speed)
2. **Warning** - Needs monitoring (rapid descent, approaching thresholds)

## Visual Indicators

### Aircraft List
- 🟢 **Green badge** - Normal status
- 🟡 **Yellow badge** - Warning alert
- 🔴 **Red badge** - Critical alert
- **Highlighted rows** - Aircraft with alerts
- **Missing indicator** - Shows time since last contact

### Map Viewer
- **Alert banner** - Shows active alerts at top of page
- **Auto-refresh** - Updates every 30 seconds
- **Color coding** - Red for critical, yellow for warnings

## Future Enhancements

Potential improvements:
- Configurable thresholds per aircraft type
- Alert notification system (email/SMS)
- Alert history dashboard
- Machine learning for pattern detection
- Integration with ATC systems
- Multi-region alert monitoring

