"""API endpoints (Django REST Framework viewsets).

A viewset is one class for a whole kind of row: list, detail, create, update and
delete. The router in api/urls.py gives each of them its URL.

Protection is the same as on the pages:
- not logged in -> 403 "Authentication credentials were not provided."
- role not allowed -> 403 (api/permissions.py)
- someone else's row -> 404, because get_queryset() leaves it out (only_allowed)
"""

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import SAFE_METHODS, AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from core import cache
from core.ownership import only_allowed, roles_of
from orders import workflow
from orders.models import Order
from restaurants.models import MenuItem, Restaurant

from .permissions import PublicReadRoleWrite, RolePermission
from .serializers import (
    MenuItemSerializer,
    MeSerializer,
    OrderDetailSerializer,
    OrderListSerializer,
    OrderStatusInputSerializer,
    RestaurantSerializer,
)


def cached_response(name, key_parts, make_response):
    """Answer from the cache if possible, else make the answer and cache it.

    Only successful answers (200) are cached. An error, such as 404 for a page
    that doesn't exist, is returned as it is and made fresh every time.
    """
    made = {}

    def make_data():
        made['response'] = make_response()
        return made['response'].data if made['response'].status_code == 200 else None

    data, was_cached = cache.cached_answer(name, key_parts, make_data)
    if data is None:
        return made['response']  # the error answer, not cached
    response = Response(data)
    response['X-Cache'] = 'HIT' if was_cached else 'MISS'
    return response


class RestaurantViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/restaurants/ and /api/restaurants/<id>/: open restaurants and their branches. Public."""

    serializer_class = RestaurantSerializer
    permission_classes = [AllowAny]
    queryset = (
        Restaurant.objects.filter(status=Restaurant.Status.ACTIVE)
        .prefetch_related('branches')
        .order_by('id')
    )

    # Cached in Redis: everyone sees the same restaurants, so one answer serves all.
    # The X-Cache header says whether it came from the cache (HIT) or the database (MISS).
    def list(self, request, *args, **kwargs):
        page = request.query_params.get('page', '1')
        # The host is part of the key because the answer's "next" link contains it.
        return cached_response(cache.RESTAURANTS, ['list', request.get_host(), page],
                               lambda: super(RestaurantViewSet, self).list(request, *args, **kwargs))

    def retrieve(self, request, *args, **kwargs):
        return cached_response(cache.RESTAURANTS, ['detail', kwargs['pk']],
                               lambda: super(RestaurantViewSet, self).retrieve(request, *args, **kwargs))


class MenuItemViewSet(viewsets.ModelViewSet):
    """Menus.

    GET    /api/menu-items/?branch=<id>   anyone: the dishes on menus (filter by branch)
    GET    /api/menu-items/<id>/          anyone
    POST   /api/menu-items/               owners: add a dish to one of their branches
    PATCH  /api/menu-items/<id>/          owners: change one of their dishes
    DELETE /api/menu-items/<id>/          owners: remove one of their dishes (soft delete)
    """

    serializer_class = MenuItemSerializer
    permission_classes = [PublicReadRoleWrite]

    def get_queryset(self):
        live = MenuItem.objects.filter(deleted_at__isnull=True).order_by('id')
        if self.request.method in SAFE_METHODS:
            # Reading: every live dish of an open restaurant.
            dishes = live.filter(branch__restaurant__status=Restaurant.Status.ACTIVE)
            branch = self.request.query_params.get('branch')
            if branch is not None:
                if not branch.isdigit():
                    raise ValidationError({'branch': 'Must be a branch id (a number).'})
                dishes = dishes.filter(branch_id=branch)
            return dishes
        # Changing: only the user's own dishes. Anyone else's -> 404.
        action_name = 'delete' if self.request.method == 'DELETE' else 'change'
        return only_allowed(live, self.request.user, action_name)

    def list(self, request, *args, **kwargs):
        branch = request.query_params.get('branch')
        if branch is None or not branch.isdigit():
            # All menus at once, or a bad filter (get_queryset answers 400): not cached.
            return super().list(request, *args, **kwargs)
        # One branch's menu: cached until a dish of that branch changes.
        page = request.query_params.get('page', '1')
        return cached_response(cache.menu(branch), ['list', request.get_host(), page],
                               lambda: super(MenuItemViewSet, self).list(request, *args, **kwargs))

    def perform_destroy(self, menu_item):
        # Soft delete: hide the dish but keep the row, because old orders point to it.
        menu_item.deleted_at = timezone.now()
        menu_item.save(update_fields=['deleted_at', 'updated_at'])


class OrderViewSet(viewsets.ReadOnlyModelViewSet):
    """Orders. Each user sees only the orders they're connected to.

    GET  /api/orders/              the user's orders, newest first
    GET  /api/orders/<id>/         one order, with items and history
    POST /api/orders/<id>/status/  {"status": "accepted"}: move it to its next status
    """

    permission_classes = [RolePermission]

    def get_queryset(self):
        orders = Order.objects.select_related('branch__restaurant', 'customer', 'rider__user').order_by('-placed_at')
        if self.action != 'list':
            orders = orders.prefetch_related('items', 'status_history__changed_by')
        return only_allowed(orders, self.request.user)

    def get_serializer_class(self):
        if self.action == 'list':
            return OrderListSerializer
        if self.action == 'change_status':
            return OrderStatusInputSerializer  # also gives the browsable API its form
        return OrderDetailSerializer

    # permission_classes here: anyone logged in may ask; orders/workflow.py decides
    # who may take which step (a customer has no change_order, but may cancel).
    # extend_schema tells the docs page what goes in and what comes back.
    @extend_schema(request=OrderStatusInputSerializer, responses=OrderDetailSerializer)
    @action(detail=True, methods=['post'], url_path='status', permission_classes=[IsAuthenticated])
    def change_status(self, request, pk=None):
        order = self.get_object()  # someone else's order -> 404
        data = OrderStatusInputSerializer(data=request.data)
        data.is_valid(raise_exception=True)  # missing or unknown status -> 400
        try:
            workflow.change_status(order, data.validated_data['status'], request.user)
        except workflow.StatusChangeError as error:
            raise ValidationError({'status': [str(error)]})  # step not allowed -> 400
        # Read it again, so the answer shows the new status and history.
        order = self.get_queryset().get(pk=order.pk)
        return Response(OrderDetailSerializer(order, context=self.get_serializer_context()).data)


class MeView(APIView):
    """GET /api/me/: who is logged in. A frontend calls this first, to know what to show."""

    @extend_schema(responses=MeSerializer)
    def get(self, request):
        user = request.user
        return Response(MeSerializer({
            'id': user.pk,
            'name': user.name,
            'phone': str(user.phone),
            'user_type': user.user_type,
            'roles': sorted(roles_of(user)),
        }).data)


class LoginView(TokenObtainPairView):
    """POST /api/token/: phone + password -> JWT tokens.

    simplejwt's own view, with a stricter rate limit: 5 tries a minute from one
    IP address (the 'login' rate in settings), so passwords can't be guessed fast.
    """

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'
