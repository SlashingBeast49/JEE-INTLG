from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_user
from app.core.database import get_db
from app.models.auth import User
from app.models.intelligence import MentorConversation, MentorMessage
from app.services.ai_orchestrator import generate_mentor_reply
from app.services.analytics_engine import build_mentor_context

router = APIRouter(prefix="/mentor", tags=["Personal AI Mentor"])


class CreateConversationRequest(BaseModel):
    title: str = Field(default="Study Mentor Session", min_length=2, max_length=180)


class SendMessageRequest(BaseModel):
    content: str = Field(min_length=2, max_length=2000)


@router.get("/conversations")
def list_conversations(db: Session = Depends(get_db), user: User = Depends(require_user)):
    rows = db.execute(
        select(MentorConversation)
        .options(selectinload(MentorConversation.messages))
        .where(MentorConversation.user_id == user.id)
        .order_by(desc(MentorConversation.updated_at))
        .limit(20)
    ).scalars().all()
    return [
        {
            "id": c.id,
            "title": c.title,
            "message_count": len(c.messages),
            "updated_at": c.updated_at.isoformat(),
        }
        for c in rows
    ]


@router.post("/conversations")
def create_conversation(
    payload: CreateConversationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    conv = MentorConversation(user_id=user.id, title=payload.title.strip())
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return {"id": conv.id, "title": conv.title, "messages": []}


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: str, db: Session = Depends(get_db), user: User = Depends(require_user)):
    conv = db.execute(
        select(MentorConversation)
        .options(selectinload(MentorConversation.messages))
        .where(MentorConversation.id == conversation_id, MentorConversation.user_id == user.id)
    ).scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {
        "id": conv.id,
        "title": conv.title,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content_markdown": m.content_markdown,
                "cited_records": m.cited_records_json,
                "provider": m.provider,
                "model_name": m.model_name,
                "created_at": m.created_at.isoformat(),
            }
            for m in conv.messages
        ],
    }


@router.post("/conversations/{conversation_id}/messages")
def send_message(
    conversation_id: str,
    payload: SendMessageRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    conv = db.execute(
        select(MentorConversation).where(
            MentorConversation.id == conversation_id, MentorConversation.user_id == user.id
        )
    ).scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    user_msg = MentorMessage(
        conversation_id=conv.id,
        role="user",
        content_markdown=payload.content.strip(),
        provider="student",
        model_name="human",
    )
    db.add(user_msg)
    db.flush()

    context = build_mentor_context(db, user.id)
    reply_data = generate_mentor_reply(db, user.id, payload.content.strip(), context)
    assistant_msg = MentorMessage(
        conversation_id=conv.id,
        role="assistant",
        content_markdown=reply_data["content_markdown"],
        cited_records_json=reply_data["cited_records_json"],
        provider=reply_data["provider"],
        model_name=reply_data["model_name"],
    )
    db.add(assistant_msg)
    if conv.title == "Study Mentor Session":
        conv.title = payload.content.strip()[:60]
    db.commit()
    db.refresh(assistant_msg)

    return {
        "user_message": {
            "id": user_msg.id,
            "role": user_msg.role,
            "content_markdown": user_msg.content_markdown,
            "created_at": user_msg.created_at.isoformat(),
        },
        "assistant_message": {
            "id": assistant_msg.id,
            "role": assistant_msg.role,
            "content_markdown": assistant_msg.content_markdown,
            "cited_records": assistant_msg.cited_records_json,
            "provider": assistant_msg.provider,
            "model_name": assistant_msg.model_name,
            "created_at": assistant_msg.created_at.isoformat(),
        },
    }
