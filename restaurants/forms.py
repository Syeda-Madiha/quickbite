from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError

from .models import MenuItem


class MenuItemForm(forms.ModelForm):
    class Meta:
        model = MenuItem
        # branch isn't here: the view sets it, so an owner can't move an item to
        # someone else's branch by changing a hidden field.
        fields = ('name', 'description', 'price', 'prep_minutes', 'is_available')
        labels = {'price': 'Price (Rs)', 'prep_minutes': 'Preparation time (minutes)', 'is_available': 'Available now'}
        widgets = {'description': forms.Textarea(attrs={'rows': 3})}

    def clean_price(self):
        price = self.cleaned_data['price']
        if price <= Decimal('0'):
            raise ValidationError('The price must be more than 0.')
        return price
