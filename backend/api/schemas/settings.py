"""Company settings (FS-036): one row per setting, its value and the rule for it."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt

# FS-102: a map of state code to whole rupees. StrictInt: "50000", 50000.0 and true
# would otherwise be coerced before the database could refuse them (EC-1)
SettingValue = str | int | list[str] | list[int] | dict[str, StrictInt]


class Setting(BaseModel):
    key: str
    kind: Literal["choice", "int", "roles", "bands", "slabs", "set", "staff_roles",
                  "state_amounts"] = Field(
        description="choice: one of `allowed`; int: a whole number in `min`..`max`; "
                    "roles: a list of role codes; bands: four whole numbers, zero or more, "
                    "strictly rising (FS-043); slabs: GST slabs as strings such as \"18\", "
                    "each a slab in force, none twice (FS-069); set: some of `allowed`, "
                    "none twice, shown as checkboxes; staff_roles: at least one staff role "
                    "code (FS-071); state_amounts: a map of state code (as GET "
                    "/territories?level=state gives it) to whole rupees, 0 to `max`; a "
                    "state not listed uses the setting the description names (FS-102).")
    value: SettingValue
    allowed: list[str] | None = Field(description="The choices, for a choice or a set setting.")
    min: int | None
    max: int | None
    description: str
    updated_at: str


class SettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    values: Annotated[dict[str, SettingValue], Field(
        min_length=1, description="Only the settings that change, by key.")]
