from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import urlopen

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from src.drivers.InterImageStorageDriver import InterImageStorageDriver
from src.dto.ImagePathDriverDTO import ImagePathDriverDTO
from src.dto.ResolveImagePathDriverDTO import ResolveImagePathDriverDTO
from src.drivers.DockerHostUrl import rewriteLocalhostForDocker


class ImplePostgresImageStorageDriver(InterImageStorageDriver):
    def __init__(self, database_url: str) -> None:
        self._engine = create_engine(database_url, pool_pre_ping=True)

    def resolveImagePath(self, dto: ResolveImagePathDriverDTO) -> ImagePathDriverDTO:
        try:
            with self._engine.connect() as conn:
                row = conn.execute(
                    text("SELECT image_base_url FROM app_users "
                         "WHERE id = :owner_id AND is_active = true LIMIT 1"),
                    {"owner_id": dto.owner_id},
                ).first()
        except SQLAlchemyError:
            return ImagePathDriverDTO("", False, "unavailable", "image_source_unavailable")

        if row is None or not row[0]:
            return ImagePathDriverDTO("", False, "unavailable", "image_source_unavailable")
        try:
            base = rewriteLocalhostForDocker(str(row[0]))
            parsed = urlsplit(base)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.fragment:
                raise ValueError("Invalid image source")
            # Accessing port also validates malformed netlocs before the request.
            _ = parsed.port
            image_url = urlunsplit((parsed.scheme, parsed.netloc,
                                    f"{parsed.path.rstrip('/')}/{dto.image_id}",
                                    parsed.query, ""))
            with urlopen(image_url, timeout=5) as response:
                if 200 <= response.status < 300:
                    return ImagePathDriverDTO(image_url, True, "available", None,
                                              response.headers.get_content_type())
        except HTTPError as exc:
            if exc.code == 404:
                return ImagePathDriverDTO("", False, "missing", "image_not_found")
        except (OSError, URLError, ValueError):
            pass
        return ImagePathDriverDTO("", False, "unavailable", "image_source_unavailable")
