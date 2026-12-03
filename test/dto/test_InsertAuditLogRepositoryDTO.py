from dataclasses import asdict

from src.dto.InsertAuditLogRepositoryDTO import InsertAuditLogRepositoryDTO


def test_audit_event_keeps_actor_action_target_and_small_details():
    details = {"status": "finish"}
    dto = InsertAuditLogRepositoryDTO(None, "laudo.stage_changed", "report", "report-id", details)

    assert asdict(dto) == {
        "actor_user_id": None, "action": "laudo.stage_changed", "target_type": "report",
        "target_id": "report-id", "details": details,
    }
