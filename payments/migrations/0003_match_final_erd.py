import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


def carry_over_old_rows(apps, schema_editor):
    Wallet = apps.get_model('payments', 'Wallet')
    WalletTransaction = apps.get_model('payments', 'WalletTransaction')

    # Only customers keep a wallet. Never throw away a wallet that was used.
    restaurant_wallets = Wallet.objects.filter(customer__isnull=True)
    if restaurant_wallets.exclude(balance=0).exists() or restaurant_wallets.filter(transactions__isnull=False).exists():
        raise RuntimeError('A restaurant wallet has money or transactions in it. Settle it first.')
    restaurant_wallets.delete()

    # The sign of the amount now says if money came in or went out.
    WalletTransaction.objects.filter(type='debit').update(amount=-models.F('amount'))
    WalletTransaction.objects.filter(type='debit', order__isnull=False).update(type='order_payment')
    WalletTransaction.objects.filter(type='credit', order__isnull=False).update(type='refund')
    WalletTransaction.objects.filter(type__in=['credit', 'debit']).update(type='adjustment')

    schema_editor.execute('SET CONSTRAINTS ALL IMMEDIATE')


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0003_match_final_erd"),
        ("orders", "0002_order_delivery_info"),
        ("payments", "0002_no_rider_wallet_defined_methods"),
        ("restaurants", "0003_match_final_erd"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="wallet",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="wallet",
            name="updated_at",
            field=models.DateTimeField(auto_now=True),
        ),
        migrations.RunPython(carry_over_old_rows, migrations.RunPython.noop),
        migrations.RemoveConstraint(
            model_name="wallet",
            name="wallet_has_exactly_one_owner",
        ),
        migrations.AlterField(
            model_name="wallet",
            name="customer",
            field=models.OneToOneField(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="wallet",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.CreateModel(
            name="Payout",
            fields=[
                (
                    "id",
                    models.AutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("period_start", models.DateField()),
                ("period_end", models.DateField()),
                ("earned_amount", models.DecimalField(decimal_places=2, max_digits=12)),
                (
                    "collected_amount",
                    models.DecimalField(decimal_places=2, default=0, max_digits=12),
                ),
                (
                    "deposited_amount",
                    models.DecimalField(decimal_places=2, default=0, max_digits=12),
                ),
                ("net_amount", models.DecimalField(decimal_places=2, max_digits=12)),
                (
                    "status",
                    models.CharField(
                        choices=[("pending", "Pending"), ("settled", "Settled")],
                        default="pending",
                        max_length=20,
                    ),
                ),
                ("settled_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "db_table": "payouts",
            },
        ),
        migrations.CreateModel(
            name="RiderDeposit",
            fields=[
                (
                    "id",
                    models.AutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("amount", models.DecimalField(decimal_places=2, max_digits=12)),
                ("deposited_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={
                "db_table": "rider_deposits",
            },
        ),
        migrations.RemoveField(
            model_name="wallettransaction",
            name="payment",
        ),
        migrations.RemoveField(
            model_name="wallet",
            name="restaurant",
        ),
        migrations.AlterField(
            model_name="wallet",
            name="id",
            field=models.AutoField(
                auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
            ),
        ),
        migrations.AlterField(
            model_name="wallet",
            name="status",
            field=models.CharField(
                choices=[("active", "Active"), ("frozen", "Frozen")],
                default="active",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="wallettransaction",
            name="id",
            field=models.AutoField(
                auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
            ),
        ),
        migrations.AlterField(
            model_name="wallettransaction",
            name="idempotency_key",
            field=models.CharField(max_length=100, unique=True),
        ),
        migrations.AlterField(
            model_name="wallettransaction",
            name="type",
            field=models.CharField(
                choices=[
                    ("topup", "Top-up"),
                    ("order_payment", "Order payment"),
                    ("refund", "Refund"),
                    ("adjustment", "Adjustment"),
                ],
                max_length=30,
            ),
        ),
        migrations.AlterField(
            model_name="wallettransaction",
            name="wallet",
            field=models.ForeignKey(
                db_index=False,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="transactions",
                to="payments.wallet",
            ),
        ),
        migrations.AddIndex(
            model_name="wallettransaction",
            index=models.Index(
                fields=["wallet", "created_at"], name="wallet_tx_wallet_created_idx"
            ),
        ),
        migrations.AddConstraint(
            model_name="wallet",
            constraint=models.CheckConstraint(
                condition=models.Q(("balance__gte", 0)),
                name="wallet_balance_not_negative",
            ),
        ),
        migrations.AddConstraint(
            model_name="wallet",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["active", "frozen"])),
                name="wallet_status_is_defined",
            ),
        ),
        migrations.AddField(
            model_name="payout",
            name="restaurant",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="payouts",
                to="restaurants.restaurant",
            ),
        ),
        migrations.AddField(
            model_name="payout",
            name="rider",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="payouts",
                to="accounts.rider",
            ),
        ),
        migrations.AddField(
            model_name="payout",
            name="settled_by",
            field=models.ForeignKey(
                blank=True,
                db_column="settled_by",
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="riderdeposit",
            name="payout",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="deposits",
                to="payments.payout",
            ),
        ),
        migrations.AddField(
            model_name="riderdeposit",
            name="received_by",
            field=models.ForeignKey(
                db_column="received_by",
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="riderdeposit",
            name="rider",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="deposits",
                to="accounts.rider",
            ),
        ),
        migrations.AddConstraint(
            model_name="payout",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("restaurant__isnull", True), ("rider__isnull", False)),
                    models.Q(("restaurant__isnull", False), ("rider__isnull", True)),
                    _connector="OR",
                ),
                name="payout_has_exactly_one_payee",
            ),
        ),
        migrations.AddConstraint(
            model_name="payout",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["pending", "settled"])),
                name="payout_status_is_defined",
            ),
        ),
    ]
