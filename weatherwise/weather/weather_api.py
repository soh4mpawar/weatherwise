import os
import requests
from django.core.cache import cache

API_KEY = os.getenv('OPENWEATHER_API_KEY')
BASE_URL = 'https://api.openweathermap.org/data/2.5'
GEO_URL = 'http://api.openweathermap.org/geo/1.0/direct'
OPEN_METEO_GEO_URL = 'https://geocoding-api.open-meteo.com/v1/search'
OPEN_METEO_FORECAST_URL = 'https://api.open-meteo.com/v1/forecast'


def _weather_code_to_text(code):
    mapping = {
        0: ('Clear', 'clear sky'),
        1: ('Clouds', 'mainly clear'),
        2: ('Clouds', 'partly cloudy'),
        3: ('Clouds', 'overcast'),
        45: ('Fog', 'fog'),
        48: ('Fog', 'depositing rime fog'),
        51: ('Drizzle', 'light drizzle'),
        53: ('Drizzle', 'moderate drizzle'),
        55: ('Drizzle', 'dense drizzle'),
        61: ('Rain', 'slight rain'),
        63: ('Rain', 'moderate rain'),
        65: ('Rain', 'heavy rain'),
        66: ('Rain', 'freezing rain'),
        67: ('Rain', 'heavy freezing rain'),
        71: ('Snow', 'slight snow fall'),
        73: ('Snow', 'moderate snow fall'),
        75: ('Snow', 'heavy snow fall'),
        77: ('Snow', 'snow grains'),
        80: ('Rain', 'rain showers'),
        81: ('Rain', 'moderate rain showers'),
        82: ('Rain', 'violent rain showers'),
        85: ('Snow', 'snow showers'),
        86: ('Snow', 'heavy snow showers'),
        95: ('Thunderstorm', 'thunderstorm'),
        96: ('Thunderstorm', 'thunderstorm with hail'),
        99: ('Thunderstorm', 'severe thunderstorm with hail'),
    }
    return mapping.get(int(code), ('Weather', 'unknown conditions'))


def _weather_code_to_icon(code):
    code = int(code)
    if code == 0:
        return '01d'
    if code in (1,):
        return '02d'
    if code in (2, 3):
        return '03d'
    if code in (45, 48):
        return '50d'
    if code in (51, 53, 55, 61, 63, 65, 66, 67, 80, 81, 82):
        return '10d'
    if code in (71, 73, 75, 77, 85, 86):
        return '13d'
    if code in (95, 96, 99):
        return '11d'
    return '04d'


def _get_coordinates_open_meteo(city_name):
    try:
        resp = requests.get(
            OPEN_METEO_GEO_URL,
            params={'name': city_name, 'count': 1, 'language': 'en', 'format': 'json'},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        results = data.get('results') or []
        if results:
            return (results[0]['latitude'], results[0]['longitude'])
    except Exception:
        return None
    return None


def _open_meteo_payload(city_name, units='metric'):
    coord = get_coordinates(city_name)
    if not coord:
        return None

    lat, lon = coord
    params = {
        'latitude': lat,
        'longitude': lon,
        'timezone': 'auto',
        'current': (
            'temperature_2m,apparent_temperature,relative_humidity_2m,'
            'surface_pressure,wind_speed_10m,wind_direction_10m,cloud_cover,visibility,weather_code'
        ),
        'hourly': 'temperature_2m,weather_code',
        'forecast_days': 6,
    }
    if units == 'imperial':
        params['temperature_unit'] = 'fahrenheit'
        params['wind_speed_unit'] = 'mph'

    try:
        resp = requests.get(OPEN_METEO_FORECAST_URL, params=params, timeout=15)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


def _build_current_from_open_meteo(payload):
    current = payload.get('current') or {}
    weather_code = current.get('weather_code', 0)
    weather_main, weather_desc = _weather_code_to_text(weather_code)

    return {
        'main': {
            'temp': current.get('temperature_2m'),
            'feels_like': current.get('apparent_temperature'),
            'humidity': current.get('relative_humidity_2m'),
            'pressure': current.get('surface_pressure'),
        },
        'wind': {
            'speed': current.get('wind_speed_10m'),
            'deg': current.get('wind_direction_10m'),
        },
        'clouds': {
            'all': current.get('cloud_cover'),
        },
        'visibility': current.get('visibility'),
        'coord': {
            'lat': payload.get('latitude'),
            'lon': payload.get('longitude'),
        },
        'timezone': payload.get('utc_offset_seconds'),
        'timezone_name': payload.get('timezone'),
        'weather': [
            {
                'main': weather_main,
                'description': weather_desc,
                'icon': _weather_code_to_icon(weather_code),
            }
        ],
    }


def _build_forecast_from_open_meteo(payload):
    hourly = payload.get('hourly') or {}
    times = hourly.get('time') or []
    temps = hourly.get('temperature_2m') or []
    codes = hourly.get('weather_code') or []

    if not times or not temps:
        return None

    entries = []
    max_entries = min(len(times), len(temps), len(codes), 40)
    for i in range(0, max_entries, 3):
        weather_main, weather_desc = _weather_code_to_text(codes[i])
        entries.append(
            {
                'dt_txt': times[i].replace('T', ' ') + ':00',
                'main': {'temp': temps[i]},
                'weather': [
                    {
                        'main': weather_main,
                        'description': weather_desc,
                        'icon': _weather_code_to_icon(codes[i]),
                    }
                ],
            }
        )

    return {
        'list': entries,
        'city': {
            'name': payload.get('timezone'),
            'timezone': payload.get('utc_offset_seconds'),
            'timezone_name': payload.get('timezone'),
            'coord': {
                'lat': payload.get('latitude'),
                'lon': payload.get('longitude'),
            },
        },
    }

def get_coordinates(city_name):
    """Get latitude and longitude for a city name."""
    cache_key = f'geo_{city_name.lower()}'
    cached = cache.get(cache_key)
    if cached:
        return cached

    # Prefer OpenWeather geocoding when API key exists.
    if API_KEY:
        try:
            resp = requests.get(
                GEO_URL,
                params={'q': city_name, 'limit': 1, 'appid': API_KEY},
                timeout=10,
            )
            resp.raise_for_status()
            data = resp.json()
            if data:
                coord = (data[0]['lat'], data[0]['lon'])
                cache.set(cache_key, coord, 86400)
                return coord
        except Exception:
            pass

    # Fallback geocoding provider.
    coord = _get_coordinates_open_meteo(city_name)
    if coord:
        cache.set(cache_key, coord, 86400)
        return coord

    return None

def get_current_weather(city_name, units='metric'):
    """Fetch current weather data."""
    cache_key = f'current_{city_name.lower()}_{units}'
    cached = cache.get(cache_key)
    if cached:
        return cached
    coord = get_coordinates(city_name)
    if not coord:
        return None
    lat, lon = coord

    if API_KEY:
        url = f"{BASE_URL}/weather"
        params = {'lat': lat, 'lon': lon, 'appid': API_KEY, 'units': units}
        try:
            resp = requests.get(url, params=params, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            cache.set(cache_key, data, 600)
            return data
        except Exception:
            pass

    # Fallback to Open-Meteo if OpenWeather is unavailable/fails.
    payload = _open_meteo_payload(city_name, units)
    if payload:
        data = _build_current_from_open_meteo(payload)
        cache.set(cache_key, data, 600)
        return data

    return None

def get_forecast(city_name, units='metric'):
    """Fetch 5-day forecast (3-hour intervals)."""
    cache_key = f'forecast_{city_name.lower()}_{units}'
    cached = cache.get(cache_key)
    if cached:
        return cached
    coord = get_coordinates(city_name)
    if not coord:
        return None
    lat, lon = coord

    if API_KEY:
        url = f"{BASE_URL}/forecast"
        params = {'lat': lat, 'lon': lon, 'appid': API_KEY, 'units': units}
        try:
            resp = requests.get(url, params=params, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            cache.set(cache_key, data, 3600)
            return data
        except Exception:
            pass

    # Fallback to Open-Meteo and normalize to OpenWeather-like schema.
    payload = _open_meteo_payload(city_name, units)
    if payload:
        data = _build_forecast_from_open_meteo(payload)
        if data:
            cache.set(cache_key, data, 3600)
            return data

    return None