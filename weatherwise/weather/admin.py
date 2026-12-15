from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.models import User
from django.contrib.admin.sites import NotRegistered
from .models import FavoriteLocation, UserProfile


class UserProfileInline(admin.StackedInline):
	model = UserProfile
	can_delete = False
	extra = 0


class FavoriteLocationInline(admin.TabularInline):
	model = FavoriteLocation
	extra = 0
	fields = ('city_name', 'lat', 'lon')


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
	list_display = ('user', 'default_city', 'units', 'show_mood_suggestions')
	list_filter = ('units', 'show_mood_suggestions')
	search_fields = ('user__username', 'user__email', 'default_city')


@admin.register(FavoriteLocation)
class FavoriteLocationAdmin(admin.ModelAdmin):
	list_display = ('user', 'city_name', 'lat', 'lon')
	list_filter = ('city_name',)
	search_fields = ('user__username', 'user__email', 'city_name')


try:
	admin.site.unregister(User)
except NotRegistered:
	pass


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
	inlines = (UserProfileInline, FavoriteLocationInline)
	list_display = ('username', 'email', 'is_staff', 'is_superuser', 'is_active', 'date_joined', 'last_login')
	list_filter = ('is_staff', 'is_superuser', 'is_active', 'date_joined', 'last_login')
	search_fields = ('username', 'email', 'first_name', 'last_name')
