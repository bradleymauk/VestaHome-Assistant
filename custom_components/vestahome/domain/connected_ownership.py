"""Portable ownership metadata, distinct from display authors and role grants."""

import re
from dataclasses import dataclass
from typing import Self, TypedDict, cast

from .connected_access import group_identity


class OwnershipData(TypedDict):
    owner_group: str | None
    creator_computer: str | None
    private: bool
    lineage: str


@dataclass(frozen=True, slots=True, repr=False)
class Ownership:
    owner_group: str | None
    creator_computer: str | None
    private: bool
    lineage: str

    def __post_init__(self) -> None:
        if type(self.private) is not bool or not group_identity(self.lineage):
            raise ValueError("invalid_library_ownership")
        if self.owner_group is None:
            valid = self.creator_computer is None and not self.private
        else:
            valid = (
                group_identity(self.owner_group)
                and type(self.creator_computer) is str
                and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", self.creator_computer) is not None
            )
        if not valid:
            raise ValueError("invalid_library_ownership")

    @classmethod
    def from_data(cls, value: object) -> Self:
        if type(value) is not dict or set(cast(dict[object, object], value)) != {
            "owner_group",
            "creator_computer",
            "private",
            "lineage",
        }:
            raise ValueError("invalid_library_ownership")
        return cls(**cast(OwnershipData, value))

    def as_data(self) -> OwnershipData:
        return {
            "owner_group": self.owner_group,
            "creator_computer": self.creator_computer,
            "private": self.private,
            "lineage": self.lineage,
        }
