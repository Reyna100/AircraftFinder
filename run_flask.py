#!/usr/bin/env python
"""
Simple script to run the Flask application
"""
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

# Now import and run the app
from project.app import app

if __name__ == "__main__":
    print("=" * 60)
    print("Aircraft Finder - Crash Prediction System")
    print("=" * 60)
    print("\nStarting Flask application...")
    print("Access the application at: http://localhost:5000")
    print("\nPress Ctrl+C to stop the server")
    print("=" * 60 + "\n")
    
    app.run(debug=True, host='0.0.0.0', port=5000)


