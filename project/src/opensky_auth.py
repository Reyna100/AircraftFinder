import requests
import json
from pathlib import Path

def get_opensky_token(config_path=None):
    if config_path is None:
        # Default path relative to this file
        config_path = Path(__file__).parent.parent / "config" / "opensky_api.json"
    
    cfg = json.load(open(config_path))
    
    url = "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token"
    
    data = {
        "grant_type": "client_credentials",
        "client_id": cfg["client_id"],
        "client_secret": cfg["client_secret"]
    }

    headers = {
        "Content-Type": "application/x-www-form-urlencoded"
    }

    resp = requests.post(url, data=data, headers=headers)

    # print("Status:", resp.status_code)  # Commented out for production
    # print("Response:", resp.text)  # Commented out for production

    if resp.status_code != 200:
        raise Exception("Failed to get OAuth2 token")

    return resp.json()["access_token"]
