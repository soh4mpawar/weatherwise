# WeatherWise (Django Weather Web App)

WeatherWise is a Django-based weather dashboard with:
- Current weather and forecast views
- User registration/login/logout
- User profile settings (default city, units, mood suggestions)
- Favorite locations
- Django admin support for Users, Profiles, and Favorites

## Tech Stack
- Python 3.13
- Django 6.0.4
- SQLite (default database)
- Requests (for weather API calls)

## Project Structure

```text
weatherwise/
  weatherwise/
    manage.py
    .env.example
    weather/
    weatherwise/
  .gitignore
  README.md
```

## Prerequisites
- Python 3.10+ (tested with 3.13)
- pip

## Setup

1. Clone the repository

```bash
git clone https://github.com/soh4mpawar/weatherwise.git
cd weatherwise
```

2. Create and activate virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

3. Install dependencies

```bash
pip install django requests
```

4. Configure environment variables

Create a file at `weatherwise/.env` using `weatherwise/.env.example` as reference.

Example:

```env
DJANGO_SECRET_KEY=your-secret-key-here
OPENWEATHER_API_KEY=your-openweather-api-key-here
```

## Run the Project

From `weatherwise/weatherwise` (where `manage.py` is located):

```bash
python manage.py migrate
python manage.py runserver
```

Open in browser:
- App: `http://127.0.0.1:8000/`
- Admin: `http://127.0.0.1:8000/admin/`

## Authentication & Admin

- Register a normal user from `/register/`
- Login from `/login/`
- Logout from navbar button

To create an admin user:

```bash
python manage.py createsuperuser
```

## Main Routes
- `/` home
- `/dashboard/` weather dashboard
- `/register/` register account
- `/login/` login
- `/logout/` logout
- `/profile/` user settings
- `/profile/password/` password change

## Notes
- `.env` is intentionally git-ignored for security.
- Do not commit real API keys.
- If `OPENWEATHER_API_KEY` is unavailable or fails, the app can use fallback weather providers implemented in code.

## Troubleshooting

1. Secret push blocked on GitHub
- Ensure `.env` is not tracked.
- Keep only placeholders in `.env.example`.

2. Admin access denied
- Make sure the account has `is_staff=True` and `is_superuser=True`.

3. Weather not loading
- Verify internet connection and API key.
- Check that `.env` exists at `weatherwise/.env`.

## Author

- **Soham Pawar** — [sohampawar020505@gmail.com](mailto:sohampawar020505@gmail.com)

## License

For educational/lab use.
