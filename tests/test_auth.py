import pytest
from pydantic import ValidationError

from babylanguage.api.schemas import RegisterIn


def register(password: str) -> RegisterIn:
    return RegisterIn(email="a@example.com", password=password, display_name="A")


@pytest.mark.parametrize("password", ["abcdef1!", "été 2024_", "密码密码密码1。"])
def test_password_accepted(password):
    assert register(password).password == password


@pytest.mark.parametrize("password", ["abcde1!", "abcdefg!", "abcdefg1", "abcdef 1", "éàüéàü12"])
def test_password_too_weak(password):
    with pytest.raises(ValidationError):
        register(password)
