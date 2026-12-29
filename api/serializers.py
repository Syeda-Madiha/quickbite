"""Serializers: turn models into JSON, and check JSON coming in.

They do for the API what forms do for the pages: a ModelSerializer lists the
fields to show, and its validate_<field>() methods check incoming values, just
like a form's clean_<field>().
"""

from rest_framework import serializers

from core.ownership import only_allowed
from orders.models import Order, OrderItem, OrderStatusHistory
from orders.workflow import next_statuses
from restaurants.models import Branch, MenuItem, Restaurant

# ---------- restaurants and menus ----------


class BranchSerializer(serializers.ModelSerializer):
    # location is a map point; JSON gets plain numbers instead.
    latitude = serializers.SerializerMethodField()
    longitude = serializers.SerializerMethodField()

    class Meta:
        model = Branch
        fields = [
            'id', 'address', 'latitude', 'longitude', 'delivery_radius',
            'is_accepting_orders', 'opens_at', 'closes_at',
        ]

    # The '-> float' type hints tell the docs page these are numbers.
    def get_latitude(self, branch) -> float:
        return branch.location.y

    def get_longitude(self, branch) -> float:
        return branch.location.x


class RestaurantSerializer(serializers.ModelSerializer):
    branches = BranchSerializer(many=True, read_only=True)

    class Meta:
        model = Restaurant
        fields = ['id', 'name', 'logo_url', 'branches']


class MenuItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = MenuItem
        fields = ['id', 'branch', 'name', 'description', 'image_url', 'price', 'prep_minutes', 'is_available']

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get('request')
        if self.instance is not None:
            # Editing an existing dish: it stays in its branch.
            fields['branch'].read_only = True
        elif request is not None:
            # Adding a dish: only to a branch this user may change (their own
            # restaurant's). Any other branch id gets a 400 "does not exist".
            fields['branch'].queryset = only_allowed(Branch.objects.all(), request.user, 'change')
        return fields

    def validate_price(self, price):
        if price <= 0:
            raise serializers.ValidationError('The price must be more than 0.')
        return price


# ---------- orders ----------


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = ['item_name', 'unit_price', 'quantity', 'line_total']


class StatusChangeSerializer(serializers.ModelSerializer):
    changed_by = serializers.CharField(source='changed_by.name', default=None)

    class Meta:
        model = OrderStatusHistory
        fields = ['status', 'changed_by', 'changed_at']


class OrderListSerializer(serializers.ModelSerializer):
    """Short version, for the list."""

    status_label = serializers.CharField(source='get_status_display')
    restaurant = serializers.CharField(source='branch.restaurant.name')
    customer = serializers.CharField(source='customer.name')

    class Meta:
        model = Order
        fields = ['id', 'status', 'status_label', 'restaurant', 'branch', 'customer', 'total', 'placed_at']


class OrderDetailSerializer(OrderListSerializer):
    """Everything about one order. The money split (commission, earnings) is left
    out on purpose: customers shouldn't see it."""

    rider = serializers.CharField(source='rider.user.name', default=None)
    items = OrderItemSerializer(many=True, read_only=True)
    history = StatusChangeSerializer(source='status_history', many=True, read_only=True)
    # What this user may change the status to now. A frontend shows these as buttons.
    allowed_next_statuses = serializers.SerializerMethodField()

    class Meta(OrderListSerializer.Meta):
        fields = OrderListSerializer.Meta.fields + [
            'rider', 'delivery_address', 'delivery_notes',
            'subtotal', 'delivery_fee', 'tax', 'payment_method', 'payment_status',
            'delivered_at', 'items', 'history', 'allowed_next_statuses',
        ]

    def get_allowed_next_statuses(self, order) -> list[str]:
        return next_statuses(self.context['request'].user, order)


class MeSerializer(serializers.Serializer):
    """The answer of GET /api/me/."""

    id = serializers.IntegerField()
    name = serializers.CharField()
    phone = serializers.CharField()
    user_type = serializers.CharField()
    roles = serializers.ListField(child=serializers.CharField())


class OrderStatusInputSerializer(serializers.Serializer):
    """The body of POST /api/orders/<id>/status/: {"status": "accepted"}."""

    status = serializers.ChoiceField(choices=Order.Status.choices)
