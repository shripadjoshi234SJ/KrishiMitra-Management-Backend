"""Dashboard routes for owner and farmer roles."""
from fastapi import APIRouter, Depends

from ..database.connection import db
from ..services import dashboard as dashboard_service
from ..utils.deps import require_farmer, require_owner

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/owner")
async def owner_dashboard(owner: dict = Depends(require_owner)):
    return await dashboard_service.owner_dashboard(db, owner)


@router.get("/farmer")
async def farmer_dashboard(farmer: dict = Depends(require_farmer)):
    return await dashboard_service.farmer_dashboard(db, farmer)
