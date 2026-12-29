from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin

from core.ownership import roles_of

from .models import Role


class RoleRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Only people with `role_name` may open the page.

    Not logged in -> the login page (LoginRequiredMixin).
    Logged in with another role -> 403 "Sorry, you can't open this page".

    This checks roles (Groups), like the rest of the project, not user_type:
    roles are what decide what someone may do.
    """

    role_name = None

    def test_func(self):
        return self.role_name in roles_of(self.request.user)


class CustomerRequiredMixin(RoleRequiredMixin):
    role_name = Role.CUSTOMER


class RiderRequiredMixin(RoleRequiredMixin):
    role_name = Role.RIDER
