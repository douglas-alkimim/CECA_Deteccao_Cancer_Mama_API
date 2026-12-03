from unittest.mock import Mock

import pytest

from src.dto.AuthContextDTO import AuthContextDTO
from src.dto.CreateHistopathologyReportResponseServiceDTO import CreateHistopathologyReportResponseServiceDTO
from src.errors.DomainValidationError import DomainValidationError
from src.views.UploadHistopathologyReportView import UploadHistopathologyReportView


class Upload:
    content_type = "image/png"

    def __init__(self, chunks):
        self._chunks = iter(chunks)

    async def read(self, _size):
        return next(self._chunks, b"")


@pytest.mark.asyncio
async def test_streams_with_cap_and_maps_controller_result():
    controller = Mock(maxUploadBytes=8)
    controller.execute.return_value = CreateHistopathologyReportResponseServiceDTO(
        "report-id", "proc", {"llm_version": "v2", "pre_diagnosis_version": "v3"}, "default"
    )
    view = UploadHistopathologyReportView(controller)

    status, body = await view.post(
        Upload([b"abc", b"defgh"]),
        AuthContextDTO("owner", None, None, ["user"], "11111111-1111-4111-8111-111111111111"),
        format="default", llm_version="v2", pre_diagnosis_version="v3",
        correlation_id="correlation",
    )

    assert status == 202
    assert body["laudo_id"] == "report-id"
    dto = controller.execute.call_args.args[0]
    assert (dto.content, dto.content_type) == (b"abcdefgh", "image/png")
    assert controller.execute.call_args.args[1] == "owner"
    assert controller.execute.call_args.kwargs["web_session_id"] == "11111111-1111-4111-8111-111111111111"


@pytest.mark.asyncio
async def test_rejects_oversized_stream_before_controller():
    controller = Mock(maxUploadBytes=5)

    with pytest.raises(DomainValidationError) as failure:
        await UploadHistopathologyReportView(controller).post(
            Upload([b"abc", b"def"]), AuthContextDTO("owner", None, None, ["user"]),
            format="default", llm_version="v2", pre_diagnosis_version="v3",
        )

    assert failure.value.code == "upload_too_large"
    controller.execute.assert_not_called()
