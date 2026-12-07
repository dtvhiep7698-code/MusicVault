from flask import current_app, g
from flask.views import MethodView
from flask_smorest import Blueprint, abort
from sqlalchemy.exc import SQLAlchemyError

from app.auth import login_required
from app.schemas.swipe import (
    DeckResponseSchema,
    SwipeDeckQuerySchema,
    SwipeRequestSchema,
    SwipeResponseSchema,
)
from db.queries.swipes import get_deck_songs, record_swipe
from db.session import SessionLocal
from models.song import Song

swipe_bp = Blueprint(
    "swipe",
    __name__,
    description="Swipe deck endpoints",
)

DECK_ALGORITHM_VERSION = "catalog-v1"


@swipe_bp.route("/swipe")
class SwipeResource(MethodView):
    decorators = [login_required]

    @swipe_bp.arguments(SwipeRequestSchema)
    @swipe_bp.response(200, SwipeResponseSchema)
    @swipe_bp.alt_response(401, description="Not logged in")
    @swipe_bp.alt_response(404, description="Song not found")
    @swipe_bp.alt_response(503, description="Database temporarily unavailable")
    def post(self, payload):
        with SessionLocal() as db:
            try:
                if db.get(Song, payload["song_id"]) is None:
                    abort(404)

                preference = record_swipe(
                    db,
                    g.current_user.id,
                    payload["song_id"],
                    payload["action"],
                    deck_position=payload["deck_position"],
                )
                result = {
                    "song_id": preference.song_id,
                    "preference_type": preference.preference_type,
                }
            except SQLAlchemyError:
                db.rollback()
                current_app.logger.exception("Failed to record swipe")
                abort(503, message="MusicVault database temporarily unavailable")

        return result


def deck_item(song):
    return {
        "song": {
            "id": song.id,
            "title": song.title,
            "artist": song.artist_name,
            "album": song.album_name or "",
            "album_image_url": song.album_image_url,
            "preview_url": song.preview_url,
            "spotify_url": song.spotify_url,
        },
        "reason": {
            "text": f"A song by {song.artist_name} you have not swiped yet",
            "path": [song.artist_name],
        },
        "score": 0.0,
        "components": {"graph": 0.0, "similarity": 0.0, "discovery": 0.0},
    }


@swipe_bp.route("/swipe/deck")
class SwipeDeckResource(MethodView):
    decorators = [login_required]

    @swipe_bp.arguments(SwipeDeckQuerySchema, location="query")
    @swipe_bp.response(200, DeckResponseSchema)
    @swipe_bp.alt_response(401, description="Not logged in")
    @swipe_bp.alt_response(503, description="Database temporarily unavailable")
    def get(self, query):
        with SessionLocal() as db:
            try:
                songs = get_deck_songs(
                    db,
                    g.current_user.id,
                    limit=query["limit"],
                    exclude=query["exclude"],
                )
                items = [deck_item(song) for song in songs]
            except SQLAlchemyError:
                db.rollback()
                current_app.logger.exception("Failed to build swipe deck")
                abort(503, message="MusicVault database temporarily unavailable")

        return {"items": items, "algorithm_version": DECK_ALGORITHM_VERSION}
