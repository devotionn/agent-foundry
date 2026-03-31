"""Tests for auth module — role resolution and dependency behaviour."""
import pytest
from unittest.mock import patch

from apps.api.auth import get_role_for_key, _auth_enabled


class TestAuthDisabled:
    """When no keys are configured auth should be transparent."""

    def test_auth_disabled_when_no_keys(self):
        # Default settings have all keys empty → auth off
        assert _auth_enabled() is False

    def test_get_role_returns_admin_when_disabled(self):
        assert get_role_for_key(None) == "admin"
        assert get_role_for_key("any-random-key") == "admin"


class TestAuthEnabled:
    """Verify role resolution when keys are configured."""

    def _patch_keys(self, admin="admin-key", reviewer="rev-key", analyst="ana-key"):
        return (
            patch("apps.api.auth._admin_keys", return_value=frozenset([admin])),
            patch("apps.api.auth._analyst_keys", return_value=frozenset([analyst])),
            patch("apps.api.auth._reviewer_keys", return_value=frozenset([reviewer])),
            patch("apps.api.auth._auth_enabled", return_value=True),
        )

    def test_admin_key_resolves_to_admin(self):
        with patch("apps.api.auth._admin_keys", return_value=frozenset(["admin-key"])), \
             patch("apps.api.auth._analyst_keys", return_value=frozenset()), \
             patch("apps.api.auth._reviewer_keys", return_value=frozenset()), \
             patch("apps.api.auth._auth_enabled", return_value=True):
            assert get_role_for_key("admin-key") == "admin"

    def test_unknown_key_returns_none(self):
        with patch("apps.api.auth._admin_keys", return_value=frozenset(["admin-key"])), \
             patch("apps.api.auth._analyst_keys", return_value=frozenset()), \
             patch("apps.api.auth._reviewer_keys", return_value=frozenset()), \
             patch("apps.api.auth._auth_enabled", return_value=True):
            assert get_role_for_key("bad-key") is None

    def test_none_key_returns_none_when_auth_enabled(self):
        with patch("apps.api.auth._admin_keys", return_value=frozenset(["admin-key"])), \
             patch("apps.api.auth._analyst_keys", return_value=frozenset()), \
             patch("apps.api.auth._reviewer_keys", return_value=frozenset()), \
             patch("apps.api.auth._auth_enabled", return_value=True):
            assert get_role_for_key(None) is None
