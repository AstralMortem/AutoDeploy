from dataclasses import dataclass


@dataclass(slots=True, frozen=True)
class Command:
    pass


@dataclass(slots=True, frozen=True)
class CommandResultDTO:
    pass
