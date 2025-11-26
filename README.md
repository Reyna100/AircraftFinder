# Aircraft Finder - Crash Prediction System

A web-based application for predicting aircraft crash locations using real-time flight data, Extended Kalman Filter (EKF) trajectory prediction, and probability fusion.

## Features

- 🌍 **Multi-Region Support**: View aircraft in India, Europe, USA, Middle East, and Southeast Asia
- ✈️ **Real-Time Data**: Live aircraft tracking via OpenSky Network API
- 🎯 **Crash Prediction**: Generate probability maps showing likely crash locations
- 🌦️ **Weather Integration**: Accounts for wind drift using METAR weather data
- 🗺️ **Interactive Maps**: Beautiful Folium-based maps with heatmaps, trajectories, and search areas
- 🔍 **Search Areas**: Automatic generation of confidence regions and search polygons

## Installation

1. **Activate your virtual environment** (if you have one):
   ```bash
   # On Windows
   venv\Scripts\activate

   # On Linux/Mac
   source venv/bin/activate
   ```

2. **Install dependencies** (if not already installed):
   ```bash
   pip install flask numpy folium shapely pyproj requests branca
   ```

## Running the Application

### Option 1: Using the run script (Recommended)
```bash
python run_flask.py
```

### Option 2: Direct Flask command
```bash
cd project
python app.py
```

### Option 3: Using Flask CLI
```bash
export FLASK_APP=project/app.py
flask run
```

Once running, open your browser and navigate to:
```
http://localhost:5000
```

## Usage

1. **Select a Region**: Choose from available regions (India, Europe, USA, etc.)
2. **Browse Aircraft**: View list of real-time aircraft in the selected region
3. **Generate Prediction**: Click "Predict" on any aircraft to generate a crash prediction map
4. **View Map**: Explore the interactive map showing:
   - Last known aircraft position
   - Predicted trajectory
   - Crash probability heatmap
   - Confidence ellipses
   - Search area polygons

## Project Structure

```
AircraftFinder/
├── project/
│   ├── app.py                 # Main Flask application
│   ├── templates/             # HTML templates
│   │   ├── base.html
│   │   ├── home.html
│   │   ├── aircraft_list.html
│   │   ├── map_viewer.html
│   │   └── error.html
│   ├── src/
│   │   ├── ingest.py          # OpenSky API integration
│   │   ├── ekf.py             # Extended Kalman Filter
│   │   ├── fusion.py          # Probability fusion
│   │   ├── weather.py         # METAR weather data
│   │   ├── watermask.py       # Land/water mask
│   │   └── opensky_auth.py    # OpenSky authentication
│   ├── config/
│   │   └── opensky_api.json   # API credentials
│   └── data/
│       └── land_water_mask.npy # Global land/water mask
├── static/
│   └── maps/                  # Generated maps stored here
└── run_flask.py               # Simple run script
```

## API Endpoints

- `GET /` - Homepage (region selection)
- `GET /region/<region_id>` - List aircraft in region
- `GET /predict/<icao>` - Generate crash prediction map
- `GET /map/<map_file>` - View generated map
- `GET /api/aircraft/<icao>` - Get aircraft current state (JSON)
- `GET /api/regions` - Get all regions (JSON)

## Configuration

Make sure your OpenSky API credentials are configured in:
```
project/config/opensky_api.json
```

Format:
```json
{
    "client_id": "your-client-id",
    "client_secret": "your-client-secret"
}
```

## Notes

- The system requires internet connection to fetch real-time aircraft data
- Map generation may take 10-30 seconds depending on system performance
- Generated maps are saved in `static/maps/` directory
- Weather data defaults to Chennai (VOMM) - can be customized in `app.py`

## Troubleshooting

**Import errors**: Make sure you're running from the project root directory or using `run_flask.py`

**No aircraft found**: Check your OpenSky API credentials and internet connection

**Map generation fails**: Ensure the `land_water_mask.npy` file exists in `project/data/`

## License

This project is for educational and research purposes.


