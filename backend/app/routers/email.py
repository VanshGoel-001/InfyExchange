from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.services.digest import user_id_from_token
from app.services.rate_limit import client_key, code_limiter


router = APIRouter(
    prefix="/api/email",
    tags=["Email"],
)


class UnsubscribeRequest(BaseModel):
    token: str = Field(min_length=3, max_length=80)


@router.post("/unsubscribe")
def unsubscribe(
    data: UnsubscribeRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Stop the daily digest from the link in the email. No login: the signed token names the member.

    It is a POST made by a button on the site, so mail scanners that open links cannot unsubscribe anyone.
    """

    code_limiter.enforce(
        client_key(request, "unsubscribe"),
        "Too many attempts. Please try again later.",
    )

    user_id = user_id_from_token(data.token)
    user = db.get(User, user_id) if user_id is not None else None

    if user is None:
        raise HTTPException(
            status_code=400,
            detail="This link is not valid. You can turn the emails off from your profile.",
        )

    if user.digest_opt_in:
        user.digest_opt_in = False
        db.commit()

    return {"message": "You will no longer get the daily email."}
