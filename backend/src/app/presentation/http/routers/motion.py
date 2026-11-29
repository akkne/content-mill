from fastapi import APIRouter

from app.presentation.http.dependencies import CurrentUser

router = APIRouter(prefix="/api/v1")


@router.get("/motion/styles")
def styles(user: CurrentUser):
    return []


@router.get("/motion/reels")
def reel_formats(user: CurrentUser):
    return [
        {
            "id": "edit",
            "ru": {"title": "Монтаж по озвучке"},
            "en": {"title": "Narration-led edit"},
        }
    ]
