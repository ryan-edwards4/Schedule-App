from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Task
from app.schemas import TaskRead

router = APIRouter(prefix="/tasks", tags=["tasks"])

DbSession = Annotated[Session, Depends(get_db)]

@router.get("", response_model=list[TaskRead])
def list_tasks(db: DbSession):
    query = select(Task).order_by(Task.id)
    return list(db.scalars(query))
