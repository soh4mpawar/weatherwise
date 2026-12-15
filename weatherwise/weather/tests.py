from datetime import datetime, timedelta
from unittest.mock import Mock, patch
from threading import Barrier

import requests
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.conf import settings
from django.urls import reverse

from . import weather_api
from .models import FavoriteLocation, UserProfile
from .views import round_temperature, normalize_weather_data, build_forecast_summary


def payload():
    times = [(datetime(2026, 1, 1) + timedelta(hours=i)).isoformat(timespec='minutes') for i in range(144)]
    return {'latitude': 51, 'longitude': 0, 'timezone': 'UTC', 'current': {'time': times[0], 'temperature_2m': 10},
            'daily': {'temperature_2m_max': [15], 'temperature_2m_min': [5]},
            'hourly': {'time': times, 'temperature_2m': [10] * 144, 'weather_code': [0] * 144,
                       'precipitation': [1] * 144, 'precipitation_probability': [50] * 144,
                       'relative_humidity_2m': [70] * 144, 'wind_speed_10m': [3] * 144}}


class WeatherTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_helpers(self):
        self.assertEqual([round_temperature(v) for v in (1.5, -1.5, None)], [2, -2, None])
        original = {'main': {'temp': 2.6}, 'list': [{'main': {'temp': 1.5}, 'weather': [{'main': 'Clear'}]}]}
        result = normalize_weather_data(original)
        self.assertEqual(result['main']['temp'], 3)
        self.assertEqual(original['main']['temp'], 2.6)
        self.assertEqual(build_forecast_summary(result)['top_condition'], 'Clear')
        self.assertIsNone(build_forecast_summary({}))

    def test_forecast_buckets(self):
        forecast = weather_api._build_forecast_from_open_meteo(payload())
        self.assertEqual(len(forecast['list']), 40)
        first = forecast['list'][0]
        self.assertEqual((first['pop'], first['rain']['3h'], first['main']['humidity'], first['wind']['speed']), (.5, 3, 70, 3))
        self.assertEqual(first['dt'], 1767225600)

    @patch('weather.weather_api.get_coordinates', return_value=(51, 0))
    @patch('weather.weather_api.session.get')
    @patch('weather.weather_api.API_KEY', None)
    def test_fallback_payload_shared_and_cached(self, get, coords):
        get.return_value.json.return_value = payload()
        current = weather_api.get_current_weather('London')
        forecast = weather_api.get_forecast('London')
        self.assertEqual(current['source'], 'open-meteo')
        self.assertEqual(len(forecast['list']), 40)
        self.assertEqual(weather_api.get_current_weather('London')['cache_status'], 'hit')
        self.assertEqual(get.call_count, 1)

    @patch('weather.weather_api.get_coordinates', return_value=(51, 0))
    @patch('weather.weather_api.session.get')
    @patch('weather.weather_api.API_KEY', 'key')
    def test_openweather_success_and_failure(self, get, coords):
        get.return_value.json.return_value = {'main': {'temp': 12}}
        self.assertEqual(weather_api.get_current_weather('London')['source'], 'openweather')
        cache.clear()
        failed = Mock(); failed.raise_for_status.side_effect = requests.HTTPError('unavailable')
        fallback = Mock(); fallback.json.return_value = payload()
        get.side_effect = [failed, fallback]
        with self.assertLogs('weather.weather_api', level='WARNING'):
            self.assertEqual(weather_api.get_current_weather('London')['source'], 'open-meteo')

    @patch('weather.weather_api.session.get')
    def test_air_cache(self, get):
        get.return_value.json.return_value = {'current': {'us_aqi': 42}}
        self.assertEqual(weather_api.get_air_quality(1, 2)['us_aqi'], 42)
        self.assertEqual(weather_api.get_air_quality(1, 2)['cache_status'], 'hit')
        self.assertEqual(get.call_count, 1)

    @patch('weather.weather_api.session.get')
    @patch('weather.weather_api.API_KEY', 'key')
    def test_geocoding_success_cache_and_blank(self, get):
        get.return_value.json.return_value = [{'lat': 1, 'lon': 2}]
        self.assertEqual(weather_api.get_coordinates('London'), (1, 2))
        self.assertEqual(weather_api.get_coordinates('london'), (1, 2))
        for city in ('', '   ', None):
            self.assertIsNone(weather_api.get_coordinates(city))
        self.assertEqual(get.call_count, 1)

    @patch('weather.weather_api.session.get')
    @patch('weather.weather_api.API_KEY', 'key')
    def test_geocoding_failure_fallback_and_unknown(self, get):
        bad = Mock(); bad.raise_for_status.side_effect = requests.HTTPError('failed')
        good = Mock(); good.json.return_value = {'results': [{'latitude': 3, 'longitude': 4}]}
        get.side_effect = [bad, good]
        with self.assertLogs('weather.weather_api', level='WARNING'):
            self.assertEqual(weather_api.get_coordinates('Paris'), (3, 4))
        self.assertEqual(weather_api.get_coordinates('paris'), (3, 4))
        self.assertEqual(get.call_count, 2)
        cache.clear()
        get.side_effect = None
        get.return_value.json.side_effect = [[], {'results': []}]
        self.assertIsNone(weather_api.get_coordinates('unknown'))

    @patch('weather.weather_api.get_coordinates', return_value=(1, 2))
    @patch('weather.weather_api.session.get')
    @patch('weather.weather_api.API_KEY', 'key')
    def test_forecast_primary_failover_units_and_total_failure(self, get, coords):
        get.return_value.json.return_value = {'list': [{'main': {'temp': 12}}]}
        self.assertEqual(weather_api.get_forecast('Paris', 'imperial')['source'], 'openweather')
        self.assertEqual(get.call_args.kwargs['params']['units'], 'imperial')
        cache.clear()
        bad = Mock(); bad.raise_for_status.side_effect = requests.HTTPError('failed')
        good = Mock(); good.json.return_value = payload()
        get.side_effect = [bad, good]
        with self.assertLogs('weather.weather_api', level='WARNING'):
            forecast = weather_api.get_forecast('Paris', 'imperial')
        self.assertEqual(forecast['source'], 'open-meteo')
        self.assertEqual(len(forecast['list']), 40)
        self.assertEqual(get.call_args.kwargs['params']['temperature_unit'], 'fahrenheit')
        self.assertEqual(get.call_args.kwargs['params']['wind_speed_unit'], 'mph')
        cache.clear(); get.side_effect = [bad, bad, bad, bad]
        with self.assertLogs('weather.weather_api', level='WARNING'):
            self.assertIsNone(weather_api.get_current_weather('Paris'))
            self.assertIsNone(weather_api.get_forecast('Paris'))
        self.assertIsNone(weather_api.get_current_weather(None))
        self.assertIsNone(weather_api.get_forecast(' '))

    @patch('weather.weather_api.get_coordinates', return_value=(1, 2))
    @patch('weather.weather_api.session.get')
    @patch('weather.weather_api.API_KEY', None)
    def test_metric_and_imperial_payloads_are_separate(self, get, coords):
        get.return_value.json.return_value = payload()
        weather_api.get_current_weather('Paris', 'metric')
        params = get.call_args.kwargs['params']
        self.assertEqual(params['wind_speed_unit'], 'ms')
        self.assertEqual(params['forecast_days'], 6)
        weather_api.get_forecast('Paris', 'metric')
        self.assertEqual(get.call_count, 1)
        weather_api.get_current_weather('Paris', 'imperial')
        self.assertEqual(get.call_args.kwargs['params']['temperature_unit'], 'fahrenheit')
        self.assertEqual(get.call_count, 2)

    @patch('weather.weather_api.session.get')
    def test_air_invalid_and_failure(self, get):
        self.assertIsNone(weather_api.get_air_quality(None, 1))
        self.assertIsNone(weather_api.get_air_quality(1, None))
        get.assert_not_called()
        get.side_effect = requests.ConnectionError('offline')
        with self.assertLogs('weather.weather_api', level='WARNING'):
            self.assertIsNone(weather_api.get_air_quality(1, 2))

    def test_forecast_timestamp_and_precipitation_bounds(self):
        data = payload()
        data['hourly']['precipitation_probability'][0] = 150
        entries = weather_api._build_forecast_from_open_meteo(data)['list']
        self.assertEqual(entries[0]['dt_txt'], '2026-01-01 00:00:00')
        self.assertEqual(entries[0]['pop'], 1)
        self.assertEqual(entries[-1]['dt'] - entries[0]['dt'], 39 * 3 * 3600)
        self.assertIsNone(weather_api._build_forecast_from_open_meteo({}))


@override_settings(STATIC_ROOT=settings.BASE_DIR / 'static')
class ViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('soham', email='soham@example.org', password='test-password-123')

    @patch('weather.views.get_air_quality', return_value=None)
    @patch('weather.views.get_forecast', return_value=None)
    @patch('weather.views.get_current_weather', return_value=None)
    def test_dashboard_and_json(self, current, forecast, air):
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)
        self.assertEqual(self.client.get(reverse('weather_data_json')).status_code, 400)
        self.assertEqual(self.client.get(reverse('weather_data_json'), {'city': 'London'}).status_code, 200)

    def test_register_and_profile(self):
        response = self.client.post(reverse('register'), {'username': 'newuser', 'email': 'new@example.org', 'password1': 'strong-password-829', 'password2': 'strong-password-829'})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(UserProfile.objects.filter(user__username='newuser').exists())
        response = self.client.post(reverse('profile'), {'default_city': 'Tokyo', 'units': 'imperial'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(UserProfile.objects.get(user__username='newuser').default_city, 'Tokyo')

    @patch('weather.views.get_coordinates', return_value=(1, 2))
    def test_favorites_ownership(self, coordinates):
        self.client.force_login(self.user)
        self.client.post(reverse('add_favorite'), {'city_name': 'Delhi'})
        self.assertTrue(self.user.favorites.filter(city_name='Delhi').exists())
        other = User.objects.create_user('other')
        fav = FavoriteLocation.objects.create(user=other, city_name='Paris')
        self.assertEqual(self.client.post(reverse('remove_favorite', args=[fav.id])).status_code, 404)
        self.assertEqual(self.client.get(reverse('remove_favorite', args=[fav.id])).status_code, 405)
        self.assertTrue(FavoriteLocation.objects.filter(pk=fav.pk).exists())
        own = self.user.favorites.get(city_name='Delhi')
        self.assertEqual(self.client.post(reverse('remove_favorite', args=[own.id])).status_code, 302)
        self.assertFalse(FavoriteLocation.objects.filter(pk=own.pk).exists())

    @patch('weather.views.get_air_quality', return_value={'us_aqi': 33})
    @patch('weather.views.get_current_weather', return_value={'main': {'temp': 12, 'humidity': 50}, 'wind': {'speed': 3}, 'coord': {'lat': 1, 'lon': 2}})
    def test_compare(self, current, air):
        response = self.client.get(reverse('compare'), {'cities': 'London,Tokyo,Delhi'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Tokyo')
        self.assertEqual(current.call_count, 3)

    def test_home_and_account_pages(self):
        self.assertEqual(self.client.get(reverse('home')).status_code, 200)
        self.assertEqual(self.client.get(reverse('profile')).status_code, 302)
        self.assertEqual(self.client.get(reverse('add_favorite')).status_code, 302)
        response = self.client.post(reverse('login'), {'username': 'soham', 'password': 'test-password-123'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get(reverse('profile')).status_code, 200)
        response = self.client.post(reverse('password_change'), {'old_password': 'test-password-123', 'new_password1': 'new-strong-password-739', 'new_password2': 'new-strong-password-739'})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.get(pk=self.user.pk).check_password('new-strong-password-739'))
        self.assertEqual(self.client.post(reverse('logout')).status_code, 302)
        self.assertEqual(self.client.get(reverse('profile')).status_code, 302)

    @patch('weather.views.get_coordinates', return_value=(1, 2))
    def test_duplicate_favorite(self, coordinates):
        self.client.force_login(self.user)
        for _ in range(2):
            self.client.post(reverse('add_favorite'), {'city_name': 'Tokyo'})
        self.assertEqual(self.user.favorites.count(), 1)

    @patch('weather.views.get_air_quality', return_value=None)
    @patch('weather.views.get_forecast', return_value=None)
    @patch('weather.views.get_current_weather')
    def test_dashboard_preferences_and_map_key(self, current, forecast, air):
        current.return_value = {'main': {'temp': 20, 'feels_like': 20, 'temp_max': 22, 'temp_min': 10},
                                'weather': [{'main': 'Clear', 'description': 'clear', 'icon': '01d'}],
                                'coord': {'lat': 1, 'lon': 2}, 'wind': {'speed': 2}}
        with self.settings(OPENWEATHER_API_KEY=''):
            response = self.client.get(reverse('dashboard'))
            current.assert_called_with('London', 'metric')
            self.assertContains(response, 'server.arcgisonline.com')
            self.assertNotContains(response, 'clouds_new')
        with self.settings(OPENWEATHER_API_KEY='test-key'):
            response = self.client.get(reverse('dashboard'), {'city': 'Paris'})
            current.assert_called_with('Paris', 'metric')
            self.assertContains(response, 'clouds_new')
        self.user.profile.default_city = 'Delhi'
        self.user.profile.units = 'imperial'
        self.user.profile.show_mood_suggestions = True
        self.user.profile.save()
        self.client.force_login(self.user)
        response = self.client.get(reverse('dashboard'))
        current.assert_called_with('Delhi', 'imperial')
        self.assertIsNotNone(response.context['mood_suggestion'])
        self.user.profile.show_mood_suggestions = False
        self.user.profile.save()
        self.assertIsNone(self.client.get(reverse('dashboard')).context['mood_suggestion'])

    @patch('weather.views.get_air_quality', return_value=None)
    @patch('weather.views.get_current_weather', return_value=None)
    def test_compare_defaults_limits_and_profiles(self, current, air):
        response = self.client.get(reverse('compare'))
        self.assertEqual([r['city'] for r in response.context['rows']], ['London', 'Tokyo'])
        response = self.client.get(reverse('compare'), {'cities': 'London,london,Tokyo,Delhi,Paris,Rome'})
        self.assertEqual([r['city'] for r in response.context['rows']], ['London', 'Tokyo', 'Delhi', 'Paris'])
        self.assertTrue(self.client.get(reverse('compare'), {'cities': 'Paris'}).context['error'])
        self.client.force_login(self.user)
        FavoriteLocation.objects.create(user=self.user, city_name='Oslo')
        response = self.client.get(reverse('compare'))
        self.assertEqual([r['city'] for r in response.context['rows']], ['Oslo'])
        self.user.favorites.all().delete()
        self.assertEqual(len(self.client.get(reverse('compare')).context['rows']), 2)
        self.user.profile.delete()
        self.assertEqual(self.client.get(reverse('compare')).status_code, 200)
        self.assertTrue(UserProfile.objects.filter(user=self.user).exists())

    @patch('weather.views.get_air_quality', return_value=None)
    def test_compare_fetches_concurrently(self, air):
        barrier = Barrier(3, timeout=3)
        def fetch(city, units):
            barrier.wait()
            return None
        with patch('weather.views.get_current_weather', side_effect=fetch):
            self.assertEqual(self.client.get(reverse('compare'), {'cities': 'London,Tokyo,Delhi'}).status_code, 200)

    def test_admin_lists_and_details(self):
        admin = User.objects.create_superuser('admin', 'admin@example.org', 'strong-password-123')
        favorite = FavoriteLocation.objects.create(user=self.user, city_name='Paris')
        self.client.force_login(admin)
        for model, obj in [('auth_user', self.user), ('weather_userprofile', self.user.profile), ('weather_favoritelocation', favorite)]:
            for name, args in [('changelist', []), ('change', [obj.pk])]:
                with self.subTest(model=model, page=name):
                    self.assertEqual(self.client.get(reverse(f'admin:{model}_{name}', args=args)).status_code, 200)
