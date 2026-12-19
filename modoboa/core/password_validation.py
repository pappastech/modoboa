"""Custom password validators."""

from django.contrib.auth import password_validation as django_validators
from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _, gettext_lazy, ngettext

from . import password_policy


class ComplexityValidator:
    """Check password contains at least a few things."""

    def __init__(self, upper=1, lower=1, digits=1, specials=1):
        self.upper = upper
        self.lower = lower
        self.digits = digits
        self.specials = specials

    def validate(self, password, user=None):
        special_characters = "~!@#$%^&*()_+{}\":;,'[]"
        condition = (
            self.digits > 0
            and sum(1 for char in password if char.isdigit()) < self.digits
        )
        if condition:
            raise ValidationError(
                ngettext(
                    "Password must contain at least {} digit.",
                    "Password must contain at least {} digits.",
                    self.digits,
                ).format(self.digits)
            )
        condition = (
            self.lower > 0
            and sum(1 for char in password if char.islower()) < self.lower
        )
        if condition:
            raise ValidationError(
                ngettext(
                    "Password must contain at least {} lowercase letter.",
                    "Password must contain at least {} lowercase letters.",
                    self.lower,
                ).format(self.lower)
            )
        condition = (
            self.upper > 0
            and sum(1 for char in password if char.isupper()) < self.upper
        )
        if condition:
            raise ValidationError(
                ngettext(
                    "Password must contain at least {} uppercase letter.",
                    "Password must contain at least {} uppercase letters.",
                    self.upper,
                ).format(self.upper)
            )
        condition = (
            self.specials > 0
            and sum(1 for char in password if char in special_characters)
            < self.specials
        )
        if condition:
            raise ValidationError(
                ngettext(
                    "Password must contain at least {} special character.",
                    "Password must contain at least {} special characters.",
                    self.specials,
                ).format(self.specials)
            )

    def get_help_text(self):
        return _(
            "Your password must contain a combination of different " "character types."
        )


# Validators driven by the password policy (Settings > Password policy). Use these
# in AUTH_PASSWORD_VALIDATORS instead of Django's and the static ComplexityValidator.


class PolicyMinimumLengthValidator(django_validators.MinimumLengthValidator):
    """Minimum length set in the settings."""

    def validate(self, password, user=None):
        self.min_length = password_policy.get("password_min_length")
        super().validate(password, user)

    def get_help_text(self):
        self.min_length = password_policy.get("password_min_length")
        return super().get_help_text()


class PolicyComplexityValidator:
    """Require the character types switched on in the settings."""

    CHECKS = (
        (
            "password_require_lowercase",
            str.islower,
            gettext_lazy("Password must contain at least one lowercase letter."),
        ),
        (
            "password_require_uppercase",
            str.isupper,
            gettext_lazy("Password must contain at least one uppercase letter."),
        ),
        (
            "password_require_digits",
            str.isdigit,
            gettext_lazy("Password must contain at least one digit."),
        ),
        (
            "password_require_special",
            password_policy.is_special,
            gettext_lazy(
                "Password must contain at least one special character "
                "(anything that is not a letter or a digit)."
            ),
        ),
    )

    def validate(self, password, user=None):
        errors = [
            str(message)
            for name, test, message in self.CHECKS
            if password_policy.get(name) and not any(test(char) for char in password)
        ]
        if errors:
            raise ValidationError(errors)

    def get_help_text(self):
        required = [
            str(message) for name, _test, message in self.CHECKS if password_policy.get(name)
        ]
        return " ".join(required)


class _Switchable:
    """Run a Django validator only while its switch is on."""

    switch = ""

    def validate(self, password, user=None):
        if password_policy.get(self.switch):
            super().validate(password, user)

    def get_help_text(self):
        return super().get_help_text() if password_policy.get(self.switch) else ""


class PolicyCommonPasswordValidator(_Switchable, django_validators.CommonPasswordValidator):
    switch = "password_block_common"


class PolicyNumericPasswordValidator(_Switchable, django_validators.NumericPasswordValidator):
    switch = "password_block_numeric"


class PolicyUserAttributeSimilarityValidator(
    _Switchable, django_validators.UserAttributeSimilarityValidator
):
    switch = "password_block_similar"
