"""Migration 101 (FS-100): a marketing item's picture is whole or absent. Runs in
the `db` fixture's transaction and is rolled back. The service paths are in
tests/api/test_marketing_picture.py."""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

pytestmark = pytest.mark.db

_SET = ("UPDATE marketing_material SET image_key = 'marketing/ab/x.png', image_thumb_key = 'marketing/ab/x-400.webp', "
        "image_content_type = 'image/png', image_sha256 = 'x', image_updated_at = now() WHERE code = 'MM-CAP'")


@pytest.mark.parametrize("column", ["image_key", "image_thumb_key", "image_content_type", "image_sha256",
                                    "image_updated_at"])
async def test_a_picture_is_all_five_columns_or_none(db: AsyncSession, column: str) -> None:
    await db.execute(text(_SET))
    async with db.begin_nested() as sp:
        with pytest.raises(DBAPIError, match="ck_marketing_material_image"):
            await db.execute(text(f"UPDATE marketing_material SET {column} = NULL WHERE code = 'MM-CAP'"))
        await sp.rollback()
    await db.execute(text("UPDATE marketing_material SET image_key = NULL, image_thumb_key = NULL, "
                          "image_content_type = NULL, image_sha256 = NULL, image_updated_at = NULL "
                          "WHERE code = 'MM-CAP'"))
