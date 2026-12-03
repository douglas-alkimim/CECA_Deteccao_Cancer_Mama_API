from dataclasses import asdict

from src.dto.AdminCreateTokenDTO import AdminCreateTokenDTO


def test_token_request_keeps_owner_reference_and_optional_label():
    dto = AdminCreateTokenDTO("synthetic-user", "worker token")

    assert asdict(dto) == {"user_id": "synthetic-user", "label": "worker token"}
    assert asdict(AdminCreateTokenDTO("synthetic-user"))["label"] is None
