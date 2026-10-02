"""Routes for Resource."""

from fastapi import APIRouter

from wild_life.models.knowledge import Resource
from wild_life.routers.crud import crud_router
from wild_life.schemas.knowledge import (
    ResourceCreate,
    ResourceRead,
    ResourceUpdate,
)

router = APIRouter()

router.include_router(
    crud_router(
        prefix="/resources",
        tag="resources",
        model=Resource,
        create_schema=ResourceCreate,
        read_schema=ResourceRead,
        update_schema=ResourceUpdate,
        order_by=Resource.title,
    )
)
