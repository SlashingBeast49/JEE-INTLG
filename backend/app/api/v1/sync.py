from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_user
from app.core.database import get_db
from app.models.auth import User
from app.models.intelligence import StudentWorkspaceState

router = APIRouter(prefix="/sync", tags=["Cloud Workspace Sync"])


class WorkspaceSyncPayload(BaseModel):
    workspace_json: dict[str, Any] = Field(default_factory=dict)


@router.get("/state")
def get_workspace_state(db: Session = Depends(get_db), user: User = Depends(require_user)):
    row = db.execute(
        select(StudentWorkspaceState).where(StudentWorkspaceState.user_id == user.id)
    ).scalar_one_or_none()
    if row is None:
        return {
            "exists": False,
            "workspace_json": {},
            "updated_at": None,
        }
    return {
        "exists": True,
        "workspace_json": row.workspace_json,
        "updated_at": row.updated_at.isoformat(),
    }


@router.put("/state")
def put_workspace_state(
    payload: WorkspaceSyncPayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    row = db.execute(
        select(StudentWorkspaceState).where(StudentWorkspaceState.user_id == user.id)
    ).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if row is None:
        row = StudentWorkspaceState(
            user_id=user.id,
            workspace_json=payload.workspace_json,
            updated_at=now,
        )
        db.add(row)
    else:
        row.workspace_json = payload.workspace_json
        row.updated_at = now
    db.commit()
    db.refresh(row)
    return {
        "synced": True,
        "updated_at": row.updated_at.isoformat(),
    }
