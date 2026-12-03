from unittest.mock import Mock

from src.services.PublishDemoCleanupService import PublishDemoCleanupService


SESSION_ID = "11111111-1111-1111-1111-111111111111"


def test_publishes_only_the_new_session_id_and_records_success():
    queue, telemetry = Mock(), Mock()
    service = PublishDemoCleanupService(queue, telemetry)

    assert service.publishSession(SESSION_ID) is True

    dto = queue.publishCleanupDemoSessionJob.call_args.args[0]
    assert dto.toDict() == {"session_id": SESSION_ID}
    assert telemetry.recordEvent.call_args.args[0].event == "demo.cleanup_published"
    assert telemetry.observeMetric.call_args.args[0].name == "demo_cleanup_jobs_published_total"


def test_publication_failure_is_observable_and_does_not_escape():
    queue, telemetry = Mock(), Mock()
    queue.publishCleanupDemoSessionJob.side_effect = RuntimeError("PRIVATE_BROKER")
    service = PublishDemoCleanupService(queue, telemetry)

    assert service.publishSession(SESSION_ID) is False
    assert telemetry.recordEvent.call_args.args[0].event == "demo.cleanup_publish_failed"
    assert telemetry.observeMetric.call_args.args[0].name == "demo_cleanup_publish_failures_total"
