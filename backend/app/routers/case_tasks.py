from datetime import date, datetime, time, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import CaseRecord, CaseTask, User
from app.security import get_current_user
from app.services.case_activity import log_case_activity


router = APIRouter(
    prefix="/api/case-tasks",
    tags=["Case Tasks"]
)

Priority = Literal["Low", "Medium", "High", "Urgent"]

TaskStatus = Literal["Pending", "In Progress", "Completed"]

IST = timezone(timedelta(hours=5, minutes=30))


# REQUEST SCHEMAS

class TaskRequest(BaseModel):

    title: str = Field(min_length=1, max_length=200)

    description: str = Field(
        default="",
        max_length=10000
    )

    priority: Priority = "Medium"

    status: TaskStatus = "Pending"

    assigned_to: str | None = Field(
        default=None,
        max_length=200
    )

    due_date: date | None = None


class StatusRequest(BaseModel):

    status: TaskStatus


# DATE HELPERS

def utcnow():

    return datetime.now(timezone.utc).replace(
        tzinfo=None
    )


def today():

    return datetime.now(IST).date()


def iso(value):

    return value.isoformat() + "Z" if value else None


# CASE OWNERSHIP

def get_owned_case(case_id, user, db):

    case = db.query(CaseRecord).filter(
        CaseRecord.id == case_id,
        CaseRecord.owner_id == user.id,
    ).first()

    if case is None:

        raise HTTPException(
            404,
            "Case not found."
        )

    return case


# TASK OWNERSHIP

def get_task(case_id, task_id, user, db):

    get_owned_case(case_id, user, db)

    task = db.query(CaseTask).filter(
        CaseTask.id == task_id,
        CaseTask.case_id == case_id,
    ).first()

    if task is None:

        raise HTTPException(
            404,
            "Task not found."
        )

    return task


# SERIALIZE TASK

def serialize(task, current_date=None):

    current_date = current_date or today()

    due = task.due_date.date() if task.due_date else None

    completed = task.status == "Completed"

    return {
        "id": task.id,
        "case_id": task.case_id,
        "title": task.title,
        "description": task.description or "",
        "priority": task.priority,
        "status": task.status,
        "assigned_to": task.assigned_to,
        "due_date": due.isoformat() if due else None,
        "completed_at": iso(task.completed_at),
        "created_at": iso(task.created_at),
        "updated_at": iso(task.updated_at),

        "is_overdue": bool(
            due and
            due < current_date and
            not completed
        ),

        "is_upcoming": bool(
            due and
            current_date <= due <= current_date + timedelta(days=7)
            and not completed
        ),
    }


# UPDATE TASK STATUS

def set_status(task, status):

    if status == "Completed":

        if (
            task.status != "Completed"
            or task.completed_at is None
        ):

            task.completed_at = utcnow()

    else:

        task.completed_at = None

    task.status = status

    task.updated_at = utcnow()


# APPLY TASK INFORMATION

def apply_task(task, payload):

    title = payload.title.strip()

    if not title:

        raise HTTPException(
            422,
            "Task title is required."
        )

    task.title = title

    task.description = payload.description.strip()

    task.priority = payload.priority

    task.assigned_to = (
        (payload.assigned_to or "").strip() or None
    )

    task.due_date = (
        datetime.combine(payload.due_date, time.min)
        if payload.due_date
        else None
    )

    set_status(task, payload.status)


# RECORD ACTIVITY

def activity(db, task, action, description=None):

    log_case_activity(
        db=db,
        case_id=task.case_id,
        action=action,
        description=description or ("Task: " + task.title),
        resource_type="task",
        resource_id=task.id,
    )


# SAVE TASK

def save(db, task):

    db.commit()

    db.refresh(task)

    return serialize(task)


# LIST CASE TASKS

@router.get("/{case_id}")
def list_tasks(
    case_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    get_owned_case(case_id, user, db)

    records = db.query(CaseTask).filter(
        CaseTask.case_id == case_id
    ).order_by(
        CaseTask.id.desc()
    ).all()

    current_date = today()

    tasks = [
        serialize(task, current_date)
        for task in records
    ]

    return {
        "tasks": tasks,
        "today": current_date.isoformat()
    }


# CREATE TASK

@router.post("/{case_id}", status_code=201)
def create_task(
    case_id: int,
    payload: TaskRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    get_owned_case(case_id, user, db)

    task = CaseTask(case_id=case_id)

    apply_task(task, payload)

    db.add(task)

    db.flush()

    activity(
        db,
        task,
        "Task Created"
    )

    return save(db, task)


# EDIT TASK

@router.put("/{case_id}/{task_id}")
def update_task(
    case_id: int,
    task_id: int,
    payload: TaskRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    task = get_task(
        case_id,
        task_id,
        user,
        db
    )

    old_status = task.status

    apply_task(task, payload)

    activity(
        db,
        task,
        "Task Updated"
    )

    if old_status != task.status:

        activity(
            db,
            task,
            "Task Status Changed",
            task.title + ": " +
            old_status + " -> " + task.status
        )

    return save(db, task)


# MARK COMPLETED OR REOPEN TASK

@router.patch("/{case_id}/{task_id}/status")
def change_status(
    case_id: int,
    task_id: int,
    payload: StatusRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    task = get_task(
        case_id,
        task_id,
        user,
        db
    )

    old_status = task.status

    if old_status == payload.status:

        return serialize(task)

    set_status(
        task,
        payload.status
    )

    activity(
        db,
        task,
        "Task Status Changed",
        task.title + ": " +
        old_status + " -> " + task.status
    )

    return save(db, task)


# DELETE TASK

@router.delete("/{case_id}/{task_id}")
def delete_task(
    case_id: int,
    task_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    task = get_task(
        case_id,
        task_id,
        user,
        db
    )

    activity(
        db,
        task,
        "Task Deleted"
    )

    db.delete(task)

    db.commit()

    return {
        "message": "Task deleted."
    }