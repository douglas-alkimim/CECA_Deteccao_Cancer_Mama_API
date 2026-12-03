from dataclasses import dataclass


@dataclass
class ResolveImagePathDriverDTO:
    owner_id: str
    image_id: int
