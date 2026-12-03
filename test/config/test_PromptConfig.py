import hashlib

import pytest

from src.config.PromptConfig import PromptConfig


def test_prompt_is_versioned_static_and_has_closed_output_contract():
    config = PromptConfig()
    prompt = config.loadPrompt("v2")
    assert config.getPromptHash() == hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    assert config.getPromptHash() == config.getPromptHash()
    for instruction in ("não recebeu", "não confiáveis", "não representam observações", "não substitui avaliação profissional",
                        "summary", "heatmap_description", "limitations", "unavailable", "Não utilize ferramentas"):
        assert instruction in prompt
    assert config.MAX_RESPONSE_BYTES == 32768
    assert config.MAX_SUMMARY_CHARS == 4000
    assert config.MAX_HEATMAP_DESCRIPTION_CHARS == 2000
    assert config.MAX_LIMITATIONS == 10
    assert config.MAX_LIMITATION_CHARS == 1000
    prompt_v3 = config.loadPrompt("v3")
    assert config.getPromptHash("v3") == hashlib.sha256(prompt_v3.encode("utf-8")).hexdigest()
    assert "clinical_summary" in prompt_v3 and "maior relevância relativa" in prompt_v3


@pytest.mark.parametrize("version", ["v1", "v4", "../v2", "", None])
def test_unsupported_or_path_like_versions_fail(version):
    with pytest.raises(ValueError, match="unsupported prompt version"):
        PromptConfig().loadPrompt(version)
