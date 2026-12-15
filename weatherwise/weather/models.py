from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

class UserProfile(models.Model):
    UNITS_CHOICES = [
        ('metric', 'Celsius'),
        ('imperial', 'Fahrenheit'),
    ]
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    default_city = models.CharField(max_length=100, blank=True, default='London')
    units = models.CharField(max_length=10, choices=UNITS_CHOICES, default='metric')
    show_mood_suggestions = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.user.username}'s profile"

# Automatically create UserProfile when a User is created
@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if kwargs.get('raw', False):
        return
    if created:
        UserProfile.objects.create(user=instance)

@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    if kwargs.get('raw', False):
        return
    profile, _ = UserProfile.objects.get_or_create(user=instance)
    profile.save()

class FavoriteLocation(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='favorites')
    city_name = models.CharField(max_length=100)
    lat = models.FloatField(null=True, blank=True)
    lon = models.FloatField(null=True, blank=True)

    class Meta:
        unique_together = ('user', 'city_name')

    def __str__(self):
        return f"{self.user.username} - {self.city_name}"