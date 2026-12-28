from django import forms
from django.contrib.auth.forms import BaseUserCreationForm
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Role, User


class CustomerSignupForm(BaseUserCreationForm):
    """The public signup form. Everyone who signs up here is a customer.

    BaseUserCreationForm is Django's starting point for "create a user" forms.
    It already gives us:
      - password1 + password2 fields, and a check that they match
      - the password rules from AUTH_PASSWORD_VALIDATORS (min length, not too common, ...)
      - saving the password as a hash, never as plain text
    We add: which User fields to ask for, a friendlier "phone taken" message,
    and making the new account a customer.
    """

    class Meta:
        model = User
        # Only these model fields appear on the form. user_type, status,
        # is_staff etc. are NOT here, so a visitor can't set them by sending
        # extra POST data (e.g. user_type=admin). Django ignores unknown fields.
        fields = ('name', 'phone')
        labels = {'name': 'Full name', 'phone': 'Phone number'}
        help_texts = {'phone': 'Format: +923XXXXXXXXX'}
        widgets = {
            'phone': forms.TextInput(attrs={'placeholder': '+923001234567', 'autocomplete': 'tel'}),
        }

    def clean_phone(self):
        # Django calls clean_<fieldname>() after the field's own checks, so the
        # format (+923XXXXXXXXX, from the model's RegexValidator) is already OK here.
        phone = self.cleaned_data['phone']
        if User.objects.filter(phone=phone).exists():
            raise ValidationError('An account with this phone number already exists. Try logging in.')
        return phone

    def save(self, commit=True):
        # super().save(commit=False) builds the User and hashes the password,
        # but doesn't write to the database yet.
        user = super().save(commit=False)
        user.user_type = User.UserType.CUSTOMER

        if commit:
            # Both writes happen together or not at all. If adding the role
            # fails, the user row is rolled back too, so there's never a
            # customer without the Customer role.
            with transaction.atomic():
                user.save()
                # get_or_create: a brand-new database (a teammate's, or the test
                # database) won't have the role yet, so it's created the first time.
                customer_role, _ = Role.objects.get_or_create(name='Customer')
                user.groups.add(customer_role)
        return user
