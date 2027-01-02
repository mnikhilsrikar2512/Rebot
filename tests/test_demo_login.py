import pytest

from chatbot_api.config import settings
from chatbot_api.services.auth_service import AuthService


@pytest.fixture
def auth(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "development")
    service = AuthService()
    service._engine = None
    return service


def test_demo_account_signs_in_without_a_database(auth):
    user = auth.authenticate("tnt_demo", "John@test.local", "User@123")
    assert (user["user_id"], user["role"]) == ("2", "user")


@pytest.mark.parametrize(
    "tenant, email, password",
    [
        ("tnt_demo", "john@test.local", "wrong"),
        ("tnt_other", "john@test.local", "User@123"),
        ("tnt_demo", "nobody@test.local", "User@123"),
    ],
)
def test_demo_login_refuses_anything_else(auth, tenant, email, password):
    assert auth.authenticate(tenant, email, password) is None


@pytest.mark.parametrize("env", ["production", "staging"])
def test_demo_login_is_off_outside_development(auth, monkeypatch, env):
    monkeypatch.setattr(settings, "app_env", env)
    assert auth.authenticate("tnt_demo", "john@test.local", "User@123") is None
