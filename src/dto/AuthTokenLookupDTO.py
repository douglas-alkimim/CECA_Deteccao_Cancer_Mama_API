from dataclasses import dataclass


@dataclass
class AuthTokenLookupDTO:
    user_id: str
    user_name: str
    is_active: bool
