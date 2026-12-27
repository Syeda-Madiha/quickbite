from decimal import ROUND_HALF_UP, Decimal

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.db.models.functions import Length


def carry_over_old_rows(apps, schema_editor):
    Order = apps.get_model('orders', 'Order')
    OrderStatusHistory = apps.get_model('orders', 'OrderStatusHistory')
    Payment = apps.get_model('payments', 'Payment')

    # PostgreSQL would cut longer text off without a warning, so stop instead.
    if Order.objects.annotate(size=Length('delivery_notes')).filter(size__gt=100).exists():
        raise RuntimeError('Shorten the delivery notes that are over 100 characters first.')

    # 'preparing' and 'ready' are gone.
    removed = ['preparing', 'ready']
    Order.objects.filter(status__in=removed, rider__isnull=False).update(status='assigned')
    Order.objects.filter(status__in=removed).update(status='accepted')
    OrderStatusHistory.objects.filter(status__in=removed).update(status='accepted')

    for order in Order.objects.all():
        # The payment moves onto the order. If there were several tries, the paid one counts, then the latest.
        payments = Payment.objects.filter(order_id=order.id).order_by('-created_at')
        payment = payments.filter(status='paid').first() or payments.first()
        order.payment_method = 'cash'
        if payment:
            order.payment_method = 'online_transfer' if payment.method == 'card' else payment.method
            order.payment_status = payment.status
            order.paid_at = payment.created_at if payment.status == 'paid' else None

        base = order.subtotal + order.delivery_fee
        order.rider_earning = (base * Decimal('0.10')).quantize(Decimal('0.01'), ROUND_HALF_UP)
        order.restaurant_earning = base - order.rider_earning - order.commission_amount
        order.save()

    schema_editor.execute('SET CONSTRAINTS ALL IMMEDIATE')


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0002_order_delivery_info"),
        ("payments", "0003_match_final_erd"),
        ("restaurants", "0003_match_final_erd"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="rider_earning",
            field=models.DecimalField(decimal_places=2, max_digits=12, null=True),
        ),
        migrations.AddField(
            model_name="order",
            name="restaurant_earning",
            field=models.DecimalField(decimal_places=2, max_digits=12, null=True),
        ),
        migrations.AddField(
            model_name="order",
            name="payment_method",
            field=models.CharField(
                choices=[
                    ("cash", "Cash on delivery"),
                    ("online_transfer", "Online transfer"),
                    ("wallet", "Wallet"),
                ],
                max_length=20,
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="order",
            name="estimated_delivery_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="order",
            name="paid_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="order",
            name="payment_status",
            field=models.CharField(
                choices=[
                    ("pending", "Pending"),
                    ("paid", "Paid"),
                    ("failed", "Failed"),
                    ("refunded", "Refunded"),
                ],
                default="pending",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="order",
            name="restaurant_payout",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="restaurant_orders",
                to="payments.payout",
            ),
        ),
        migrations.AddField(
            model_name="order",
            name="rider_payout",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="rider_orders",
                to="payments.payout",
            ),
        ),
        migrations.AddField(
            model_name="order",
            name="updated_at",
            field=models.DateTimeField(auto_now=True),
        ),
        migrations.RunPython(carry_over_old_rows, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="order",
            name="rider_earning",
            field=models.DecimalField(decimal_places=2, max_digits=12),
        ),
        migrations.AlterField(
            model_name="order",
            name="restaurant_earning",
            field=models.DecimalField(decimal_places=2, max_digits=12),
        ),
        migrations.AlterField(
            model_name="order",
            name="payment_method",
            field=models.CharField(
                choices=[
                    ("cash", "Cash on delivery"),
                    ("online_transfer", "Online transfer"),
                    ("wallet", "Wallet"),
                ],
                max_length=20,
            ),
        ),
        migrations.RemoveField(
            model_name="order",
            name="assigned_at",
        ),
        migrations.RemoveField(
            model_name="order",
            name="picked_up_at",
        ),
        migrations.AlterField(
            model_name="order",
            name="branch",
            field=models.ForeignKey(
                db_index=False,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="orders",
                to="restaurants.branch",
            ),
        ),
        migrations.AlterField(
            model_name="order",
            name="customer",
            field=models.ForeignKey(
                db_index=False,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="orders",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name="order",
            name="delivery_notes",
            field=models.CharField(blank=True, max_length=100, null=True),
        ),
        migrations.AlterField(
            model_name="order",
            name="id",
            field=models.AutoField(
                auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
            ),
        ),
        migrations.AlterField(
            model_name="order",
            name="status",
            field=models.CharField(
                choices=[
                    ("placed", "Placed"),
                    ("accepted", "Accepted"),
                    ("assigned", "Assigned to a rider"),
                    ("picked_up", "Picked up"),
                    ("delivered", "Delivered"),
                    ("rejected", "Rejected"),
                    ("cancelled", "Cancelled"),
                ],
                default="placed",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="orderitem",
            name="id",
            field=models.AutoField(
                auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
            ),
        ),
        migrations.AlterField(
            model_name="orderitem",
            name="item_name",
            field=models.CharField(max_length=150),
        ),
        migrations.AlterField(
            model_name="orderstatushistory",
            name="id",
            field=models.AutoField(
                auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
            ),
        ),
        migrations.AlterField(
            model_name="orderstatushistory",
            name="status",
            field=models.CharField(
                choices=[
                    ("placed", "Placed"),
                    ("accepted", "Accepted"),
                    ("assigned", "Assigned to a rider"),
                    ("picked_up", "Picked up"),
                    ("delivered", "Delivered"),
                    ("rejected", "Rejected"),
                    ("cancelled", "Cancelled"),
                ],
                max_length=20,
            ),
        ),
        migrations.AddIndex(
            model_name="order",
            index=models.Index(
                fields=["customer", "placed_at"], name="orders_customer_placed_idx"
            ),
        ),
        migrations.AddIndex(
            model_name="order",
            index=models.Index(
                fields=["branch", "status"], name="orders_branch_status_idx"
            ),
        ),
        migrations.AddConstraint(
            model_name="order",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "status__in",
                        [
                            "placed",
                            "accepted",
                            "assigned",
                            "picked_up",
                            "delivered",
                            "rejected",
                            "cancelled",
                        ],
                    )
                ),
                name="order_status_is_defined",
            ),
        ),
        migrations.AddConstraint(
            model_name="order",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("payment_method__in", ["cash", "online_transfer", "wallet"])
                ),
                name="order_payment_method_is_defined",
            ),
        ),
        migrations.AddConstraint(
            model_name="order",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("payment_status__in", ["pending", "paid", "failed", "refunded"])
                ),
                name="order_payment_status_is_defined",
            ),
        ),
        migrations.AddConstraint(
            model_name="orderstatushistory",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "status__in",
                        [
                            "placed",
                            "accepted",
                            "assigned",
                            "picked_up",
                            "delivered",
                            "rejected",
                            "cancelled",
                        ],
                    )
                ),
                name="order_history_status_is_defined",
            ),
        ),
    ]
