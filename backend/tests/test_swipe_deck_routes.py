from __future__ import annotations

import uuid

import pytest

from db.queries.swipes import get_deck_songs
from db.session import SessionLocal
from models.song import Song

DECK_URL = "/api/v1/swipe/deck"
SWIPE_URL = "/api/v1/swipe"


@pytest.fixture
def make_song(clean_database):
    def _make(title="Deck Song", **fields):
        fields.setdefault("artist_name", "Deck Artist")
        with SessionLocal() as db:
            song = Song(title=title, **fields)
            db.add(song)
            db.commit()
            return song.id

    return _make


@pytest.fixture
def listener(make_db_user, log_in):
    user_id = make_db_user("Deck Listener")
    log_in(user_id)
    return user_id


def deck_ids(response):
    return {item["song"]["id"] for item in response.get_json()["items"]}


def test_deck_requires_login(auth_client):
    response = auth_client.get(DECK_URL)

    assert response.status_code == 401
    assert response.get_json()["code"] == "unauthorized"


def test_deck_matches_the_contract_shape(auth_client, listener, make_song):
    song_id = make_song(
        "Overgrown",
        artist_name="Fenne Lily",
        album_name="BREACH",
        album_image_url="https://cdn-images.dzcdn.net/images/cover/a.jpg",
        preview_url="https://cdnt-preview.dzcdn.net/preview.mp3",
    )

    response = auth_client.get(DECK_URL)

    assert response.status_code == 200
    body = response.get_json()
    assert body["algorithm_version"] == "catalog-v1"
    assert len(body["items"]) == 1
    item = body["items"][0]
    assert item["song"] == {
        "id": str(song_id),
        "title": "Overgrown",
        "artist": "Fenne Lily",
        "album": "BREACH",
        "album_image_url": "https://cdn-images.dzcdn.net/images/cover/a.jpg",
        "preview_url": "https://cdnt-preview.dzcdn.net/preview.mp3",
        "spotify_url": None,
    }
    assert item["reason"]["path"] == ["Fenne Lily"]
    assert item["reason"]["text"]
    assert isinstance(item["score"], float)
    assert set(item["components"]) == {"graph", "similarity", "discovery"}


def test_missing_album_is_returned_as_empty_text(auth_client, listener, make_song):
    make_song("No Album Song")

    item = auth_client.get(DECK_URL).get_json()["items"][0]

    assert item["song"]["album"] == ""
    assert item["song"]["album_image_url"] is None
    assert item["song"]["preview_url"] is None


def test_empty_catalog_returns_no_items(auth_client, listener):
    response = auth_client.get(DECK_URL)

    assert response.status_code == 200
    assert response.get_json()["items"] == []


def test_default_limit_is_ten(auth_client, listener, make_song):
    for number in range(12):
        make_song(f"Song {number}")

    response = auth_client.get(DECK_URL)

    assert len(response.get_json()["items"]) == 10


def test_limit_is_respected(auth_client, listener, make_song):
    for number in range(5):
        make_song(f"Song {number}")

    response = auth_client.get(DECK_URL, query_string={"limit": 3})

    assert len(response.get_json()["items"]) == 3


def test_items_are_unique(auth_client, listener, make_song):
    for number in range(8):
        make_song(f"Song {number}")

    items = auth_client.get(DECK_URL, query_string={"limit": 50}).get_json()["items"]

    assert len(items) == 8
    assert len({item["song"]["id"] for item in items}) == 8


def test_swiped_songs_are_not_returned(auth_client, listener, make_song):
    kept = make_song("Kept")
    passed = make_song("Passed")
    skipped = make_song("Skipped")
    fresh = make_song("Fresh")

    for song_id, action in ((kept, "keep"), (passed, "pass"), (skipped, "skip")):
        response = auth_client.post(
            SWIPE_URL, json={"song_id": str(song_id), "action": action}
        )
        assert response.status_code == 200

    response = auth_client.get(DECK_URL)

    assert deck_ids(response) == {str(fresh)}


def test_excluded_songs_are_not_returned(auth_client, listener, make_song):
    first = make_song("First")
    second = make_song("Second")
    third = make_song("Third")

    response = auth_client.get(DECK_URL, query_string={"exclude": f"{first},{second}"})

    assert response.status_code == 200
    assert deck_ids(response) == {str(third)}


def test_other_users_swipes_do_not_hide_songs(
    auth_client, listener, make_db_user, make_song
):
    song_id = make_song("Shared Song")
    auth_client.post(SWIPE_URL, json={"song_id": str(song_id), "action": "pass"})

    with SessionLocal() as db:
        songs = get_deck_songs(db, make_db_user("Other Listener"))

    assert [song.id for song in songs] == [song_id]


def test_seed_parameter_is_accepted(auth_client, listener, make_song):
    make_song()

    response = auth_client.get(DECK_URL, query_string={"seed": "artist:anyone"})

    assert response.status_code == 200


@pytest.mark.parametrize(
    "query",
    [
        {"limit": 0},
        {"limit": 51},
        {"limit": "ten"},
        {"exclude": "not-a-uuid"},
    ],
)
def test_invalid_query_returns_422(auth_client, listener, query):
    response = auth_client.get(DECK_URL, query_string=query)

    assert response.status_code == 422


@pytest.mark.parametrize("limit", [0, 51, True, "10"])
def test_get_deck_songs_rejects_invalid_limit(listener, limit):
    with SessionLocal() as db, pytest.raises(ValueError, match="limit must be"):
        get_deck_songs(db, listener, limit=limit)


def test_get_deck_songs_ignores_unknown_excluded_ids(listener, make_song):
    song_id = make_song()

    with SessionLocal() as db:
        songs = get_deck_songs(db, listener, exclude=[uuid.uuid4()])

    assert [song.id for song in songs] == [song_id]
