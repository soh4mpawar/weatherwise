import os
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from django.core.cache import cache

logger = logging.getLogger(__name__)
session = requests.Session()
retry = Retry(total=2, backoff_factor=0.3, status_forcelist=(429, 500, 502, 503, 504))
session.mount('https://', HTTPAdapter(max_retries=retry))
API_KEY = os.getenv('OPENWEATHER_API_KEY')
BASE_URL = 'https://api.openweathermap.org/data/2.5'
GEO_URL = 'https://api.openweathermap.org/geo/1.0/direct'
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
        resp = session.get(
            OPEN_METEO_GEO_URL,
            params={'name': city_name, 'count': 1, 'language': 'en', 'format': 'json'},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        results = data.get('results') or []
        if results:
            return (results[0]['latitude'], results[0]['longitude'])
    except (requests.RequestException, ValueError, KeyError, TypeError):
        logger.warning('Open-Meteo geocoding failed', exc_info=True)
        return None
    return None


def _open_meteo_payload(city_name, units='metric'):
    cache_key = f'meteo_payload_{city_name.lower()}_{units}'
    cached = cache.get(cache_key)
    if cached is not None:
        return cached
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
        'hourly': 'temperature_2m,weather_code,precipitation,precipitation_probability,relative_humidity_2m,wind_speed_10m',
        'daily': 'temperature_2m_max,temperature_2m_min',
        'wind_speed_unit': 'ms',
        'forecast_days': 6,
    }
    if units == 'imperial':
        params['temperature_unit'] = 'fahrenheit'
        params['wind_speed_unit'] = 'mph'

    try:
        resp = session.get(OPEN_METEO_FORECAST_URL, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        cache.set(cache_key, data, 600)
        return data
    except (requests.RequestException, ValueError, KeyError, TypeError):
        logger.warning('Open-Meteo forecast failed', exc_info=True)
        return None


def _build_current_from_open_meteo(payload):
    current = payload.get('current') or {}
    weather_code = current.get('weather_code', 0)
    weather_main, weather_desc = _weather_code_to_text(weather_code)
    daily = payload.get('daily') or {}

    return {
        'main': {
            'temp_max': (daily.get('temperature_2m_max') or [None])[0],
            'temp_min': (daily.get('temperature_2m_min') or [None])[0],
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
    current_time = (payload.get('current') or {}).get('time')
    start = next((i for i, value in enumerate(times) if not current_time or value >= current_time), 0)
    try:
        tz = ZoneInfo(payload.get('timezone') or 'UTC')
    except ZoneInfoNotFoundError:
        tz = timezone(timedelta(seconds=payload.get('utc_offset_seconds') or 0))
    def at(name, i, default=None):
        values = hourly.get(name) or []
        return values[i] if i < len(values) and values[i] is not None else default
    for i in range(start, min(len(times), len(temps), len(codes), start + 120), 3):
        weather_main, weather_desc = _weather_code_to_text(codes[i])
        timestamp = datetime.fromisoformat(times[i]).replace(tzinfo=tz)
        entries.append(
            {
                'dt': int(timestamp.timestamp()),
                'dt_txt': timestamp.strftime('%Y-%m-%d %H:%M:%S'),
                'pop': max(0, min(1, at('precipitation_probability', i, 0) / 100)),
                'rain': {'3h': sum(at('precipitation', j, 0) for j in range(i, min(i + 3, len(times))))},
                'main': {'temp': temps[i], 'humidity': at('relative_humidity_2m', i)},
                'wind': {'speed': at('wind_speed_10m', i)},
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
    if not isinstance(city_name, str) or not city_name.strip():
        return None
    city_name = city_name.strip()
    cache_key = f'geo_{city_name.lower()}'
    cached = cache.get(cache_key)
    if cached:
        return cached

    # Prefer OpenWeather geocoding when API key exists.
    if API_KEY:
        try:
            resp = session.get(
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
        except (requests.RequestException, ValueError, KeyError, TypeError):
            logger.warning('OpenWeather geocoding failed', exc_info=True)

    # Fallback geocoding provider.
    coord = _get_coordinates_open_meteo(city_name)
    if coord:
        cache.set(cache_key, coord, 86400)
        return coord

    return None

def get_current_weather(city_name, units='metric'):
    """Fetch current weather data."""
    if not isinstance(city_name, str) or not city_name.strip():
        return None
    cache_key = f'current_{city_name.lower()}_{units}'
    cached = cache.get(cache_key)
    if cached:
        return {**cached, 'cache_status': 'hit'}
    coord = get_coordinates(city_name)
    if not coord:
        return None
    lat, lon = coord

    if API_KEY:
        url = f"{BASE_URL}/weather"
        params = {'lat': lat, 'lon': lon, 'appid': API_KEY, 'units': units}
        try:
            resp = session.get(url, params=params, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            data.update(source='openweather', cache_status='fresh')
            cache.set(cache_key, data, 600)
            return data
        except (requests.RequestException, ValueError, KeyError, TypeError):
            logger.warning('OpenWeather current request failed', exc_info=True)

    # Fallback to Open-Meteo if OpenWeather is unavailable/fails.
    payload = _open_meteo_payload(city_name, units)
    if payload:
        data = _build_current_from_open_meteo(payload)
        data.update(source='open-meteo', cache_status='fresh')
        cache.set(cache_key, data, 600)
        return data

    return None

def get_forecast(city_name, units='metric'):
    """Fetch 5-day forecast (3-hour intervals)."""
    if not isinstance(city_name, str) or not city_name.strip():
        return None
    cache_key = f'forecast_{city_name.lower()}_{units}'
    cached = cache.get(cache_key)
    if cached:
        return {**cached, 'cache_status': 'hit'}
    coord = get_coordinates(city_name)
    if not coord:
        return None
    lat, lon = coord

    if API_KEY:
        url = f"{BASE_URL}/forecast"
        params = {'lat': lat, 'lon': lon, 'appid': API_KEY, 'units': units}
        try:
            resp = session.get(url, params=params, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            data.update(source='openweather', cache_status='fresh')
            cache.set(cache_key, data, 3600)
            return data
        except (requests.RequestException, ValueError, KeyError, TypeError):
            logger.warning('OpenWeather forecast request failed', exc_info=True)

    # Fallback to Open-Meteo and normalize to OpenWeather-like schema.
    payload = _open_meteo_payload(city_name, units)
    if payload:
        data = _build_forecast_from_open_meteo(payload)
        if data:
            data.update(source='open-meteo', cache_status='fresh')
            cache.set(cache_key, data, 3600)
            return data

    return None


def get_air_quality(lat, lon):
    if lat is None or lon is None:
        return None
    key = f'air_{lat}_{lon}'
    cached = cache.get(key)
    if cached is not None:
        return {**cached, 'cache_status': 'hit'}
    try:
        response = session.get('https://air-quality-api.open-meteo.com/v1/air-quality',
            params={'latitude': lat, 'longitude': lon, 'current': 'pm2_5,pm10,us_aqi,uv_index'}, timeout=10)
        response.raise_for_status()
        data = response.json().get('current') or {}
        data['cache_status'] = 'fresh'
        cache.set(key, data, 600)
        return data
    except (requests.RequestException, ValueError, KeyError, TypeError):
        logger.warning('Air quality request failed', exc_info=True)
        return None
