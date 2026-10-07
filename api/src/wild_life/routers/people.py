"""Routes for people + contact photos."""

from pathlib import Path
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import Response
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life.config import settings
from wild_life.db.session import get_session
from wild_life.models.core import Area, Effort
from wild_life.models.owners import principal
from wild_life.models.people import Person
from wild_life.models.routines import Routine
from wild_life.models.tasks import Task
from wild_life.routers.crud import crud_router
from wild_life.schemas.people import (
    PersonCreate,
    PersonRead,
    PersonUpdate,
)

MAX_PHOTO_BYTES = 12 * 1024 * 1024


def _photo_path(person_id: UUID) -> Path:
    return settings.data_dir / "photos" / str(person_id)


def _sniff_image(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


router = APIRouter()

# Every column that names who answers for a row (`models.owners`).
_OWNER_COLUMNS = (
    (Task, ("accountable_owner_id", "responsible_id")),
    (Effort, ("accountable_owner_id", "responsible_lead_id")),
    (Area, ("accountable_owner_id", "responsible_lead_id")),
    (Routine, ("responsible_id",)),
)


async def _hand_back(session: AsyncSession, person_id: UUID) -> None:
    """Before a person goes, what they answered for comes back to the principal.

    Accountability and responsibility are never empty, so the foreign keys
    refuse a delete that would leave them so; this is the step that makes the
    delete possible. The principal cannot be deleted: everything defaults to
    them, and with no one to default to nothing could be created.
    """
    me = principal()
    if person_id == me:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="this is you — everything unassigned defaults to you, so you stay",
        )
    for model, columns in _OWNER_COLUMNS:
        for column in columns:
            await session.execute(
                update(model)
                .where(getattr(model, column) == person_id)
                .values({column: me})
            )


router.include_router(
    crud_router(
        prefix="/people",
        tag="people",
        model=Person,
        create_schema=PersonCreate,
        read_schema=PersonRead,
        update_schema=PersonUpdate,
        order_by=Person.name,
        on_delete=_hand_back,
    )
)

nested = APIRouter(prefix="/people", tags=["people"])


@nested.get("/{person_id}/photo")
async def get_person_photo(person_id: UUID) -> Response:
    """Return the person's contact photo bytes (bearer-protected)."""
    path = _photo_path(person_id)
    if not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No photo")
    data = path.read_bytes()
    media = _sniff_image(data) or "application/octet-stream"
    return Response(content=data, media_type=media)


@nested.post("/{person_id}/photo", response_model=PersonRead)
async def upload_person_photo(
    person_id: UUID,
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
) -> Person:
    """Upload/replace a person's contact photo."""
    person = await session.get(Person, person_id)
    if person is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Person not found")
    data = await file.read()
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Too large"
        )
    if _sniff_image(data) is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Not a supported image (jpeg/png/gif/webp)",
        )
    path = _photo_path(person_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    person.photo_url = f"/people/{person_id}/photo"
    await session.flush()
    await session.refresh(person)
    return person


@nested.delete("/{person_id}/photo", status_code=status.HTTP_204_NO_CONTENT)
async def delete_person_photo(
    person_id: UUID, session: AsyncSession = Depends(get_session)
) -> None:
    """Remove a person's contact photo."""
    person = await session.get(Person, person_id)
    if person is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Person not found")
    _photo_path(person_id).unlink(missing_ok=True)
    person.photo_url = None
    await session.flush()


router.include_router(nested)
