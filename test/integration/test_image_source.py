from src.drivers.ImplePostgresImageStorageDriver import ImplePostgresImageStorageDriver
from src.dto.ResolveImagePathDriverDTO import ResolveImagePathDriverDTO
from test.drivers.test_ImplePostgresImageStorageDriver import addOwner, database, source


def test_owner_scoped_sources_and_inactive_owner(database, source):
    engine, url = database
    first = addOwner(engine, source)
    second = addOwner(engine, source + "/different")
    inactive = addOwner(engine, source, active=False)
    driver = ImplePostgresImageStorageDriver(url)
    first_result = driver.resolveImagePath(ResolveImagePathDriverDTO(first, 1))
    second_result = driver.resolveImagePath(ResolveImagePathDriverDTO(second, 1))
    inactive_result = driver.resolveImagePath(ResolveImagePathDriverDTO(inactive, 1))
    assert first_result.image_path == source + "/1"
    assert second_result.image_path == source + "/different/1"
    assert inactive_result.source_status == "unavailable"
    assert inactive_result.image_path == ""
