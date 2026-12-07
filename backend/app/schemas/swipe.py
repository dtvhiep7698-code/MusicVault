from marshmallow import Schema, fields, validate
from webargs.fields import DelimitedList

from db.queries.swipes import MAX_DECK_SIZE

SWIPE_ACTIONS = ("keep", "pass", "skip")


class SwipeRequestSchema(Schema):
    song_id = fields.UUID(required=True)
    action = fields.String(required=True, validate=validate.OneOf(SWIPE_ACTIONS))
    deck_position = fields.Integer(
        load_default=None, allow_none=True, validate=validate.Range(min=0)
    )


class SwipeResponseSchema(Schema):
    song_id = fields.UUID(required=True)
    preference_type = fields.String(required=True)


class SwipeDeckQuerySchema(Schema):
    limit = fields.Integer(
        load_default=10, validate=validate.Range(min=1, max=MAX_DECK_SIZE)
    )
    exclude = DelimitedList(fields.UUID(), load_default=list)
    seed = fields.String(load_default=None)


class DeckSongSchema(Schema):
    id = fields.UUID(required=True)
    title = fields.String(required=True)
    artist = fields.String(required=True)
    album = fields.String(required=True)
    album_image_url = fields.String(allow_none=True)
    preview_url = fields.String(allow_none=True)
    spotify_url = fields.String(allow_none=True)


class DeckReasonSchema(Schema):
    text = fields.String(required=True)
    path = fields.List(fields.String(), required=True)


class DeckComponentsSchema(Schema):
    graph = fields.Float(required=True)
    similarity = fields.Float(required=True)
    discovery = fields.Float(required=True)


class DeckItemSchema(Schema):
    song = fields.Nested(DeckSongSchema, required=True)
    reason = fields.Nested(DeckReasonSchema, required=True)
    score = fields.Float(required=True)
    components = fields.Nested(DeckComponentsSchema, required=True)


class DeckResponseSchema(Schema):
    items = fields.List(fields.Nested(DeckItemSchema), required=True)
    algorithm_version = fields.String(required=True)
