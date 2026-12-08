"""A concern: something about a draft that a person should look at before approving it."""
from dataclasses import asdict, dataclass


@dataclass
class Concern:
    oid: str
    code: str
    message: str
    row: str | None = None
    values: list | None = None

    def to_dict(self) -> dict:
        return asdict(self)
