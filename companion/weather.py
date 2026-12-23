"""Optional current weather. Only a user-selected city is sent to Open-Meteo."""
import json
import math
import threading
import time
from urllib.parse import urlencode
from urllib.request import urlopen

class Weather:
    def __init__(self):
        self.lock = threading.Lock()
        self.cached = None

    @staticmethod
    def fetch(url, params):
        with urlopen(url + "?" + urlencode(params), timeout=6) as response:
            if response.status != 200:
                raise ValueError("Weather unavailable")
            return json.loads(response.read(65537))

    def current(self, city):
        if not isinstance(city, str) or not 2 <= len(city.strip()) <= 64 or any(ord(c)<32 for c in city):
            raise KeyError("Invalid weather city")
        city = city.strip()
        with self.lock:
            if self.cached and self.cached[0] == city and time.monotonic()-self.cached[1] < 900:
                return self.cached[2]
            places = self.fetch("https://geocoding-api.open-meteo.com/v1/search",{
                "name":city,"count":1,"language":"en","format":"json"})
            place = places["results"][0]
            lat, lon = float(place["latitude"]), float(place["longitude"])
            if not -90 <= lat <= 90 or not -180 <= lon <= 180:
                raise ValueError("Invalid coordinates")
            doc=self.fetch("https://api.open-meteo.com/v1/forecast",{
                "latitude":round(lat,2),"longitude":round(lon,2),
                "current":"temperature_2m,weather_code,is_day","temperature_unit":"fahrenheit"})
            current=doc["current"]
            code, temp, day = int(current["weather_code"]),float(current["temperature_2m"]),int(current["is_day"])
            if not math.isfinite(temp) or not -150 <= temp <= 160 or not 0 <= code <= 99 or day not in (0,1):
                raise ValueError("Invalid weather")
            storm = code in (95,96,99)
            rainy = code in (51,53,55,56,57,61,63,65,66,67,80,81,82)
            snowy = code in (71,73,75,77,85,86)
            condition = "Storm" if storm else "Rain" if rainy else "Snow" if snowy else "Fog" if code in (45,48) else "Cloudy" if code in (1,2,3) else "Clear"
            backdrop = 12 if storm else (7 if day else 8) if rainy else (9 if day else 10) if snowy else 11 if code in (45,48) else 14 if code in (1,2,3) else 1 if day else 0
            result={"place":str(place["name"])[:64]+", "+str(place.get("country_code",""))[:2],
                    "temp_f":round(temp),"condition":condition,"background":backdrop}
            self.cached=(city,time.monotonic(),result)
            return result
