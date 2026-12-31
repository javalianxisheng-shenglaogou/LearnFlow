"""联网搜索接口（内部/调试用，登录后可用）。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import User
from app.schemas.chat import SearchRequest, SearchResponse
from app.services import chat_service

router = APIRouter(prefix="/search", tags=["联网搜索"])


@router.post("", response_model=SearchResponse, summary="联网搜索（调试）")
def search(
    payload: SearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SearchResponse:
    return chat_service.search_web(db, payload.query.strip(), payload.top_k)
