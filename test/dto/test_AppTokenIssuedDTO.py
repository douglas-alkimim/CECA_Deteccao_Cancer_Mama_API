from dataclasses import asdict

from src.dto.AppTokenIssuedDTO import AppTokenIssuedDTO


def test_issued_token_dto_carries_one_time_secret_only_in_issuance_contract():
    dto = AppTokenIssuedDTO("token-id", "user-id", "synthetic-one-time-token", None)

    assert asdict(dto) == {
        "id": "token-id", "user_id": "user-id", "token": "synthetic-one-time-token", "label": None,
    }
