import pytest

from docuai.accounts.passwords import WeakPasswordError, hash_password, verify_password


async def test_hash_is_argon2id_and_verifies() -> None:
    hashed = await hash_password("correct horse battery")
    assert hashed.startswith("$argon2id$")
    assert await verify_password(hashed, "correct horse battery")
    assert not await verify_password(hashed, "wrong horse battery")


async def test_unknown_user_never_verifies() -> None:
    assert not await verify_password(None, "docuai-timing-equaliser")


async def test_short_passwords_are_rejected() -> None:
    with pytest.raises(WeakPasswordError):
        await hash_password("short")


async def test_corrupt_hash_does_not_raise() -> None:
    assert not await verify_password("not-a-hash", "whatever password")
