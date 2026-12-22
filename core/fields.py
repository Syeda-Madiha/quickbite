from django.db import models


class ShortTextField(models.CharField):
    """A PostgreSQL `text` column that shows as a one-line box in forms.

    models.TextField also gives a `text` column, but it shows a big
    multi-line box, which is wrong for a name or a phone number.
    """

    def db_type(self, connection):
        return 'text'


class FixedCharField(models.CharField):
    """A fixed-length `char(n)` column, for example a 3-letter currency code."""

    def db_type(self, connection):
        return f'char({self.max_length})'
