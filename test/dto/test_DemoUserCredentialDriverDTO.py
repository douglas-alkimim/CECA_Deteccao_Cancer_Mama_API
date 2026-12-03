from src.dto.DemoUserCredentialDriverDTO import DemoUserCredentialDriverDTO


def test_preserves_demo_credential_metadata_without_custom_serialization():
    dto = DemoUserCredentialDriverDTO("owner", "Demo", "demo", "argon-hash", True)

    assert dto.user_id == "owner"
    assert dto.password_hash == "argon-hash"
    assert dto.is_active is True
