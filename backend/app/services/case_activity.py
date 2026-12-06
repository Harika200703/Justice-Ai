
from sqlalchemy.orm import Session

from app.models import CaseActivity


def log_case_activity(
    db: Session,
    case_id: int,
    action: str,
    description: str = "",
    resource_type: str | None = None,
    resource_id: int | None = None,
):

    activity = CaseActivity(
        case_id=case_id,
        action=action,
        description=description,
        resource_type=resource_type,
        resource_id=resource_id,
    )

    db.add(activity)

    return activity
