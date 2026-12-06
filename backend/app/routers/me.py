import io
import secrets
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import get_settings
from app.deps import DB, CurrentUser
from app.schemas.user import MeOut, MeUpdate
from app.services import rating
from app.services.age import community_access
from app.services.people import build_me

router = APIRouter(prefix="/me", tags=["profile"])

AVATAR_SIZE = 512
# Файл в 5 МБ может «раскрыться» в сотни мегабайт памяти (картинка 10000×10000 из одного цвета весит
# почти ничего), поэтому размер в пикселях проверяем до разбора. Обычное фото с телефона — 12–16 Мпикс.
MAX_AVATAR_PIXELS = 25_000_000


def _avatars_dir() -> Path:
    path = Path(get_settings().media_dir) / "avatars"
    path.mkdir(parents=True, exist_ok=True)
    return path


@router.get("", response_model=MeOut)
def get_me(user: CurrentUser, db: DB):
    return build_me(db, user)


@router.patch("", response_model=MeOut)
def update_me(data: MeUpdate, user: CurrentUser, db: DB):
    fields = data.model_dump(exclude_unset=True)
    if "name" in fields and fields["name"] is None:
        raise HTTPException(status_code=422, detail="Имя не может быть пустым")
    for key in ("timezone", "is_public"):  # у этих полей пустого значения нет
        if fields.get(key) is None:
            fields.pop(key, None)
    for key, value in fields.items():
        setattr(user, key, value)
    if user.is_public and community_access(user) != "ok":
        db.rollback()
        raise HTTPException(
            status_code=422,
            detail="Чтобы участвовать в общем рейтинге, укажите дату рождения: раздел доступен с 12 лет",
        )
    db.commit()
    if "is_public" in fields or "birth_date" in fields:
        rating.clear_cache()
    return build_me(db, user)


@router.post("/avatar", response_model=MeOut)
def upload_avatar(file: UploadFile, user: CurrentUser, db: DB):
    """Принимает картинку, перекодирует в JPEG не больше 512 px: чужие файлы не сохраняем."""
    limit = get_settings().max_avatar_mb * 1024 * 1024
    raw = file.file.read(limit + 1)
    if len(raw) > limit:
        raise HTTPException(status_code=413, detail="Файл слишком большой")
    try:
        image = Image.open(io.BytesIO(raw))
        if image.width * image.height > MAX_AVATAR_PIXELS:
            raise HTTPException(status_code=400, detail="Изображение слишком большое: выберите фото поменьше")
        image.draft("RGB", (AVATAR_SIZE * 2, AVATAR_SIZE * 2))  # JPEG раскрываем сразу в уменьшенном виде
        image.load()
        image = ImageOps.exif_transpose(image)
        image = ImageOps.fit(image.convert("RGB"), (AVATAR_SIZE, AVATAR_SIZE))
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(status_code=400, detail="Не удалось прочитать изображение") from None

    directory = _avatars_dir()
    filename = f"{user.id}-{secrets.token_hex(6)}.jpg"
    image.save(directory / filename, format="JPEG", quality=85)

    if user.avatar_path:
        (directory / user.avatar_path).unlink(missing_ok=True)
    user.avatar_path = filename
    db.commit()
    return build_me(db, user)
