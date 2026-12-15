import copy
import json
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login, authenticate
from django.contrib import messages
from django.http import JsonResponse
from .forms import UserRegisterForm, UserProfileForm
from .models import FavoriteLocation, UserProfile
from .weather_api import get_current_weather, get_forecast, get_coordinates
from django.core.cache import cache


def round_temperature(value):
    if value is None:
        return None
    value = float(value)
    if value >= 0:
        return int(value + 0.5)
    return int(value - 0.5)


def normalize_weather_data(weather_data):
    if not weather_data:
        return weather_data

    normalized = copy.deepcopy(weather_data)
    main = normalized.get('main')
    if isinstance(main, dict):
        if 'temp' in main:
            main['temp'] = round_temperature(main['temp'])
        if 'feels_like' in main:
            main['feels_like'] = round_temperature(main['feels_like'])

    forecast_list = normalized.get('list')
    if isinstance(forecast_list, list):
        for item in forecast_list:
            item_main = item.get('main') if isinstance(item, dict) else None
            if isinstance(item_main, dict) and 'temp' in item_main:
                item_main['temp'] = round_temperature(item_main['temp'])

    return normalized


def build_forecast_summary(forecast_data):
    if not forecast_data or not isinstance(forecast_data.get('list'), list):
        return None

    temps = []
    descriptions = {}
    for item in forecast_data['list']:
        item_main = item.get('main') if isinstance(item, dict) else None
        if isinstance(item_main, dict) and item_main.get('temp') is not None:
            temps.append(item_main['temp'])

        weather_list = item.get('weather') if isinstance(item, dict) else None
        if isinstance(weather_list, list) and weather_list:
            main_condition = weather_list[0].get('main', 'Unknown')
            descriptions[main_condition] = descriptions.get(main_condition, 0) + 1

    if not temps:
        return None

    top_condition = max(descriptions, key=descriptions.get) if descriptions else 'Unknown'
    return {
        'min_temp': min(temps),
        'max_temp': max(temps),
        'avg_temp': round(sum(temps) / len(temps)),
        'top_condition': top_condition,
    }

def home(request):
    """Landing page (guest mode enabled)."""
    return render(request, 'weather/home.html')

def register(request):
    if request.method == 'POST':
        form = UserRegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, 'Registration successful! Welcome.')
            return redirect('dashboard')
    else:
        form = UserRegisterForm()
    return render(request, 'weather/register.html', {'form': form})

@login_required
def profile(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        form = UserProfileForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, 'Settings updated.')
            return redirect('profile')
    else:
        form = UserProfileForm(instance=profile)

    account_details = {
        'username': request.user.username,
        'email': request.user.email or 'Not set',
        'is_staff': request.user.is_staff,
        'is_superuser': request.user.is_superuser,
        'date_joined': request.user.date_joined,
        'last_login': request.user.last_login,
    }

    return render(
        request,
        'weather/profile.html',
        {
            'form': form,
            'account_details': account_details,
        },
    )

@login_required
def add_favorite(request):
    if request.method == 'POST':
        city = request.POST.get('city_name')
        if city:
            coord = get_coordinates(city)
            lat, lon = coord if coord else (None, None)
            fav, created = FavoriteLocation.objects.get_or_create(
                user=request.user,
                city_name=city,
                defaults={'lat': lat, 'lon': lon}
            )
            if created:
                messages.success(request, f'{city} added to favorites.')
            else:
                messages.info(request, f'{city} already in favorites.')
    return redirect('dashboard')

@login_required
def remove_favorite(request, fav_id):
    fav = get_object_or_404(FavoriteLocation, id=fav_id, user=request.user)
    fav.delete()
    messages.success(request, f'{fav.city_name} removed.')
    return redirect('dashboard')

def dashboard(request):
    """Main dashboard - shows weather, charts, map, suggestions."""
    profile = None
    if request.user.is_authenticated:
        profile, _ = UserProfile.objects.get_or_create(user=request.user)

    city = request.GET.get('city')
    if not city:
        if profile is not None:
            city = profile.default_city
        else:
            city = 'London'   # default for guest

    units = 'metric'
    if profile is not None:
        units = profile.units

    temp_unit = 'C' if units == 'metric' else 'F'
    wind_speed_unit = 'm/s' if units == 'metric' else 'mph'

    # Fetch data
    current = normalize_weather_data(get_current_weather(city, units))
    forecast = normalize_weather_data(get_forecast(city, units))
    forecast_summary = build_forecast_summary(forecast)

    timezone_offset = None
    timezone_name = None
    if isinstance(current, dict):
        timezone_offset = current.get('timezone')
        timezone_name = current.get('timezone_name')

    forecast_city = (forecast or {}).get('city') if isinstance(forecast, dict) else None
    if isinstance(forecast_city, dict):
        if timezone_offset is None:
            timezone_offset = forecast_city.get('timezone')
        if timezone_name is None:
            timezone_name = forecast_city.get('timezone_name')

    context = {
        'city': city,
        'current': current,
        'forecast': forecast,
        'forecast_json': json.dumps(forecast or {}),
        'forecast_summary': forecast_summary,
        'units': units,
        'temp_unit': temp_unit,
        'wind_speed_unit': wind_speed_unit,
        'timezone_offset': timezone_offset,
        'timezone_name': timezone_name,
        'mood_suggestion': None,
    }

    # Mood suggestion based on weather condition
    if profile is not None and profile.show_mood_suggestions:
        condition = None
        if isinstance(current, dict):
            weather_list = current.get('weather')
            if isinstance(weather_list, list) and weather_list:
                raw_condition = weather_list[0].get('main')
                if raw_condition:
                    condition = str(raw_condition).lower()

        if not condition and forecast_summary:
            top_condition = forecast_summary.get('top_condition')
            if top_condition:
                condition = str(top_condition).lower()

        if condition and ('clear' in condition or 'sun' in condition):
            mood = "☀️ Sunny day! Perfect for outdoor activities. Don't forget sunscreen."
        elif condition and 'rain' in condition:
            mood = "🌧️ Rainy weather - grab a hot drink and enjoy a cozy day indoors."
        elif condition and 'cloud' in condition:
            mood = "☁️ Cloudy but calm. A good day for a walk or reading."
        elif condition and 'snow' in condition:
            mood = "❄️ Snowy! Time for some winter fun or hot chocolate."
        else:
            mood = "🌈 Mood suggestions are enabled. Search a city to get weather-based tips."

        context['mood_suggestion'] = mood

    # For favorite list (authenticated users)
    if request.user.is_authenticated:
        context['favorites'] = request.user.favorites.all()

    return render(request, 'weather/dashboard.html', context)

def weather_data_json(request):
    """API endpoint for AJAX calls – returns fresh weather data."""
    city = request.GET.get('city')
    units = request.GET.get('units', 'metric')
    if not city:
        return JsonResponse({'error': 'No city provided'}, status=400)
    current = get_current_weather(city, units)
    forecast = get_forecast(city, units)
    return JsonResponse({
        'current': current,
        'forecast': forecast,
    })