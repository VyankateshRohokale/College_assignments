import os
import sys

import requests

token = os.environ["WEATHER_API_TOKEN"]
resp = requests.get("https://api.weather.example.com/v1/current", params={"q": sys.argv[1]}, headers={"Authorization": f"Bearer {token}"}, timeout=10)
print(resp.json())
