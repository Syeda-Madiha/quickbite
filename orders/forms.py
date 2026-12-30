from django import forms

from .cart import MAX_QUANTITY
from .models import Order


class QuantityForm(forms.Form):
    quantity = forms.IntegerField(min_value=0, max_value=MAX_QUANTITY)

class CheckoutForm(forms.Form):
    address = forms.ModelChoiceField(queryset=None, empty_label=None, label='Deliver to')
    payment_method = forms.ChoiceField(choices=Order.PaymentMethod.choices, widget=forms.RadioSelect)
    delivery_notes = forms.CharField(max_length=100, required=False, label='Notes for the rider')
    idempotency_key = forms.UUIDField(widget=forms.HiddenInput)

    def __init__(self, *args, customer, **kwargs):
        super().__init__(*args, **kwargs)
        # Only this customer's addresses can be chosen.
        self.fields['address'].queryset = customer.addresses.order_by('-is_default', 'id')
