"""AI assistant chat route (owner only)."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..database.connection import db
from ..services import assistant as assistant_service
from ..utils.deps import require_owner

router = APIRouter(prefix="/assistant", tags=["assistant"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


@router.post("/chat")
async def chat(body: ChatRequest, owner: dict = Depends(require_owner)):
    result = await assistant_service.answer(db, owner, body.message)
    return result
