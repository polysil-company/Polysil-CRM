# ruff: noqa: E501  (field notes and one-line figures)

"""Shapes for GET /usage (FS-111). Counts only: nothing here names a person."""

from __future__ import annotations

from pydantic import BaseModel, Field


class UsagePeak(BaseModel):
    people: int = Field(description="The most logins in use within the same 15 minutes.")
    at: str | None = Field(description="When those 15 minutes began, UTC. Null when nobody used it.")


class UsageType(BaseModel):
    type: str = Field(description="`staff` or `dealer`.")
    total_accounts: int
    active_users: int


class UsageDay(BaseModel):
    date: str = Field(description="An Indian calendar day.")
    total_accounts: int = Field(description="Accounts open at the end of the day.")
    active_users: int = Field(description="Different logins used on the day. Do not add these up: "
                                          "one login appears on many days.")
    peak_online: int


class UsageMonth(BaseModel):
    month: str = Field(description="YYYY-MM.")
    complete: bool = Field(description="True once every day of the month is saved. The month's "
                                       "numbers do not change after that. Bill only when true.")
    counted_to: str | None = Field(description="The last saved day of the month. Null when none is.")
    total_accounts: int = Field(description="Staff and dealer accounts open at the end of `counted_to`.")
    highest_accounts: int = Field(description="The most accounts open on any saved day of the month.")
    active_users: int = Field(description="Different logins that used the system at least once in the "
                                          "month, up to `counted_to`.")
    peak_online: UsagePeak
    by_type: list[UsageType]
    days: list[UsageDay]
