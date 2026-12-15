from django.urls import path
from django.urls import reverse_lazy
from . import views
from django.contrib.auth import views as auth_views


urlpatterns = [
    path('', views.home, name='home'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('compare/', views.compare, name='compare'),
    path('login/', auth_views.LoginView.as_view(template_name='weather/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='home'), name='logout'),
    path('register/', views.register, name='register'),
    path('profile/', views.profile, name='profile'),
    path(
        'profile/password/',
        auth_views.PasswordChangeView.as_view(
            template_name='weather/password_change.html',
            success_url=reverse_lazy('profile'),
        ),
        name='password_change',
    ),
    path('add-favorite/', views.add_favorite, name='add_favorite'),
    path('remove-favorite/<int:fav_id>/', views.remove_favorite, name='remove_favorite'),
    path('weather-data/', views.weather_data_json, name='weather_data_json'),
]
