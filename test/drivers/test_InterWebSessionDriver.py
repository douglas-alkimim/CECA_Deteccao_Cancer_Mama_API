import inspect

from src.drivers.InterWebSessionDriver import InterWebSessionDriver


def test_contract_is_abstract_and_covers_user_and_session_lifecycle():
    assert inspect.isabstract(InterWebSessionDriver)
    assert InterWebSessionDriver.__abstractmethods__ == {
        "findDemoUserByLogin", "updateDemoPasswordHash", "upsertDemoUser",
        "createWebSession", "findWebSession", "touchWebSession",
        "revokeWebSession", "revokeUserWebSessions",
    }
