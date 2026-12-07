from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from db.queries.preferences import set_preference
from models.song import Song
from models.swipe_event import SwipeEvent
from models.user_preference import UserPreference

PREFERENCE_BY_ACTION = {
    "keep": "liked",
    "pass": "disliked",
    "skip": "skipped",
}

MAX_DECK_SIZE = 50


def record_swipe(
    db: Session,
    user_id: uuid.UUID,
    song_id: uuid.UUID,
    action: str,
    deck_position: int | None = None,
    algorithm_version: str | None = None,
) -> UserPreference:
    preference_type = PREFERENCE_BY_ACTION.get(action)
    if preference_type is None:
        raise ValueError(
            f"action must be one of {', '.join(PREFERENCE_BY_ACTION)} (got {action!r})"
        )

    db.add(
        SwipeEvent(
            user_id=user_id,
            song_id=song_id,
            action=action,
            deck_position=deck_position,
            algorithm_version=algorithm_version,
        )
    )
    try:
        db.flush()
    except Exception:
        db.rollback()
        raise

    return set_preference(db, user_id, song_id, preference_type)


def get_deck_songs(
    db: Session,
    user_id: uuid.UUID,
    limit: int = 10,
    exclude: list[uuid.UUID] | None = None,
) -> list[Song]:
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError(f"limit must be an integer (got {limit!r})")
    if not 1 <= limit <= MAX_DECK_SIZE:
        raise ValueError(f"limit must be 1-{MAX_DECK_SIZE} (got {limit!r})")

    swiped = select(SwipeEvent.song_id).where(SwipeEvent.user_id == user_id)
    statement = select(Song).where(Song.id.not_in(swiped))
    if exclude:
        statement = statement.where(Song.id.not_in(exclude))

    return list(db.scalars(statement.order_by(func.random()).limit(limit)))
