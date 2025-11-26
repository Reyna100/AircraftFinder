# Dependencies Analysis

This document explains all dependencies in the Aircraft Finder project.

## Direct Dependencies (Imported in Code)

### 1. **Flask** (`project/app.py`)
- **Version**: 3.1.2
- **Purpose**: Web framework for the Flask application
- **Files Used**: `project/app.py`
- **Flask Dependencies** (auto-installed):
  - `Werkzeug` - WSGI utilities
  - `Jinja2` - Template engine
  - `MarkupSafe` - Safe string handling
  - `itsdangerous` - Secure data serialization
  - `click` - CLI framework
  - `blinker` - Signal support

### 2. **numpy** (Multiple files)
- **Version**: 2.3.5
- **Purpose**: Numerical computing and array operations
- **Files Used**:
  - `project/src/ekf.py` - Array operations for EKF
  - `project/src/fusion.py` - Grid computations
  - `project/src/watermask.py` - Mask array operations
  - `project/visualize_and_generate_map.py` - Array processing
  - `project/tools/export_land_mask.py` - Grid generation

### 3. **pyproj** (`project/src/ekf.py`)
- **Version**: 3.7.2
- **Purpose**: Coordinate Reference System (CRS) transformations
- **Usage**: Converting lat/lon to local Cartesian coordinates for EKF calculations

### 4. **shapely** (`project/src/fusion.py`, `project/visualize_and_generate_map.py`)
- **Version**: 2.1.2
- **Purpose**: Geometric operations (polygons, points, convex hulls)
- **Usage**: Creating search area polygons from probability distributions

### 5. **folium** (`project/visualize_and_generate_map.py`, `project/app.py`)
- **Version**: 0.20.0
- **Purpose**: Interactive map generation using Leaflet.js
- **Usage**: Creating interactive HTML maps with heatmaps, trajectories, and markers

### 6. **branca** (`project/visualize_and_generate_map.py`)
- **Version**: 0.8.2
- **Purpose**: Colormap utilities for folium
- **Usage**: Color scales for probability heatmaps

### 7. **requests** (Multiple files)
- **Version**: 2.32.5
- **Purpose**: HTTP client library
- **Files Used**:
  - `project/src/ingest.py` - OpenSky Network API calls
  - `project/src/opensky_auth.py` - OAuth token requests
  - `project/src/weather.py` - NOAA METAR data fetching
- **Dependencies**:
  - `urllib3` - HTTP client
  - `certifi` - SSL certificates
  - `charset-normalizer` - Character encoding detection
  - `idna` - Internationalized Domain Names

### 8. **global-land-mask** (`project/tools/export_land_mask.py`)
- **Status**: Optional
- **Purpose**: Generate land/water mask for the globe
- **Usage**: Utility script to create the mask file (not needed if mask already exists)

## Transitive Dependencies (Auto-installed)

### Image & Plotting (folium dependencies)
- `Pillow` (12.0.0) - Image processing
- `matplotlib` (3.10.7) - Plotting library
- `contourpy`, `cycler`, `kiwisolver`, `fonttools`, `pyparsing`, `packaging` - Matplotlib dependencies

### Utilities
- `python-dateutil` (2.9.0.post0) - Date/time parsing
- `six` (1.17.0) - Python 2/3 compatibility
- `colorama` (0.4.6) - Terminal colors
- `xyzservices` (2025.11.0) - Map tile providers for folium

## Standard Library (NOT in requirements.txt)

These are built-in Python modules:
- `os`, `sys` - System operations
- `uuid` - Unique ID generation
- `datetime` - Date/time handling
- `pathlib` - Path operations
- `json` - JSON parsing
- `math` - Mathematical functions

## Installation

### Full Installation
```bash
pip install -r requirements.txt
```

### Minimal Installation (Core Only)
For a minimal installation, you can install only direct dependencies:
```bash
pip install Flask==3.1.2 numpy==2.3.5 pyproj==3.7.2 shapely==2.1.2 folium==0.20.0 branca==0.8.2 requests==2.32.5
```

### Optional Tool
If you need to regenerate the land/water mask:
```bash
pip install global-land-mask
```

## Version Compatibility

All versions specified are:
- ✅ Tested and working together
- ✅ Compatible with Python 3.8+
- ✅ Latest stable versions as of installation date

## Notes

- The `requirements.txt` includes transitive dependencies for completeness
- All packages are pinned to specific versions for reproducibility
- The application will work with the exact versions specified
- For production, consider using version ranges instead of exact pins

