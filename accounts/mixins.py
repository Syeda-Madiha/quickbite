from django.contrib.auth.mixins import UserPassesTestMixin
from .models import User

class UserTypeRequiredMixin(UserPassesTestMixin):
    user_type = None

    def test_func(self):
        user = self.request.user
        return user.is_authenticated and user.user_type == self.user_type

class CustomerRequiredMixin(UserTypeRequiredMixin):
    user_type = User.UserType.CUSTOMER