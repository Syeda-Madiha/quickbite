from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        # Orders must copy their payment details first.
        ("orders", "0003_match_final_erd"),
        ("payments", "0003_match_final_erd"),
    ]

    operations = [
        migrations.DeleteModel(
            name="Payment",
        ),
    ]
