from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import get_settings
from app.api.schemas import SettingsOut
from app.config import Settings

router = APIRouter()


@router.get("/settings")
def read_settings(settings: Annotated[Settings, Depends(get_settings)]) -> SettingsOut:
    return SettingsOut(llm_enabled=settings.llm_enabled, llm_model=settings.openrouter_model)
