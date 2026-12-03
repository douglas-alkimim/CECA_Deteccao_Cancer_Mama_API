from dataclasses import dataclass


@dataclass
class AdminCreateUserDTO:
    name: str
    image_base_url: str
