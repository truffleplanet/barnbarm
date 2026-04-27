from fastapi import Header, HTTPException

from app.models.auth import CurrentUser


async def get_current_user(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    x_user_role: str | None = Header(default=None, alias="X-User-Role"),
    x_user_email: str | None = Header(default=None, alias="X-User-Email"),
) -> CurrentUser:
    if x_user_id is None:
        raise HTTPException(status_code=401, detail="인증이 필요합니다.")
    return CurrentUser(user_id=int(x_user_id), role=x_user_role or "", email=x_user_email or "")
