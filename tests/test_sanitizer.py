from __future__ import annotations

from aegon.services.sanitizer import Sanitizer


def test_placeholders_are_stable_and_reversible() -> None:
    sanitizer = Sanitizer()
    source = (
        "owner alice@example.com calls 10.0.0.12 and alice@example.com; "
        'api_key = "very-secret-value"'
    )
    result = sanitizer.sanitize(source)
    assert "alice@example.com" not in result.text
    assert "10.0.0.12" not in result.text
    assert "very-secret-value" not in result.text
    assert result.text.count("[[EMAIL_1]]") == 2
    assert result.by_type["EMAIL"] == 1
    assert result.by_type["PRIVATE_IPV4"] == 1
    assert result.by_type["QUOTED_SECRET"] == 1
    assert result.restore(result.text) == source


def test_provider_tokens_and_private_keys() -> None:
    sanitizer = Sanitizer()
    source = (
        "AKIAABCDEFGHIJKLMNOP\n"
        "Authorization: Bearer abcdefghijklmnopqrstuvwxyz\n"
        "-----BEGIN RSA PRIVATE KEY-----\nMIIE\n-----END RSA PRIVATE KEY-----\n"
    )
    result = sanitizer.sanitize(source)
    assert "AKIAABCDEFGHIJKLMNOP" not in result.text
    assert "abcdefghijklmnopqrstuvwxyz" not in result.text
    assert "MIIE" not in result.text
    assert result.restore(result.text) == source


def test_public_ip_and_version_strings_are_preserved() -> None:
    sanitizer = Sanitizer()
    source = "deploy 203.0.113.7 with version 1.2.3.4"
    result = sanitizer.sanitize(source)
    assert result.text == source
    assert result.total == 0


def test_reference_style_values_are_not_redacted() -> None:
    sanitizer = Sanitizer()
    source = 'api_key = "${API_KEY}"\npassword = "{{ vault_password }}"'
    result = sanitizer.sanitize(source)
    assert "${API_KEY}" in result.text
    assert "{{ vault_password }}" in result.text


def test_restore_object() -> None:
    sanitizer = Sanitizer()
    result = sanitizer.sanitize("mail alice@example.com")
    payload = {"items": [{"summary": "mail [[EMAIL_1]]"}], "n": 1}
    restored = result.restore_obj(payload)
    assert restored["items"][0]["summary"] == "mail alice@example.com"
    assert restored["n"] == 1
