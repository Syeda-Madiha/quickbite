from django import forms
from django.contrib.auth.forms import BaseUserCreationForm
from django.core.exceptions import ValidationError

from .models import Address, Rider, User
from .services import create_customer, create_rider


class SignupForm(BaseUserCreationForm):
    class Meta:
        model = User
        fields = ('name', 'phone', 'email')
        labels = {'name': 'Full name', 'phone': 'Phone number', 'email': 'Email (optional)'}
        help_texts = {'phone': 'Format: +923XXXXXXXXX'}
        widgets = {
            'phone': forms.TextInput(attrs={'placeholder': '+923001234567', 'autocomplete': 'tel'}),
        }

    def clean_phone(self):
        phone = self.cleaned_data['phone']
        if User.objects.filter(phone=phone).exists():
            raise ValidationError('An account with this phone number already exists. Try logging in.')
        return phone

    def account_data(self):
        data = self.cleaned_data
        return {'name': data['name'], 'phone': data['phone'], 'email': data['email'], 'password': data['password1']}


class CustomerSignupForm(SignupForm):
    def save(self, commit=True):
        return create_customer(**self.account_data())


class RiderSignupForm(SignupForm):
    vehicle_type = forms.ChoiceField(choices=Rider.VehicleType.choices)
    license_no = forms.CharField(max_length=50, label='Licence number')

    def save(self, commit=True):
        return create_rider(
            vehicle_type=self.cleaned_data['vehicle_type'],
            license_no=self.cleaned_data['license_no'],
            **self.account_data(),
        )


class AddressForm(forms.ModelForm):
    class Meta:
        model = Address
        fields = ('label', 'line1', 'city', 'lat', 'lng')
        labels = {'line1': 'Address', 'lat': 'Latitude', 'lng': 'Longitude'}