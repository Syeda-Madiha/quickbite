from decimal import Decimal

from django import forms
from django.contrib.auth.forms import BaseUserCreationForm
from django.core.exceptions import ValidationError

from .models import Address, Rider, User
from .services import create_customer, create_rider, create_staff


class AccountForm(BaseUserCreationForm):
    """The fields every new account has: name, phone, optional email and a password.

    BaseUserCreationForm gives us password1 + password2, the check that they
    match, the password rules from AUTH_PASSWORD_VALIDATORS, and hashing.
    Only the fields listed in Meta can be set, so nobody can send
    user_type=admin in the POST data and make themselves an admin.

    Subclasses decide what kind of account save() creates.
    """

    class Meta:
        model = User
        fields = ('name', 'phone', 'email')
        labels = {'name': 'Full name', 'phone': 'Phone number', 'email': 'Email (optional)'}
        help_texts = {'phone': 'Format: +923XXXXXXXXX'}
        widgets = {
            'name': forms.TextInput(attrs={'autocomplete': 'name'}),
            'phone': forms.TextInput(attrs={'placeholder': '+923001234567', 'autocomplete': 'tel'}),
            'email': forms.EmailInput(attrs={'autocomplete': 'email'}),
        }

    def clean_phone(self):
        # The model's RegexValidator has already checked the format by now.
        phone = self.cleaned_data['phone']
        if User.objects.filter(phone=phone).exists():
            raise ValidationError('An account with this phone number already exists. Try logging in.')
        return phone

    def clean_email(self):
        # Email is optional, but if given it must be unique (the database says so too).
        email = self.cleaned_data.get('email') or None
        if email and User.objects.filter(email__iexact=email).exists():
            raise ValidationError('An account with this email already exists.')
        return email

    def account_data(self):
        data = self.cleaned_data
        return {'name': data['name'], 'phone': data['phone'], 'email': data['email'], 'password': data['password1']}


class CustomerSignupForm(AccountForm):
    def save(self, commit=True):
        return create_customer(**self.account_data())


class RiderSignupForm(AccountForm):
    vehicle_type = forms.ChoiceField(choices=Rider.VehicleType.choices)
    license_no = forms.CharField(
        max_length=50, label='Driving licence number',
        help_text='We check this before you can start delivering.',
    )

    def save(self, commit=True):
        return create_rider(
            vehicle_type=self.cleaned_data['vehicle_type'],
            license_no=self.cleaned_data['license_no'].strip(),
            **self.account_data(),
        )


class StaffForm(AccountForm):
    """Used by a restaurant owner to add a staff member to one of their branches."""

    def __init__(self, *args, branch, **kwargs):
        # The branch comes from the URL and was already checked to belong to the
        # owner (see restaurants.views.StaffCreateView), never from the form data.
        self.branch = branch
        super().__init__(*args, **kwargs)
        self.fields['password1'].help_text = 'Give this temporary password to your staff member.'

    def save(self, commit=True):
        return create_staff(branch=self.branch, **self.account_data())


class AddressForm(forms.ModelForm):
    class Meta:
        model = Address
        fields = ('label', 'line1', 'city', 'lat', 'lng')
        labels = {'label': 'Label (optional)', 'line1': 'Address', 'lat': 'Latitude', 'lng': 'Longitude'}
        help_texts = {'label': 'For example Home or Office.'}
        widgets = {
            'label': forms.TextInput(attrs={'placeholder': 'Home'}),
            'line1': forms.TextInput(attrs={'placeholder': 'House 12, Street 4, Gulberg III', 'autocomplete': 'street-address'}),
            'city': forms.TextInput(attrs={'placeholder': 'Lahore', 'autocomplete': 'address-level2'}),
            'lat': forms.NumberInput(attrs={'step': 'any', 'placeholder': '31.520400'}),
            'lng': forms.NumberInput(attrs={'step': 'any', 'placeholder': '74.358700'}),
        }

    def clean_lat(self):
        lat = self.cleaned_data['lat']
        if not Decimal('-90') <= lat <= Decimal('90'):
            raise ValidationError('Latitude must be between -90 and 90.')
        return lat

    def clean_lng(self):
        lng = self.cleaned_data['lng']
        if not Decimal('-180') <= lng <= Decimal('180'):
            raise ValidationError('Longitude must be between -180 and 180.')
        return lng
