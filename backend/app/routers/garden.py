from fastapi import APIRouter, Query

from app.deps import DB, CurrentUser
from app.schemas.garden import GardenOut
from app.services.garden import build_garden

router = APIRouter(tags=["garden"])


@router.get("/garden", response_model=GardenOut)
def get_garden(user: CurrentUser, db: DB, partner_id: int | None = Query(default=None, ge=1, le=2_000_000_000)):
    """Садик на главном экране: прогресс двоих за сегодня и общая серия.

    Без partner_id берётся напарник, с которым больше всего общих привычек.
    """
    return build_garden(db, user, partner_id)
