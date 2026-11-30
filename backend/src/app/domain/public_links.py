from typing import Literal

ObjectKind = Literal["project", "video", "node", "owner"]
PREFIX = {"project": "p", "video": "v", "node": "n", "owner": "u"}


def public_id(kind: ObjectKind, number: int) -> str:
    return f"{PREFIX[kind]}-{number:06d}"
