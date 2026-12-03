from dataclasses import dataclass, field, asdict, is_dataclass
from typing import Any, Iterator
import json
from enum import Enum

from idms.common.constants.constants import (
    INTENDED_USE
)


def _json_default(obj: Any) -> Any:
    if is_dataclass(obj) and not isinstance(obj, type):
        return asdict(obj)
    if isinstance(obj, Enum):
        return obj.value
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


@dataclass
class AVU:
    """We use this class in json2avu-library, it MUST have the interface of a dict with keys {a:, v:, u:}

    Raises:
        KeyError: _description_
        ValueError: _description_
        ValueError: _description_

    Returns:
        _type_: _description_
    """
    a: str
    v: str | None = ""
    u: str | None = ""
       
    def __getitem__(self, key: str) -> Any:
        try:
            return getattr(self, key)
        except AttributeError as exc:
            raise KeyError(key) from exc

    def get(self, key: str, default: Any = None) -> Any:
        return getattr(self, key, default)

    def keys(self) -> tuple[str, str, str]:
        return ("a", "v", "u")

    def __iter__(self) -> Iterator[str]:
        return iter(("a", "v", "u"))

    def items(self) -> tuple[tuple[str, Any], tuple[str, Any], tuple[str, Any]]:
        return (("a", self.a), ("v", self.v), ("u", self.u))

    def __contains__(self, key: object) -> bool:
        return key in ("a", "v", "u")

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_tuple(cls, item: tuple[str, ...] | list[str]) -> "AVU":
        if not item:
            raise ValueError("AVU tuple cannot be empty; expected at least attribute 'a'.")
        if len(item) > 3:
            raise ValueError(f"AVU tuple accepts at most 3 items (a, v, u), got {len(item)}.")
        a = item[0]
        v = item[1] if len(item) >= 2 else ""
        u = item[2] if len(item) == 3 else ""
        return cls(a=a, v=v, u=u)


@dataclass
class Namespace:
    identifier: str    
    uri: str | None = None
    schemapath: str | None = None
    intended_use: INTENDED_USE | None = None

    def __repr__(self) -> str:
        payload: dict[str, Any] = {
            "identifier": self.identifier,       
        }
        if self.uri:
            payload["uri"] = self.uri
        if self.schemapath:    
            payload["schemapath"] = self.schemapath
        if self.intended_use:    
            payload["intended_use"] = self.intended_use

        return json.dumps(payload, default=_json_default)