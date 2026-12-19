"""Password policy settings."""

from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError
from django.urls import reverse

from modoboa.admin import factories as admin_factories
from modoboa.admin.lib import make_password
from modoboa.core import password_policy
from modoboa.lib.tests import ModoAPITestCase


def refused(password, user=None):
    try:
        password_validation.validate_password(password, user)
    except ValidationError as exc:
        return " ".join(exc.messages)
    return None


class PolicyTestCase(ModoAPITestCase):

    @classmethod
    def setUpTestData(cls):  # NOQA:N802
        super().setUpTestData()
        admin_factories.populate_database()

    def set(self, **values):
        for name, value in values.items():
            self.set_global_parameter(name, value, app="core")


class DefaultsTestCase(PolicyTestCase):
    """The defaults keep the rules of the stock configuration."""

    def test_defaults(self):
        self.assertIsNone(refused("Zebra5Mx"))
        self.assertIn("8 characters", refused("Zb5Mx"))
        self.assertIn("lowercase", refused("ABCDEF12"))
        self.assertIn("uppercase", refused("abcdef12"))
        self.assertIn("digit", refused("Abcdefgh"))
        # No special character required
        self.assertIsNone(refused("Zebra5Maple"))
        self.assertIn("common", refused("Password1"))
        self.assertIn("entirely numeric", refused("12345678901"))

    def test_default_values_are_exposed(self):
        url = reverse("v2:parameter-global-detail", args=["core"])
        params = self.client.get(url).json()["params"]
        for name, default in password_policy.DEFAULTS.items():
            self.assertEqual(params[name], default, name)


class PolicyChangesTestCase(PolicyTestCase):

    def test_min_length(self):
        self.set(password_min_length=12)
        self.assertIn("12 characters", refused("Zebra5Mx"))
        self.assertIsNone(refused("Zebra5Maple77"))
        self.set(password_min_length=6)
        self.assertIsNone(refused("Zebr5a"))

    def test_character_types(self):
        self.set(password_require_special=True)
        self.assertIn("special", refused("Zebra5Maple"))
        self.assertIsNone(refused("Zebra5-Maple"))
        self.assertIsNone(refused("Zebra5 Maple"))  # a space is a special character
        self.set(password_require_uppercase=False)
        self.assertIsNone(refused("zebra5-maple"))
        self.set(password_require_lowercase=False, password_require_uppercase=True)
        self.assertIsNone(refused("ZEBRA5-MAPLE"))
        self.set(password_require_digits=False)
        self.assertIsNone(refused("ZEBRA-MAPLE-X"))

    def test_all_errors_are_reported(self):
        message = refused("abcdefgh")
        self.assertIn("uppercase", message)
        self.assertIn("digit", message)

    def test_blocklists_can_be_switched_off(self):
        self.assertIn("common", refused("Password1"))
        self.set(password_block_common=False)
        self.assertIsNone(refused("Password1"))
        self.set(password_require_lowercase=False, password_require_uppercase=False)
        self.assertIn("numeric", refused("123456789012"))
        self.set(password_block_numeric=False)
        self.assertIsNone(refused("123456789012"))

    def test_similarity_can_be_switched_off(self):
        from modoboa.core.models import User

        user = User(username="alexander.hamilton@example.test", first_name="Alexander")
        self.assertIn("similar", refused("Alexander1", user))
        self.set(password_block_similar=False, password_block_common=False)
        self.assertIsNone(refused("Alexander1", user))

    def test_help_text_follows_the_policy(self):
        self.set(password_require_special=True, password_min_length=14)
        text = " ".join(password_validation.password_validators_help_texts())
        self.assertIn("14 characters", text)
        self.assertIn("special", text)


class RandomPasswordTestCase(PolicyTestCase):

    def test_random_passwords_follow_the_policy(self):
        self.set(
            password_min_length=20,
            password_require_special=True,
            allow_special_characters=False,
        )
        for _i in range(20):
            password = make_password()
            self.assertGreaterEqual(len(password), 20)
            self.assertTrue(any(password_policy.is_special(c) for c in password))
            self.assertIsNone(refused(password))

    def test_random_passwords_by_default(self):
        for _i in range(20):
            password = make_password()
            self.assertEqual(len(password), 8)
            self.assertIsNone(refused(password))


class SettingsApiTestCase(PolicyTestCase):

    def test_update_and_bounds(self):
        url = reverse("v2:parameter-global-detail", args=["core"])
        params = self.client.get(url).json()["params"]
        params.pop("password_scheme", None)  # dynamic choices, not under test
        for bad in (0, 129):
            resp = self.client.put(url, {**params, "password_min_length": bad}, format="json")
            self.assertEqual(resp.status_code, 400, bad)
        resp = self.client.put(
            url,
            {**params, "password_min_length": 14, "password_require_special": True},
            format="json",
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertIn("14 characters", refused("Zebra5Mx-x"))
        self.assertIn("special", refused("Abcdefghijkl12"))
