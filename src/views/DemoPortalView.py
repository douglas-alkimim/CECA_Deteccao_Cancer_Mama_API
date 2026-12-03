from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import Response


class DemoPortalView:
    ASSETS = {
        "app.0436ef08.css": "text/css; charset=utf-8",
        "scores.0436ef08.css": "text/css; charset=utf-8",
        "portal-overrides.0436ef08.css": "text/css; charset=utf-8",
        "app.0436ef08.js": "text/javascript; charset=utf-8",
        "ifes-horizontal-cor.png": "image/png",
        "image-placeholder.svg": "image/svg+xml",
    }
    SECURITY_HEADERS = {
        "Content-Security-Policy": (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        ),
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
        "Cross-Origin-Opener-Policy": "same-origin",
    }

    def __init__(self, asset_root: str | Path | None = None) -> None:
        self._root = Path(asset_root or Path(__file__).with_name("web")).resolve()
        required = [self._root / "index.html", *(self._root / name for name in self.ASSETS)]
        if not self._root.is_dir() or any(not path.is_file() for path in required):
            raise ValueError("demo_portal_assets_unavailable")
        self.router = APIRouter(tags=["Portal"])
        self.router.add_api_route("/demo", self._index, methods=["GET"], include_in_schema=False)
        self.router.add_api_route(
            "/demo/assets/{asset_name}", self._asset, methods=["GET"], include_in_schema=False
        )

    def _headers(self, cache_control: str) -> dict[str, str]:
        return {**self.SECURITY_HEADERS, "Cache-Control": cache_control}

    def _index(self) -> Response:
        return Response(
            self._root.joinpath("index.html").read_bytes(),
            media_type="text/html; charset=utf-8",
            headers=self._headers("no-store"),
        )

    def _asset(self, asset_name: str) -> Response:
        media_type = self.ASSETS.get(asset_name)
        if media_type is None:
            return Response(status_code=404, headers=self._headers("no-store"))
        return Response(
            self._root.joinpath(asset_name).read_bytes(),
            media_type=media_type,
            headers=self._headers("public, max-age=31536000, immutable"),
        )
