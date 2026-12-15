# WeatherWise

![CI](https://github.com/soh4mpawar/weatherwise/actions/workflows/ci.yml/badge.svg)

A full-stack Django weather dashboard for checking current conditions, 5-day temperature trends, 24-hour precipitation estimates, and interactive city maps, with user accounts for saving favorite locations and display preferences.

## Screenshots

### Landing Page
![WeatherWise Landing Page](docs/screenshots/landing.png)

### Live Weather Dashboard
![WeatherWise Dashboard Overview](docs/screenshots/dashboard-hero.png)

### 5-Day Temperature Forecast & Conditions
![WeatherWise Forecast Chart and Conditions](docs/screenshots/dashboard-charts.png)

### Precipitation, Saved Locations & Interactive Map
![WeatherWise Precipitation and Map](docs/screenshots/dashboard-map.png)

### Multi-City Comparison
![WeatherWise City Comparison](docs/screenshots/compare.png)

### Profile & Preferences
![WeatherWise Profile Settings](docs/screenshots/profile.png)

## Features

- **Live Weather Overview**: Displays current temperature, "feels like" temperature, condition summary, humidity, wind speed, visibility, atmospheric pressure, and cloud cover.
- **5-Day Temperature Chart**: Plots daily High, Average, and Low temperatures using Chart.js, supporting both Celsius (`metric`) and Fahrenheit (`imperial`).
- **24-Hour Precipitation Breakdown**: Visualizes upcoming 3-hour forecast buckets along with total rainfall/snowfall, peak chance, and peak intensity.
- **Wind Compass & Map**: Includes a directional wind dial and a Leaflet map centered on the searched city coordinates (with optional OpenWeatherMap cloud tile overlay when an API key is configured).
- **API Fallback & Caching**: Uses OpenWeatherMap when `OPENWEATHER_API_KEY` is configured and automatically falls back to Open-Meteo geocoding and forecast APIs when no key is set or a request fails, with Django cache support.
- **User Accounts & Favorites**: Supports registration, login/logout, password changes, per-user settings (`default_city`, `units`, `show_mood_suggestions`), and saving/removing favorite cities.
- **Admin Integration**: Customizes Django Admin (`weather/admin.py`) with inline `UserProfile` and `FavoriteLocation` management on the `User` admin page.
- **City comparison**: Compare current temperature, humidity, wind and US AQI for two to four cities at `/compare/`; signed-in users can start with saved favorites.
- **Air quality and UV**: Displays Open-Meteo air quality measurements alongside weather conditions.

## Tech Stack

- **Backend**: Python 3.12+, Django, Requests
- **Database**: SQLite (`db.sqlite3`, created locally on migrate)
- **Frontend**: Django Templates, Bootstrap 5, Font Awesome 6, Chart.js 4, Leaflet 1.9
- **Weather APIs**: OpenWeatherMap (primary when configured) & Open-Meteo (fallback)

## Project Structure

```text
weatherwise/
├── .gitignore
├── README.md
├── docs/
│   └── screenshots/
└── weatherwise/
    ├── .env.example
    ├── .vscode/
    │   └── tasks.json
    ├── manage.py
    ├── static/
    │   └── weather/
    │       └── js/
    │           └── dashboard.js
    ├── templates/
    │   └── weather/
    │       ├── base.html
    │       ├── dashboard.html
    │       ├── home.html
    │       ├── login.html
    │       ├── password_change.html
    │       ├── profile.html
    │       └── register.html
    ├── weather/
    │   ├── migrations/
    │   ├── admin.py
    │   ├── apps.py
    │   ├── forms.py
    │   ├── models.py
    │   ├── tests.py
    │   ├── urls.py
    │   ├── views.py
    │   └── weather_api.py
    └── weatherwise/
        ├── asgi.py
        ├── settings.py
        ├── urls.py
        └── wsgi.py
```

## Setup & Local Run

1. **Clone the repository**

   ```bash
   git clone https://github.com/soh4mpawar/weatherwise.git
   cd weatherwise
   ```

2. **Create and activate a virtual environment**

   Windows (PowerShell):
   ```powershell
   python -m venv weatherwise\.venv
   .\weatherwise\.venv\Scripts\Activate.ps1
   ```

   macOS / Linux:
   ```bash
   python3 -m venv weatherwise/.venv
   source weatherwise/.venv/bin/activate
   ```

3. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables (optional for Open-Meteo fallback)**

   Create `weatherwise/.env` based on `weatherwise/.env.example`:

   ```env
   DJANGO_SECRET_KEY=your-secret-key-here
   OPENWEATHER_API_KEY=your-openweather-api-key-here
   ```

   If `OPENWEATHER_API_KEY` is omitted, the dashboard automatically uses Open-Meteo for geocoding, current weather, and forecasts.

5. **Run database migrations and start the server**

   ```bash
   cd weatherwise
   python manage.py migrate
   python manage.py runserver
   ```

   Open `http://127.0.0.1:8000/` in your browser.

6. **Create an admin account (optional)**

   ```bash
   python manage.py createsuperuser
   ```

   Then visit `http://127.0.0.1:8000/admin/`.

## Routes

| Route | Access | Description |
| --- | --- | --- |
| `/` | Public | Landing page with feature overview and quick entry |
| `/dashboard/` | Public / Auth | Weather dashboard (`?city=<name>` supported) |
| `/compare/` | Public / Auth | Compare cities (`?cities=London,Tokyo,Delhi`) |
| `/register/` | Public | Create a new user account |
| `/login/` | Public | Sign in to an existing account |
| `/logout/` | Auth | Sign out and redirect to home |
| `/profile/` | Auth | Update default city, units, and mood suggestions |
| `/profile/password/` | Auth | Change account password |
| `/add-favorite/` | Auth (POST) | Save a city to favorites |
| `/remove-favorite/<id>/` | Auth (POST) | Remove a saved city |
| `/weather-data/` | Public | JSON endpoint returning current and forecast data |
| `/admin/` | Staff | Django admin panel |

## Data Models

## Architecture, testing and deployment

OpenWeatherMap is the primary provider when a key is configured. Open-Meteo supplies a fallback forecast and air quality. Geocoding, weather responses, the shared fallback payload, and air quality use Django's cache with separate TTLs. The default local-memory cache is per process; configure a shared Django cache for multi-worker deployments. The comparison view fetches cities concurrently.

From `weatherwise/`, run `python manage.py check` and `python manage.py test`. Tests mock provider requests and do not require API keys or network access. GitHub Actions runs these checks on pushes and pull requests.

For deployment, set a unique `DJANGO_SECRET_KEY`, `DEBUG=false`, comma-separated `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`, and optionally `DATABASE_URL` and `OPENWEATHER_API_KEY`. SQLite is used when `DATABASE_URL` is absent. Set `STATIC_ROOT` to change the collected static directory. Run `python manage.py migrate` before serving traffic. WhiteNoise serves collected static files. Build with `docker build -t weatherwise .` and run with environment variables supplied to the container; the image collects static assets and starts Gunicorn. Use persistent storage or PostgreSQL for production data.

- **`UserProfile`**: One-to-one with Django `User`, storing `default_city` (default `'London'`), `units` (`'metric'` or `'imperial'`), and `show_mood_suggestions` (boolean). Automatically created via `post_save` signal on user creation.
- **`FavoriteLocation`**: Foreign key to `User`, storing `city_name`, `lat`, and `lon`, with a `unique_together` constraint on `(user, city_name)`.

## Author

- **Soham Pawar** — [sohampawar020505@gmail.com](mailto:sohampawar020505@gmail.com)

## License

For educational and personal use.
