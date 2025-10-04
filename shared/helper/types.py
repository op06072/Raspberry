from typing import List, Dict, Any
from PyQt6.QtGui import QIcon
from pathlib import Path
from dataclasses import dataclass


@dataclass
class App:
    name: str
    icon: QIcon
    path: Path


@dataclass
class Group:
    name: str
    apps: List[App]
    icon: QIcon

    @classmethod
    def from_save(cls, data: Dict[str, Any]):
        return cls(
            name=data.get('name', ''),
            apps=data.get('apps', []),
            icon=QIcon()
        )

@dataclass
class GroupSave:
    name: str
    apps: List[Path]

    @classmethod
    def from_save(cls, data):
        return cls(
            name = data.get('name', ''),
            apps = list(map(Path, data.get('apps', []))),
        )

    def to_save(self):
        return {
            'name': self.name,
            'apps': list(map(str, self.apps)),
        }
