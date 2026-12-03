from dataclasses import dataclass


@dataclass
class AppUserDTO:
    id: str
    name: str
    image_base_url: str
    is_active: bool
