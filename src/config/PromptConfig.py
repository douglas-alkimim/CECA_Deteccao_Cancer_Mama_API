"""Versioned static prompt and shared output transport limits."""

import hashlib
from pathlib import Path


class PromptConfig:
    MAX_RESPONSE_BYTES = 32 * 1024
    MAX_SUMMARY_CHARS = 4000
    MAX_HEATMAP_DESCRIPTION_CHARS = 2000
    MAX_LIMITATIONS = 10
    MAX_LIMITATION_CHARS = 1000
    SUPPORTED_VERSIONS = ("v2", "v3")

    def loadPrompt(self, version: str = "v2") -> str:
        """V2 and V3 use external prompts; V1 stays the legacy local template."""
        if version not in self.SUPPORTED_VERSIONS:
            raise ValueError("prompt_config: unsupported prompt version")
        return (Path(__file__).resolve().parents[1] / "resources" / "prompts" / f"{version}.txt").read_text(encoding="utf-8")

    def getPromptHash(self, version: str = "v2") -> str:
        return hashlib.sha256(self.loadPrompt(version).encode("utf-8")).hexdigest()
