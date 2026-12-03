from dataclasses import dataclass


@dataclass
class ModelVersionViewDTO:
    llm_version: str
    pre_diagnosis_version: str

    @classmethod
    def fromDict(cls, data: dict) -> "ModelVersionViewDTO":
        model = data.get("model") or data
        return cls(
            llm_version=str(model["llm_version"]),
            pre_diagnosis_version=str(model["pre_diagnosis_version"]),
        )

    def toDict(self) -> dict:
        return {
            "llm_version": self.llm_version,
            "pre_diagnosis_version": self.pre_diagnosis_version,
        }
