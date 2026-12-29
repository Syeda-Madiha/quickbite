"""Tests for rider signup, wallets on signup, the home dashboards, going online and addresses.

Run them with:  python manage.py test accounts
"""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from core.testing import PASSWORD, build_world
from payments.models import Wallet

from .models import Address, Rider, Role, User

NEW_PASSWORD = 'Biryani-2026!'


def logged_in_user_id(client):
    user_id = client.session.get('_auth_user_id')
    return int(user_id) if user_id else None


class RiderSignupTests(TestCase):
    def setUp(self):
        self.url = reverse('accounts:rider_signup')
        self.data = {
            'name': 'Usman Ali', 'phone': '+923211112233', 'email': '',
            'password1': NEW_PASSWORD, 'password2': NEW_PASSWORD,
            'vehicle_type': 'bike', 'license_no': ' LHR-12345 ',
        }

    def test_page_shows_the_rider_fields_and_both_tabs(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'name="vehicle_type"')
        self.assertContains(response, 'name="license_no"')
        self.assertContains(response, reverse('accounts:signup'))  # the "Order food" tab

    def test_signup_creates_a_pending_rider_with_the_rider_role(self):
        response = self.client.post(self.url, self.data)

        self.assertRedirects(response, reverse('home'))
        user = User.objects.get(phone='+923211112233')
        self.assertEqual(user.user_type, User.UserType.RIDER)
        self.assertEqual(list(user.groups.values_list('name', flat=True)), [Role.RIDER])
        self.assertEqual(user.rider.vehicle_type, 'bike')
        self.assertEqual(user.rider.license_no, 'LHR-12345')  # spaces trimmed
        self.assertEqual(user.rider.verification_status, Rider.VerificationStatus.PENDING)
        self.assertFalse(user.rider.is_online)
        self.assertEqual(logged_in_user_id(self.client), user.pk)
        self.assertFalse(Wallet.objects.filter(customer=user).exists())  # wallets are for customers

    def test_new_rider_sees_the_waiting_message_and_no_online_button(self):
        response = self.client.post(self.url, self.data, follow=True)
        self.assertTemplateUsed(response, 'rider/home.html')
        self.assertContains(response, "checking your licence")
        self.assertNotContains(response, 'Go online')

    def test_a_taken_phone_is_rejected(self):
        User.objects.create_user('+923211112233', PASSWORD, name='Someone', user_type='customer')
        response = self.client.post(self.url, self.data)
        self.assertContains(response, 'already exists')
        self.assertFalse(Rider.objects.exists())

    def test_a_taken_email_is_rejected(self):
        User.objects.create_user('+923219998877', PASSWORD, name='Someone', user_type='customer', email='u@example.com')
        response = self.client.post(self.url, {**self.data, 'email': 'U@example.com'})
        self.assertContains(response, 'An account with this email already exists.')

    def test_a_rider_cannot_make_themselves_an_admin(self):
        self.client.post(self.url, {**self.data, 'user_type': 'admin', 'is_staff': 'on', 'is_superuser': 'on'})
        user = User.objects.get(phone='+923211112233')
        self.assertEqual(user.user_type, User.UserType.RIDER)
        self.assertFalse(user.is_staff or user.is_superuser)


class CustomerWalletTests(TestCase):
    def test_customer_signup_creates_an_empty_wallet(self):
        self.client.post(reverse('accounts:signup'), {
            'name': 'Ayesha', 'phone': '+923001112233', 'email': '',
            'password1': NEW_PASSWORD, 'password2': NEW_PASSWORD,
        })
        user = User.objects.get(phone='+923001112233')
        self.assertEqual(user.wallet.balance, Decimal('0'))

    def test_an_older_customer_without_a_wallet_sees_rs_0(self):
        user = User.objects.create_user('+923001112233', PASSWORD, name='Old', user_type='customer')
        user.groups.add(Role.objects.get(name=Role.CUSTOMER))
        self.client.force_login(user)
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'Rs 0')


class HomeDashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        build_world(cls)

    def home_as(self, user):
        self.client.force_login(user)
        return self.client.get(reverse('home'))

    def test_visitor_sees_the_welcome_page(self):
        response = self.client.get(reverse('home'))
        self.assertTemplateUsed(response, 'home.html')
        self.assertContains(response, reverse('accounts:rider_signup'))

    def test_customer_sees_the_customer_dashboard(self):
        response = self.home_as(self.kamran)
        self.assertTemplateUsed(response, 'customer/home.html')
        self.assertContains(response, 'Hi Kamran, what are you craving today?')
        self.assertContains(response, reverse('orders:detail', args=[self.order_1.pk]))  # Kamran's own order, on the way
        self.assertNotContains(response, reverse('orders:detail', args=[self.order_2.pk]))

    def test_rider_sees_the_rider_dashboard(self):
        response = self.home_as(self.rizwan)
        self.assertTemplateUsed(response, 'rider/home.html')
        self.assertContains(response, 'LHR-1')

    def test_staff_see_only_their_branch_orders(self):
        response = self.home_as(self.sara)
        self.assertTemplateUsed(response, 'staff/home.html')
        self.assertContains(response, reverse('orders:detail', args=[self.order_1.pk]))
        self.assertNotContains(response, reverse('orders:detail', args=[self.order_2.pk]))

    def test_owner_sees_the_owner_dashboard_for_their_restaurants_only(self):
        # Amna is an owner and also has a staff row; the owner dashboard wins.
        response = self.home_as(self.amna)
        self.assertTemplateUsed(response, 'owner/home.html')
        self.assertContains(response, reverse('orders:detail', args=[self.order_1.pk]))
        self.assertNotContains(response, reverse('orders:detail', args=[self.order_2.pk]))

    def test_admins_see_the_admin_dashboard(self):
        self.assertTemplateUsed(self.home_as(self.admin), 'admin_home.html')
        self.assertTemplateUsed(self.home_as(self.superuser), 'admin_home.html')

    def test_an_account_with_no_role_gets_the_plain_page(self):
        self.assertTemplateUsed(self.home_as(self.no_role), 'home.html')

    def test_the_menu_shows_links_for_the_role(self):
        response = self.home_as(self.kamran)
        self.assertContains(response, reverse('accounts:addresses'))
        self.assertContains(response, 'My orders')
        response = self.home_as(self.rizwan)
        self.assertNotContains(response, reverse('accounts:addresses'))
        self.assertContains(response, 'Deliveries')


class RiderOnlineTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        build_world(cls)

    def setUp(self):
        self.url = reverse('accounts:rider_online')

    def test_a_pending_rider_cannot_go_online(self):
        self.client.force_login(self.rizwan)
        response = self.client.post(self.url, {'online': '1'}, follow=True)
        self.assertContains(response, 'once your licence is verified')
        self.rizwan_rider.refresh_from_db()
        self.assertFalse(self.rizwan_rider.is_online)

    def test_a_verified_rider_can_go_online_and_offline(self):
        Rider.objects.filter(pk=self.rizwan_rider.pk).update(verification_status='verified')
        self.client.force_login(self.rizwan)

        response = self.client.post(self.url, {'online': '1'}, follow=True)
        self.assertContains(response, 'You are online')
        self.assertContains(response, 'Go offline')
        self.rizwan_rider.refresh_from_db()
        self.assertTrue(self.rizwan_rider.is_online)

        self.client.post(self.url, {'online': '0'})
        self.rizwan_rider.refresh_from_db()
        self.assertFalse(self.rizwan_rider.is_online)

    def test_only_riders_may_use_it(self):
        self.client.force_login(self.kamran)
        self.assertEqual(self.client.post(self.url, {'online': '1'}).status_code, 403)

    def test_a_visitor_is_sent_to_log_in(self):
        response = self.client.post(self.url, {'online': '1'})
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={self.url}")

    def test_get_is_not_allowed(self):
        self.client.force_login(self.rizwan)
        self.assertEqual(self.client.get(self.url).status_code, 405)


class AddressTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        build_world(cls)

    def setUp(self):
        self.client.force_login(self.hina)
        self.data = {'label': 'Home', 'line1': 'House 5, Street 2', 'city': 'Karachi', 'lat': '24.86', 'lng': '67.01'}

    def test_customers_see_only_their_own_addresses(self):
        response = self.client.get(reverse('accounts:addresses'))
        self.assertContains(response, 'no saved addresses')
        self.assertNotContains(response, 'House 1')  # Kamran's

    def test_the_first_address_becomes_the_default_and_the_second_does_not(self):
        self.client.post(reverse('accounts:address_add'), self.data)
        self.client.post(reverse('accounts:address_add'), {**self.data, 'label': 'Office'})
        defaults = dict(self.hina.addresses.values_list('label', 'is_default'))
        self.assertEqual(defaults, {'Home': True, 'Office': False})

    def test_making_another_address_the_default_switches_the_old_one_off(self):
        self.client.post(reverse('accounts:address_add'), self.data)
        self.client.post(reverse('accounts:address_add'), {**self.data, 'label': 'Office'})
        office = self.hina.addresses.get(label='Office')

        self.client.post(reverse('accounts:address_default', args=[office.pk]))

        self.assertEqual(list(self.hina.addresses.filter(is_default=True).values_list('label', flat=True)), ['Office'])

    def test_deleting_the_default_makes_the_oldest_remaining_one_the_default(self):
        self.client.post(reverse('accounts:address_add'), self.data)
        self.client.post(reverse('accounts:address_add'), {**self.data, 'label': 'Office'})
        home = self.hina.addresses.get(label='Home')

        self.client.post(reverse('accounts:address_delete', args=[home.pk]))

        self.assertEqual(list(self.hina.addresses.values_list('label', 'is_default')), [('Office', True)])

    def test_a_customer_can_edit_their_own_address(self):
        self.client.post(reverse('accounts:address_add'), self.data)
        address = self.hina.addresses.get()
        response = self.client.post(reverse('accounts:address_edit', args=[address.pk]), {**self.data, 'city': 'Lahore'})
        self.assertRedirects(response, reverse('accounts:addresses'))
        address.refresh_from_db()
        self.assertEqual(address.city, 'Lahore')

    def test_someone_elses_address_gives_404_everywhere(self):
        pk = self.kamran_address.pk
        self.assertEqual(self.client.get(reverse('accounts:address_edit', args=[pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('accounts:address_default', args=[pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('accounts:address_delete', args=[pk])).status_code, 404)
        self.assertTrue(Address.objects.filter(pk=pk).exists())

    def test_a_latitude_out_of_range_is_rejected(self):
        response = self.client.post(reverse('accounts:address_add'), {**self.data, 'lat': '95'})
        self.assertContains(response, 'Latitude must be between -90 and 90.')
        self.assertFalse(self.hina.addresses.exists())

    def test_riders_cannot_open_the_address_pages(self):
        self.client.force_login(self.rizwan)
        self.assertEqual(self.client.get(reverse('accounts:addresses')).status_code, 403)

    def test_a_visitor_is_sent_to_log_in(self):
        self.client.logout()
        url = reverse('accounts:addresses')
        self.assertRedirects(self.client.get(url), f"{reverse('accounts:login')}?next={url}")

    def test_delete_needs_a_post(self):
        url = reverse('accounts:address_delete', args=[self.kamran_address.pk])
        self.client.force_login(self.kamran)
        self.assertEqual(self.client.get(url).status_code, 405)


class RiderAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        build_world(cls)

    def test_an_admin_can_verify_riders_from_the_list(self):
        self.client.force_login(self.superuser)
        self.client.post(reverse('admin:accounts_rider_changelist'), {
            'action': 'verify', '_selected_action': [self.rizwan_rider.pk],
        })
        self.rizwan_rider.refresh_from_db()
        self.assertEqual(self.rizwan_rider.verification_status, Rider.VerificationStatus.VERIFIED)

    def test_rejecting_a_rider_also_takes_them_offline(self):
        Rider.objects.filter(pk=self.rizwan_rider.pk).update(verification_status='verified', is_online=True)
        self.client.force_login(self.superuser)
        self.client.post(reverse('admin:accounts_rider_changelist'), {
            'action': 'reject', '_selected_action': [self.rizwan_rider.pk],
        })
        self.rizwan_rider.refresh_from_db()
        self.assertEqual(self.rizwan_rider.verification_status, Rider.VerificationStatus.REJECTED)
        self.assertFalse(self.rizwan_rider.is_online)
