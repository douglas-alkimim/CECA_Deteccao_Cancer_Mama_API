from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from src.drivers.InterPasswordHashDriver import InterPasswordHashDriver


class ImpleArgon2PasswordHashDriver(InterPasswordHashDriver):
    def __init__(self) -> None:
        self._hasher = PasswordHasher(
            time_cost=3,
            memory_cost=65536,
            parallelism=2,
            hash_len=32,
            salt_len=16,
            type=Type.ID,
        )

    def hashPassword(self, password: str) -> str:
        if not isinstance(password, str) or not password:
            raise ValueError("password_required")
        return self._hasher.hash(password)

    def verifyPassword(self, password: str, encoded_hash: str) -> bool:
        try:
            return bool(self._hasher.verify(encoded_hash, password))
        except (InvalidHashError, VerificationError, VerifyMismatchError, TypeError):
            return False

    def needsRehash(self, encoded_hash: str) -> bool:
        try:
            return self._hasher.check_needs_rehash(encoded_hash)
        except (InvalidHashError, TypeError):
            return True

