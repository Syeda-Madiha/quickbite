"""Tests for customer signup, login and logout.

Run them with:  python manage.py test accounts

Django creates a separate, empty test database for this, and deletes it at
the end, so your real data is never touched. Each test also runs inside a
transaction that is rolled back afterwards, so tests can't affect each other.
"""

from django.test import TestCase
from django.urls import reverse

from .models import Role, User

PASSWORD = 'Biryani-2026!'


def logged_in_user_id(client):
    """The id of the user this test client is logged in as, or None.

    When someone logs in, Django stores their id in the session under '_auth_user_id'.
    """
    user_id = client.session.get('_auth_user_id')
    return int(user_id) if user_id else None


class SignupTests(TestCase):
    def setUp(self):
        self.url = reverse('accounts:signup')
        self.valid_data = {
            'name': 'Ayesha Khan',
            'phone': '+923001112233',
            'password1': PASSWORD,
            'password2': PASSWORD,
        }

    def test_signup_page_loads(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'accounts/signup.html')

    def test_valid_signup_creates_a_customer_with_the_customer_role(self):
        response = self.client.post(self.url, self.valid_data)

        self.assertRedirects(response, reverse('home'))
        user = User.objects.get(phone='+923001112233')
        self.assertEqual(user.name, 'Ayesha Khan')
        self.assertEqual(user.user_type, User.UserType.CUSTOMER)
        self.assertEqual(list(user.groups.values_list('name', flat=True)), ['Customer'])
        # The password is saved as a hash, and it still works for logging in.
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))

    def test_valid_signup_logs_the_new_customer_in(self):
        self.client.post(self.url, self.valid_data)

        user = User.objects.get(phone='+923001112233')
        self.assertEqual(logged_in_user_id(self.client), user.pk)

    def test_valid_signup_shows_a_welcome_message_once(self):
        response = self.client.post(self.url, self.valid_data, follow=True)
        self.assertContains(response, 'Welcome to QuickBite, Ayesha Khan!')

        # Messages are shown once, so the next page doesn't have it.
        response = self.client.get(reverse('home'))
        self.assertNotContains(response, 'Welcome to QuickBite, Ayesha Khan!')

    def test_signup_rejects_a_badly_formatted_phone(self):
        for bad_phone in ['03001112233', '+92300111223', '+924001112233', 'hello']:
            with self.subTest(phone=bad_phone):
                response = self.client.post(self.url, {**self.valid_data, 'phone': bad_phone})

                self.assertEqual(response.status_code, 200)  # form shown again, not redirected
                self.assertFormError(response.context['form'], 'phone', 'Enter the number as +923XXXXXXXXX.')
        self.assertFalse(User.objects.exists())

    def test_signup_rejects_a_phone_that_is_already_taken(self):
        User.objects.create_user('+923001112233', PASSWORD, name='Someone Else', user_type='customer')

        response = self.client.post(self.url, self.valid_data)

        self.assertEqual(response.status_code, 200)
        self.assertFormError(
            response.context['form'], 'phone',
            'An account with this phone number already exists. Try logging in.',
        )
        self.assertEqual(User.objects.count(), 1)
        self.assertIsNone(logged_in_user_id(self.client))

    def test_signup_rejects_passwords_that_do_not_match(self):
        response = self.client.post(self.url, {**self.valid_data, 'password2': 'Something-else-99'})

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].has_error('password2'))
        self.assertFalse(User.objects.exists())

    def test_signup_rejects_a_weak_password(self):
        response = self.client.post(self.url, {**self.valid_data, 'password1': '12345', 'password2': '12345'})

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].has_error('password2'))
        self.assertFalse(User.objects.exists())

    def test_visitor_cannot_make_themselves_an_admin(self):
        # A visitor could add extra fields to the POST request with browser dev tools.
        # The form only accepts name, phone and passwords, so these are ignored.
        self.client.post(self.url, {**self.valid_data, 'user_type': 'admin', 'is_staff': 'on', 'is_superuser': 'on'})

        user = User.objects.get(phone='+923001112233')
        self.assertEqual(user.user_type, User.UserType.CUSTOMER)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_signup_adds_the_role_made_by_the_migration(self):
        existing_role = Role.objects.get(name=Role.CUSTOMER)

        self.client.post(self.url, self.valid_data)

        self.assertEqual(Role.objects.filter(name=Role.CUSTOMER).count(), 1)  # no second copy made
        user = User.objects.get(phone='+923001112233')
        self.assertEqual(user.groups.get().pk, existing_role.pk)

    def test_logged_in_user_is_sent_away_from_signup(self):
        user = User.objects.create_user('+923001112233', PASSWORD, name='Ayesha Khan', user_type='customer')
        self.client.force_login(user)

        response = self.client.get(self.url)

        self.assertRedirects(response, reverse('home'))


class RoleTests(TestCase):
    def test_the_five_roles_exist_on_a_new_database(self):
        # The test database starts empty, so these rows can only come from the migrations.
        self.assertCountEqual(
            Role.objects.values_list('name', flat=True),
            [Role.CUSTOMER, Role.RESTAURANT_OWNER, Role.RESTAURANT_STAFF, Role.RIDER, Role.ADMIN],
        )


class LoginLogoutTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # Runs once for the whole class (faster than once per test).
        cls.user = User.objects.create_user('+923001112233', PASSWORD, name='Ayesha Khan', user_type='customer')

    def setUp(self):
        self.login_url = reverse('accounts:login')
        self.logout_url = reverse('accounts:logout')

    def test_login_page_loads(self):
        response = self.client.get(self.login_url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'accounts/login.html')

    def test_login_with_the_right_password(self):
        # Django's login form always calls the login field 'username',
        # even though our users log in with their phone number.
        response = self.client.post(self.login_url, {'username': '+923001112233', 'password': PASSWORD})

        self.assertRedirects(response, reverse('home'))
        self.assertEqual(logged_in_user_id(self.client), self.user.pk)

    def test_login_with_a_wrong_password(self):
        response = self.client.post(self.login_url, {'username': '+923001112233', 'password': 'wrong-password'})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Please enter a correct phone and password')
        self.assertIsNone(logged_in_user_id(self.client))

    def test_login_goes_back_to_the_next_page(self):
        response = self.client.post(
            self.login_url,
            {'username': '+923001112233', 'password': PASSWORD, 'next': '/admin/'},
        )

        self.assertRedirects(response, '/admin/', fetch_redirect_response=False)

    def test_blocked_user_cannot_log_in(self):
        self.user.status = User.Status.BLOCKED
        self.user.save()

        response = self.client.post(self.login_url, {'username': '+923001112233', 'password': PASSWORD})

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(logged_in_user_id(self.client))

    def test_logout_with_a_plain_link_is_refused(self):
        self.client.force_login(self.user)

        response = self.client.get(self.logout_url)

        self.assertEqual(response.status_code, 405)  # 405 = "method not allowed"
        self.assertEqual(logged_in_user_id(self.client), self.user.pk)

    def test_logout_with_the_button_logs_out(self):
        self.client.force_login(self.user)

        response = self.client.post(self.logout_url)

        self.assertRedirects(response, reverse('home'))
        self.assertIsNone(logged_in_user_id(self.client))


class HomePageTests(TestCase):
    def test_visitor_sees_signup_and_login_links(self):
        response = self.client.get(reverse('home'))

        self.assertContains(response, reverse('accounts:signup'))
        self.assertContains(response, reverse('accounts:login'))
        self.assertNotContains(response, 'Log out')

    def test_logged_in_customer_is_greeted_by_name(self):
        user = User.objects.create_user('+923001112233', PASSWORD, name='Ayesha Khan', user_type='customer')
        self.client.force_login(user)

        response = self.client.get(reverse('home'))

        self.assertContains(response, 'Hi Ayesha Khan, what are you craving today?')
        self.assertContains(response, 'Log out')
