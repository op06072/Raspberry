from __future__ import annotations
from typing import List, Dict, Any, overload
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

@dataclass
class MoveDirection:
    name: str

    @overload
    def __eq__(self, other: MoveDirection) -> bool: ...
    @overload
    def __eq__(self, other: str) -> bool: ...
    def __eq__(self, other: object) -> bool:
        if isinstance(other, MoveDirection):
            return self.name == other.name
        if isinstance(other, str):
            return self.name == other
        return NotImplemented


@dataclass
class Moving:
    prev: MoveDirection = MoveDirection("prev")
    next: MoveDirection = MoveDirection("next")
    up: MoveDirection = MoveDirection("up")
    down: MoveDirection = MoveDirection("down")
