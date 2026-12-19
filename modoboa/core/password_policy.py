"""Password policy, editable by super administrators (Settings > Password policy).

The defaults reproduce the rules of the stock configuration: 8 characters, a lowercase
letter, an uppercase letter and a digit, no special character required, common,
all-numeric and username-like passwords refused.
"""

import string

DEFAULTS = {
    "password_min_length": 8,
    "password_require_lowercase": True,
    "password_require_uppercase": True,
    "password_require_digits": True,
    "password_require_special": False,
    "password_block_common": True,
    "password_block_numeric": True,
    "password_block_similar": True,
}

# Characters used when a random password must contain a special character
SPECIAL_CHARACTERS = string.punctuation


def get(name):
    """Return the value of a policy parameter (the default when unavailable)."""
    from modoboa.parameters import tools as param_tools

    try:
        value = param_tools.get_global_parameter(name, app="core", raise_exception=False)
    except Exception:  # database not ready (migrations, first start)
        value = None
    return DEFAULTS[name] if value is None else value


def is_special(char: str) -> bool:
    """A special character is anything that is not a letter or a digit."""
    return not char.isalnum()
