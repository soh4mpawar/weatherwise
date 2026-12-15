from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm
from .models import UserProfile

class UserRegisterForm(UserCreationForm):
    email = forms.EmailField()

    class Meta:
        model = User
        fields = ['username', 'email', 'password1', 'password2']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name in self.fields:
            self.fields[field_name].widget.attrs.setdefault('class', 'form-control form-control-lg')

class UserProfileForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ['default_city', 'units', 'show_mood_suggestions']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['default_city'].widget.attrs.setdefault('class', 'form-control form-control-lg')
        self.fields['units'].widget.attrs.setdefault('class', 'form-select form-select-lg')
        self.fields['show_mood_suggestions'].widget.attrs.setdefault('class', 'form-check-input')