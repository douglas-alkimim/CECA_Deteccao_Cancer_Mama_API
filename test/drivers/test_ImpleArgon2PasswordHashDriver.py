from src.drivers.ImpleArgon2PasswordHashDriver import ImpleArgon2PasswordHashDriver


def test_argon2id_parameters_verification_and_rehash_detection():
    driver = ImpleArgon2PasswordHashDriver()

    encoded = driver.hashPassword("a sufficiently strong password")

    assert encoded.startswith("$argon2id$v=19$m=65536,t=3,p=2$")
    assert driver.verifyPassword("a sufficiently strong password", encoded) is True
    assert driver.verifyPassword("wrong password", encoded) is False
    assert driver.verifyPassword("password", "not-a-hash") is False
    assert driver.needsRehash(encoded) is False
    assert driver.needsRehash("not-a-hash") is True


def test_empty_password_is_rejected():
    driver = ImpleArgon2PasswordHashDriver()

    try:
        driver.hashPassword("")
    except ValueError as exc:
        assert str(exc) == "password_required"
    else:
        raise AssertionError("empty password must be rejected")
