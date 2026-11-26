"""Authentication / authorization placeholder.

Plan §2: authorization is enforced at BOTH the API and the query layer.
- Student: own work only.
- Parent: their children's progress, reports, settings — not full transcripts by default.
- Support: account + billing, not learning content.
- Researchers: de-identified data only.

TODO: replace the dev principal with real auth (parent email/phone OTP; student credentials set by the parent).
"""
from dataclasses import dataclass
from typing import Literal

from fastapi import Header

Role = Literal["parent", "student", "support", "reviewer", "dev"]


@dataclass(frozen=True)
class Principal:
    role: Role
    family_id: str | None = None
    student_id: str | None = None


def current_principal(x_dev_role: str | None = Header(default=None)) -> Principal:
    # DEV ONLY. Every endpoint should check principal against the resource it touches.
    return Principal(role=(x_dev_role or "dev"))  # type: ignore[arg-type]
