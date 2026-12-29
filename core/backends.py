from django.contrib.auth.backends import BaseBackend

from .ownership import EVERYONE, rule_for


class OwnershipBackend(BaseBackend):
    """Answers user.has_perm(perm, obj) using the rules in core/ownership.py.

    Django asks every backend in AUTHENTICATION_BACKENDS and says yes if any of
    them does. ModelBackend (Django's own) answers has_perm(perm) without an
    object, but always says no when an object is given. This backend handles
    exactly that case.

    It never logs anyone in: it has no authenticate() method, so login still
    goes through ModelBackend.
    """

    def has_perm(self, user_obj, perm, obj=None):
        if obj is None or not user_obj.is_active:
            return False  # without an object, ModelBackend decides

        app_label, codename = perm.split('.')
        action, _, model_name = codename.partition('_')
        # Only answer for permissions about this object's own model. For anything
        # else (e.g. "add_menuitem" asked about a Branch), say no.
        if (app_label, model_name) != (obj._meta.app_label, obj._meta.model_name):
            return False

        # 1. The role must allow this action on the model at all.
        if not user_obj.has_perm(perm):
            return False
        # 2. A rule must connect the user to this row.
        rule = rule_for(user_obj, type(obj), action)
        if rule is None:
            return False
        if rule == EVERYONE:
            return True
        return type(obj)._default_manager.filter(rule, pk=obj.pk).exists()
