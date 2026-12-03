from dataclasses import dataclass


@dataclass
class ModelVersionExistsDriverDTO:
    version: str
    type: str
