"""Who may call which API endpoint.

The API uses the same two checks as the pages:
1. the ROLE check, here: "may this kind of user do this to this kind of row?"
   (e.g. a Restaurant owner may change menu items in general)
2. the ROW check, in each view's get_queryset() with only_allowed(): rows the user
   isn't connected to aren't in the queryset, so asking for one gives 404.
"""

from rest_framework.permissions import SAFE_METHODS, DjangoModelPermissions


class RolePermission(DjangoModelPermissions):
    """The role check: HTTP method -> the Django permission the user's role needs.

    DRF's own DjangoModelPermissions lets everyone read (GET needs no permission).
    We also need view_<model> for GET, so a role without it gets 403.
    """

    perms_map = {
        **DjangoModelPermissions.perms_map,
        'GET': ['%(app_label)s.view_%(model_name)s'],
        'HEAD': ['%(app_label)s.view_%(model_name)s'],
    }


class PublicReadRoleWrite(RolePermission):
    """Anyone may read, even without logging in (restaurants and menus are public).
    Changing anything needs the role permission, as above."""

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return super().has_permission(request, view)
