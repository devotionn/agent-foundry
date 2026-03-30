"""
Unit tests for auth helpers.
"""
import hashlib
import pytest
from auth import _hash_key, make_actor_label


def test_hash_key_is_sha256():
    key = "sopagent_live_test123"
    expected = hashlib.sha256(key.encode()).hexdigest()
    assert _hash_key(key) == expected


def test_hash_key_deterministic():
    assert _hash_key("abc") == _hash_key("abc")


def test_hash_key_different_inputs():
    assert _hash_key("abc") != _hash_key("xyz")


def test_make_actor_label_none():
    assert make_actor_label(None) == "system"


def test_make_actor_label_operator():
    class FakeUser:
        role = "operator"
        api_key_hash = "abcd1234" + "x" * 56  # 64 char hash

    label = make_actor_label(FakeUser())
    assert label.startswith("operator:")
    assert len(label.split(":")[1]) == 4  # 4-char prefix


def test_make_actor_label_admin():
    class FakeUser:
        role = "admin"
        api_key_hash = "ff001234" + "x" * 56

    label = make_actor_label(FakeUser())
    assert label == "admin:ff00"
