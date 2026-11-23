import asyncio
import os
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    SpotifyConnection,
    SpotifyPlayHistory,
    Memory,
    User
)
from app.security import get_current_user
from app.ai_engine import generate_music_profile
from app.rag_engine import index_all_memories

load_dotenv()

router = APIRouter(prefix="/api/spotify", tags=["Spotify"])

# Spotify API URLs
AUTH_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"
PROFILE_URL = "https://api.spotify.com/v1/me"
TOP_ITEMS_URL = "https://api.spotify.com/v1/me/top"
RECENTLY_PLAYED_URL = "https://api.spotify.com/v1/me/player/recently-played"
CURRENTLY_PLAYING_URL = "https://api.spotify.com/v1/me/player/currently-playing"

# Where the React (Vite) frontend runs. The Spotify callback lives on the
# backend (port 8000), so after it finishes it must send the browser back
# to the frontend using this FULL URL (a relative "/" would stay on the backend).
# Override in .env with FRONTEND_URL=https://your-domain.com when deploying.
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")

# Permissions requested from Spotify
SCOPES = [
    "user-read-private",
    "user-read-email",
    "user-top-read",
    "user-read-recently-played",
    "user-read-currently-playing",
    "playlist-read-private",
    "playlist-read-collaborative",
    "user-library-read",
    "user-modify-playback-state",
    "user-read-playback-state",
    "streaming",
]
VALID_TIME_RANGES = ["short_term", "medium_term", "long_term"]

# How often the background task syncs listening history
AUTO_SYNC_INTERVAL_SECONDS = 900  # 15 minutes; reduces repeated Spotify API requests

# One lock PER USER: prevents two syncs for the same user
# (manual, frontend auto-sync, background loop) from running at the
# same time and inserting duplicate rows, while still letting
# different users sync in parallel.
_sync_locks: dict[int, asyncio.Lock] = {}


def get_sync_lock(user_id: int) -> asyncio.Lock:
    lock = _sync_locks.get(user_id)

    if lock is None:
        lock = asyncio.Lock()
        _sync_locks[user_id] = lock

    return lock


# ==========================================
# 1. SPOTIFY CONFIGURATION
# ==========================================

def get_spotify_config():
    client_id = os.getenv("SPOTIFY_CLIENT_ID")
    client_secret = os.getenv("SPOTIFY_CLIENT_SECRET")
    redirect_uri = os.getenv("SPOTIFY_REDIRECT_URI")

    if not client_id or not client_secret or not redirect_uri:
        raise HTTPException(
            status_code=500,
            detail="Spotify credentials are missing from .env"
        )

    return client_id, client_secret, redirect_uri


# ==========================================
# 2. GET OR CREATE SPOTIFY CONNECTION (PER USER)
# ==========================================

def get_connection(db: Session, user_id: int):
    connection = (
        db.query(SpotifyConnection)
        .filter(SpotifyConnection.user_id == user_id)
        .first()
    )

    if connection is None:
        connection = SpotifyConnection(user_id=user_id)
        db.add(connection)
        db.commit()
        db.refresh(connection)

    return connection


# ==========================================
# 3. SPOTIFY LOGIN
# ==========================================

def build_spotify_login_url(db: Session, user_id: int) -> str:

    client_id, client_secret, redirect_uri = get_spotify_config()

    state = secrets.token_urlsafe(32)

    # Remember which MelodyMind user started this login.
    # The callback finds the user again through this state value.
    connection = get_connection(db, user_id)
    connection.pending_state = state
    db.commit()

    params = {
        "client_id": client_id,
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "scope": " ".join(SCOPES),
        "state": state,
    }

    return f"{AUTH_URL}?{urlencode(params)}"


# Use this from the React app: call it with the login token,
# then send the browser to the returned URL.
@router.get("/login-url")
def spotify_login_url(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return {"url": build_spotify_login_url(db, current_user.id)}


# Direct redirect version (needs the Authorization header, so it works
# for API clients but NOT for a plain link or window.location click).
@router.get("/login")
def spotify_login(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    login_url = build_spotify_login_url(db, current_user.id)

    return RedirectResponse(url=login_url, status_code=302)


# ==========================================
# 4. SPOTIFY CALLBACK
# (Spotify redirects the browser here WITHOUT the MelodyMind login
#  token, so the user is identified by the saved pending_state.)
# ==========================================

@router.get("/callback")
async def spotify_callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db)
):

    client_id, client_secret, redirect_uri = get_spotify_config()

    # Find the user's connection through the one-time state value
    connection = None

    if state:
        connection = (
            db.query(SpotifyConnection)
            .filter(SpotifyConnection.pending_state == state)
            .first()
        )

    if error:
        if connection:
            connection.pending_state = None
            db.commit()

        return RedirectResponse(
            url=f"{FRONTEND_URL}/?spotify=authorization_failed",
            status_code=303
        )

    if not code or not state or connection is None:
        raise HTTPException(
            status_code=400,
            detail="Invalid Spotify authorization state. Please try again."
        )

    connection.pending_state = None
    db.commit()

    token_data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
    }

    try:
        async with httpx.AsyncClient(timeout=20) as client:

            token_response = await client.post(
                TOKEN_URL,
                data=token_data,
                auth=(client_id, client_secret),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )

            if token_response.status_code != 200:
                raise HTTPException(
                    status_code=502,
                    detail="Spotify token exchange failed."
                )

            tokens = token_response.json()
            access_token = tokens.get("access_token")

            if not access_token:
                raise HTTPException(
                    status_code=502,
                    detail="Spotify did not return an access token."
                )

            profile_response = await client.get(
                PROFILE_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )

            if profile_response.status_code != 200:
                raise HTTPException(
                    status_code=502,
                    detail="Could not retrieve Spotify profile."
                )

            profile = profile_response.json()

        # Save Spotify profile
        connection.spotify_user_id = profile.get("id")
        connection.display_name = profile.get("display_name")
        connection.email = profile.get("email")
        connection.country = profile.get("country")
        connection.product = profile.get("product")

        # Save tokens in PostgreSQL
        connection.access_token = tokens.get("access_token")
        connection.refresh_token = (
            tokens.get("refresh_token") or connection.refresh_token
        )
        connection.token_type = tokens.get("token_type")
        connection.scope = tokens.get("scope")

        connection.expires_at = (
            datetime.now(timezone.utc)
            + timedelta(seconds=int(tokens.get("expires_in", 3600)))
        )

        db.commit()

        print("Spotify account connected successfully.")

        return RedirectResponse(
            url=f"{FRONTEND_URL}/?spotify=connected",
            status_code=303
        )

    except HTTPException:
        db.rollback()
        raise

    except Exception as exc:
        db.rollback()
        print("Spotify callback error:", str(exc))

        return RedirectResponse(
            url=f"{FRONTEND_URL}/?spotify=connection_failed",
            status_code=303
        )


# ==========================================
# 5. REFRESH SPOTIFY ACCESS TOKEN
# ==========================================

async def refresh_spotify_token(connection: SpotifyConnection, db: Session):

    client_id, client_secret, redirect_uri = get_spotify_config()

    if not connection.refresh_token:
        raise HTTPException(
            status_code=401,
            detail="Spotify refresh token unavailable. Reconnect Spotify."
        )

    refresh_data = {
        "grant_type": "refresh_token",
        "refresh_token": connection.refresh_token,
    }

    try:
        async with httpx.AsyncClient(timeout=20) as client:

            response = await client.post(
                TOKEN_URL,
                data=refresh_data,
                auth=(client_id, client_secret),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )

        if response.status_code != 200:
            raise HTTPException(
                status_code=401,
                detail="Spotify token refresh failed. Reconnect Spotify."
            )

        tokens = response.json()

        connection.access_token = tokens["access_token"]

        if tokens.get("refresh_token"):
            connection.refresh_token = tokens["refresh_token"]

        connection.token_type = tokens.get("token_type")
        connection.scope = tokens.get("scope") or connection.scope

        connection.expires_at = (
            datetime.now(timezone.utc)
            + timedelta(seconds=int(tokens.get("expires_in", 3600)))
        )

        db.commit()

        return connection.access_token

    except HTTPException:
        db.rollback()
        raise

    except Exception as exc:
        db.rollback()
        print("Spotify refresh error:", str(exc))

        raise HTTPException(
            status_code=502,
            detail="Could not refresh Spotify access token."
        )


# ==========================================
# 6. GET VALID ACCESS TOKEN (PER USER)
# ==========================================

async def get_valid_access_token(db: Session, user_id: int):

    connection = get_connection(db, user_id)

    if not connection.access_token:
        raise HTTPException(
            status_code=401,
            detail="Spotify is not connected. Connect your account first."
        )

    now = datetime.now(timezone.utc)
    expires_at = connection.expires_at

    if expires_at is None:
        return await refresh_spotify_token(connection, db)

    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if expires_at <= now + timedelta(seconds=60):
        return await refresh_spotify_token(connection, db)

    return connection.access_token


# ==========================================
# GET ACCESS TOKEN FOR SPOTIFY WEB PLAYER
# ==========================================

@router.get("/web-player-token")
async def get_web_player_token(
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Provide a short-lived Spotify access token
    to the MelodyMind browser player.

    Never return the Spotify refresh token
    or client secret to the frontend.
    """

    access_token = await get_valid_access_token(db, current_user.id)

    # Prevent browsers and proxies from caching the token.
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"

    return {
        "access_token": access_token
    }


# ==========================================
# 7. SPOTIFY CONNECTION STATUS
# ==========================================

@router.get("/status")
def spotify_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    connection = (
        db.query(SpotifyConnection)
        .filter(SpotifyConnection.user_id == current_user.id)
        .first()
    )

    if not connection or not connection.access_token:
        return {"connected": False, "profile": None}

    return {
        "connected": True,
        "profile": {
            "id": connection.spotify_user_id,
            "display_name": connection.display_name,
            "email": connection.email,
            "country": connection.country,
            "product": connection.product,
        }
    }


# ==========================================
# 8. GET SPOTIFY PROFILE
# ==========================================

@router.get("/profile")
async def spotify_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    access_token = await get_valid_access_token(db, current_user.id)

    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(
                PROFILE_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )

        if response.status_code == 401:
            raise HTTPException(
                status_code=401,
                detail="Spotify authorization expired. Please reconnect."
            )

        if response.status_code != 200:
            raise HTTPException(
                status_code=502,
                detail="Could not retrieve Spotify profile."
            )

        profile = response.json()

        return {
            "id": profile.get("id"),
            "display_name": profile.get("display_name"),
            "email": profile.get("email"),
            "country": profile.get("country"),
            "product": profile.get("product"),
            "images": profile.get("images"),
        }

    except HTTPException:
        raise

    except Exception as exc:
        print("Spotify profile error:", str(exc))

        raise HTTPException(
            status_code=502,
            detail="Spotify profile request failed."
        )


# ==========================================
# 9. GET SPOTIFY TOP TRACKS AND TOP ARTISTS
# ==========================================

async def fetch_spotify_top_items(
    item_type: str,
    time_range: str,
    limit: int,
    db: Session,
    user_id: int
):

    access_token = await get_valid_access_token(db, user_id)

    url = f"{TOP_ITEMS_URL}/{item_type}"
    params = {"time_range": time_range, "limit": limit}

    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(
                url,
                params=params,
                headers={"Authorization": f"Bearer {access_token}"},
            )

        if response.status_code == 401:
            raise HTTPException(
                status_code=401,
                detail="Spotify authorization expired. Please reconnect."
            )

        if response.status_code == 403:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Spotify denied access to top items. "
                    "Check your app access and user-top-read permission."
                )
            )

        if response.status_code == 429:
            raise HTTPException(
                status_code=429,
                detail="Spotify rate limit reached. Please try again later."
            )

        if response.status_code != 200:
            raise HTTPException(
                status_code=502,
                detail=(
                    f"Spotify API request failed with status "
                    f"{response.status_code}."
                )
            )

        return response.json()

    except HTTPException:
        raise

    except Exception as exc:
        print("Spotify top items error:", str(exc))

        raise HTTPException(
            status_code=502,
            detail="Could not retrieve Spotify top items."
        )


# ==========================================
# 10. GET TOP TRACKS
# ==========================================

@router.get("/top-tracks")
async def get_spotify_top_tracks(
    time_range: str = "medium_term",
    limit: int = 10,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    if time_range not in VALID_TIME_RANGES:
        raise HTTPException(status_code=400, detail="Invalid time_range.")

    if not 1 <= limit <= 50:
        raise HTTPException(
            status_code=400,
            detail="Limit must be between 1 and 50."
        )

    return await fetch_spotify_top_items(
        item_type="tracks",
        time_range=time_range,
        limit=limit,
        db=db,
        user_id=current_user.id,
    )


# ==========================================
# 11. GET TOP ARTISTS
# ==========================================

@router.get("/top-artists")
async def get_spotify_top_artists(
    time_range: str = "medium_term",
    limit: int = 10,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    if time_range not in VALID_TIME_RANGES:
        raise HTTPException(status_code=400, detail="Invalid time_range.")

    if not 1 <= limit <= 50:
        raise HTTPException(
            status_code=400,
            detail="Limit must be between 1 and 50."
        )

    return await fetch_spotify_top_items(
        item_type="artists",
        time_range=time_range,
        limit=limit,
        db=db,
        user_id=current_user.id,
    )


# ==========================================
# 12. DISCONNECT SPOTIFY
# ==========================================

@router.delete("/disconnect")
def disconnect_spotify(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    connection = (
        db.query(SpotifyConnection)
        .filter(SpotifyConnection.user_id == current_user.id)
        .first()
    )

    if connection:
        connection.spotify_user_id = None
        connection.display_name = None
        connection.email = None
        connection.country = None
        connection.product = None

        connection.access_token = None
        connection.refresh_token = None
        connection.token_type = None
        connection.scope = None
        connection.expires_at = None

        connection.pending_state = None

        db.commit()

    return {
        "message": "Spotify disconnected successfully.",
        "connected": False
    }


# ==========================================
# 13. DEBUG GRANTED SCOPES
# ==========================================

@router.get("/debug-scopes")
def debug_spotify_scopes(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    connection = get_connection(db, current_user.id)

    granted_scopes = (connection.scope or "").split()

    return {
        "granted_scopes": granted_scopes,
        "has_user_top_read": "user-top-read" in granted_scopes,
        "has_recently_played": "user-read-recently-played" in granted_scopes,
        "has_currently_playing": "user-read-currently-playing" in granted_scopes,
    }


# ==========================================
# 14. RECENTLY PLAYED (LIVE FROM SPOTIFY)
# ==========================================

async def fetch_recently_played(limit: int, db: Session, user_id: int) -> list:

    access_token = await get_valid_access_token(db, user_id)

    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(
                RECENTLY_PLAYED_URL,
                params={"limit": limit},
                headers={"Authorization": f"Bearer {access_token}"},
            )
    except httpx.HTTPError as exc:
        print("Spotify recently played error:", str(exc))
        raise HTTPException(
            status_code=502,
            detail="Could not reach Spotify."
        )

    if response.status_code == 401:
        raise HTTPException(
            status_code=401,
            detail="Spotify authorization expired. Please reconnect."
        )

    if response.status_code == 403:
        raise HTTPException(
            status_code=403,
            detail=(
                "Spotify denied access to recently played. "
                "Reconnect to grant user-read-recently-played."
            )
        )

    if response.status_code == 429:
        raise HTTPException(
            status_code=429,
            detail="Spotify rate limit reached. Please try again later."
        )

    if response.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail=f"Spotify API request failed with status {response.status_code}."
        )

    return response.json().get("items", [])


# ==========================================
# AUTOMATIC MUSIC MEMORY GENERATION (PER USER)
# ==========================================

def generate_and_save_music_memory(db: Session, user_id: int):

    try:

        # Find this user's existing Spotify music profile
        existing_memory = (
            db.query(Memory)
            .filter(
                Memory.user_id == user_id,
                Memory.title == "Spotify Listening Profile",
                Memory.category == "music"
            )
            .first()
        )

        # Get the total number of this user's saved listening records
        total_plays = (
            db.query(SpotifyPlayHistory)
            .filter(SpotifyPlayHistory.user_id == user_id)
            .count()
        )

        if total_plays < 5:
            return {
                "status": "waiting",
                "message": "At least 5 listening records are required."
            }

        # Generate initially after 5 records.
        # After that, wait for at least 5 new records.
        if existing_memory and existing_memory.updated_at:

            new_plays = (
                db.query(SpotifyPlayHistory)
                .filter(
                    SpotifyPlayHistory.user_id == user_id,
                    SpotifyPlayHistory.created_at
                    > existing_memory.updated_at
                )
                .count()
            )

            if new_plays < 5:
                return {
                    "status": "skipped",
                    "message": "Not enough new listening records."
                }

        # Fetch this user's recent listening history
        history_records = (
            db.query(SpotifyPlayHistory)
            .filter(SpotifyPlayHistory.user_id == user_id)
            .order_by(
                SpotifyPlayHistory.played_at.desc(),
                SpotifyPlayHistory.id.desc()
            )
            .limit(100)
            .all()
        )

        # Generate music profile using the AI model
        profile = generate_music_profile(history_records)

        if not profile:
            return {
                "status": "failed",
                "message": "AI could not generate a music profile."
            }

        # Save or update PostgreSQL memory
        if existing_memory:

            existing_memory.content = profile
            existing_memory.updated_at = datetime.now(timezone.utc)

            memory_action = "updated"

        else:

            new_memory = Memory(
                user_id=user_id,
                title="Spotify Listening Profile",
                content=profile,
                category="music",
                artist=None
            )

            db.add(new_memory)

            memory_action = "created"

        db.commit()

        # Automatically index all memories in ChromaDB
        indexed_count = index_all_memories(db)

        print("Automatic music memory:", memory_action)
        print("ChromaDB indexed memories:", indexed_count)

        return {
            "status": "success",
            "memory_action": memory_action,
            "indexed_memories": indexed_count,
            "profile": profile
        }

    except Exception as error:

        db.rollback()

        print("Automatic music memory error:", str(error))

        return {
            "status": "failed",
            "message": str(error)
        }


# ==========================================
# SYNC RECENTLY PLAYED FROM SPOTIFY TO DATABASE (CORE LOGIC)
# Used by the sync route and by the background auto-sync loop.
# Spotify returns at most 50 tracks per request.
# ==========================================

async def sync_recently_played_for_user(
    limit: int,
    db: Session,
    user_id: int
):

    # Only one sync at a time for this user
    async with get_sync_lock(user_id):

        access_token = await get_valid_access_token(db, user_id)

        try:
            async with httpx.AsyncClient(timeout=20) as client:
                response = await client.get(
                    RECENTLY_PLAYED_URL,
                    params={"limit": limit},
                    headers={
                        "Authorization": f"Bearer {access_token}"
                    }
                )

            if response.status_code != 200:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Spotify API error: {response.text}"
                )

            spotify_data = response.json()
            spotify_items = spotify_data.get("items", [])
            saved_count = 0

            for item in spotify_items:
                track = item.get("track") or {}
                track_id = track.get("id")
                played_at = item.get("played_at")

                if not track_id or not played_at:
                    continue

                # Check whether this exact play is already saved
                # FOR THIS USER.
                existing = db.query(SpotifyPlayHistory).filter(
                    SpotifyPlayHistory.user_id == user_id,
                    SpotifyPlayHistory.spotify_track_id == track_id,
                    SpotifyPlayHistory.played_at == played_at
                ).first()

                if existing:
                    continue

                artists = ", ".join(
                    artist.get("name", "")
                    for artist in track.get("artists", [])
                    if artist.get("name")
                )

                album = track.get("album") or {}
                images = album.get("images") or []
                context = item.get("context") or {}
                external_urls = track.get("external_urls") or {}

                history_record = SpotifyPlayHistory(
                    user_id=user_id,
                    spotify_track_id=track_id,
                    track_name=track.get("name") or "Unknown",
                    artist_names=artists,
                    album_name=album.get("name"),
                    artwork_url=(
                        images[0].get("url") if images else None
                    ),
                    spotify_url=external_urls.get("spotify"),
                    played_at=played_at,
                    context_type=context.get("type"),
                    context_uri=context.get("uri")
                )

                db.add(history_record)
                saved_count += 1

            db.commit()

            # Generate music memories after new listening records arrive.
            # Runs in a worker thread because it makes a blocking
            # AI call and would otherwise freeze the event loop.
            music_memory_result = None

            if saved_count > 0:

                music_memory_result = await asyncio.to_thread(
                    generate_and_save_music_memory,
                    db,
                    user_id
                )

            return {
                "message": "Recently played songs synced successfully",
                "fetched_from_spotify": len(spotify_items),
                "new_records_saved": saved_count,
                "music_memory": music_memory_result
            }

        except HTTPException:
            db.rollback()
            raise

        except Exception as error:
            db.rollback()
            print("Recently played sync error:", str(error))

            raise HTTPException(
                status_code=500,
                detail="Could not sync Spotify listening history"
            )


@router.post("/recently-played/sync")
async def sync_recently_played(
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if not 1 <= limit <= 50:
        raise HTTPException(
            status_code=400,
            detail="Limit must be between 1 and 50"
        )

    return await sync_recently_played_for_user(
        limit,
        db,
        current_user.id
    )


# ==========================================
# GET RECENTLY PLAYED FROM POSTGRESQL
# (reads this user's saved songs, so the limit
#  can be higher than Spotify's 50-track API limit)
# ==========================================

@router.get("/recently-played")
def get_recently_played_from_database(
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if not 1 <= limit <= 200:
        raise HTTPException(
            status_code=400,
            detail="Limit must be between 1 and 200"
        )

    records = (
        db.query(SpotifyPlayHistory)
        .filter(SpotifyPlayHistory.user_id == current_user.id)
        .order_by(
            SpotifyPlayHistory.played_at.desc(),
            SpotifyPlayHistory.id.desc()
        )
        .limit(limit)
        .all()
    )

    return {
        "total": len(records),
        "items": [
            {
                "id": record.id,
                "spotify_track_id": record.spotify_track_id,
                "track_name": record.track_name,
                "artist_names": record.artist_names,
                "album_name": record.album_name,
                "artwork_url": record.artwork_url,
                "spotify_url": record.spotify_url,
                "played_at": record.played_at,
                "context_type": record.context_type
            }
            for record in records
        ]
    }


# ==========================================
# 15. SYNC RECENTLY PLAYED INTO POSTGRESQL
# (alternate route - function renamed so it no longer
#  overwrites sync_recently_played above)
# ==========================================

@router.post("/sync-recently-played")
async def sync_recently_played_alt(
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if not 1 <= limit <= 50:
        raise HTTPException(
            status_code=400,
            detail="Limit must be between 1 and 50."
        )

    user_id = current_user.id

    async with get_sync_lock(user_id):

        items = await fetch_recently_played(limit, db, user_id)

        inserted = 0
        skipped = 0

        try:
            for item in items:
                track = item.get("track") or {}
                track_id = track.get("id")
                played_at = item.get("played_at")

                # Local files and podcasts can have no track id
                if not track_id or not played_at:
                    skipped += 1
                    continue

                already_saved = (
                    db.query(SpotifyPlayHistory.id)
                    .filter(
                        SpotifyPlayHistory.user_id == user_id,
                        SpotifyPlayHistory.spotify_track_id == track_id,
                        SpotifyPlayHistory.played_at == played_at,
                    )
                    .first()
                )

                if already_saved:
                    skipped += 1
                    continue

                album = track.get("album") or {}
                images = album.get("images") or []
                artists = track.get("artists") or []
                context = item.get("context") or {}

                db.add(
                    SpotifyPlayHistory(
                        user_id=user_id,
                        spotify_track_id=track_id,
                        track_name=track.get("name") or "Unknown track",
                        artist_names=", ".join(
                            a.get("name", "") for a in artists if a.get("name")
                        ),
                        album_name=album.get("name"),
                        artwork_url=images[0].get("url") if images else None,
                        spotify_url=(track.get("external_urls") or {}).get("spotify"),
                        played_at=played_at,
                        context_type=context.get("type"),
                        context_uri=context.get("uri"),
                    )
                )
                inserted += 1

            db.commit()

        except Exception as exc:
            db.rollback()
            print("Spotify sync error:", str(exc))
            raise HTTPException(
                status_code=500,
                detail="Could not save play history."
            )

        return {
            "fetched": len(items),
            "inserted": inserted,
            "skipped": skipped,
        }


# ==========================================
# 16. READ SAVED PLAY HISTORY
# ==========================================

@router.get("/history")
def get_play_history(
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if not 1 <= limit <= 200:
        raise HTTPException(
            status_code=400,
            detail="Limit must be between 1 and 200."
        )

    if offset < 0:
        raise HTTPException(
            status_code=400,
            detail="Offset cannot be negative."
        )

    rows = (
        db.query(SpotifyPlayHistory)
        .filter(SpotifyPlayHistory.user_id == current_user.id)
        .order_by(SpotifyPlayHistory.played_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {
        "total": len(rows),
        "items": [
            {
                "id": r.id,
                "spotify_track_id": r.spotify_track_id,
                "track_name": r.track_name,
                "artist_names": r.artist_names,
                "album_name": r.album_name,
                "artwork_url": r.artwork_url,
                "spotify_url": r.spotify_url,
                "played_at": r.played_at,
                "context_type": r.context_type,
                "context_uri": r.context_uri,
            }
            for r in rows
        ],
    }


# ==========================================
# 17. CURRENTLY PLAYING TRACK
# ==========================================

async def fetch_currently_playing_track(db: Session, user_id: int):

    access_token = await get_valid_access_token(db, user_id)

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(
                CURRENTLY_PLAYING_URL,
                headers={
                    "Authorization": f"Bearer {access_token}"
                }
            )

        # 204 = nothing is playing right now
        if response.status_code == 204:
            return None

        if response.status_code == 401:
            raise HTTPException(
                status_code=401,
                detail="Spotify authorization expired."
            )

        if response.status_code == 403:
            raise HTTPException(
                status_code=403,
                detail="Missing currently-playing Spotify permission. Reconnect Spotify."
            )

        if response.status_code == 429:
            raise HTTPException(
                status_code=429,
                detail="Spotify rate limit reached. Please try again later."
            )

        if response.status_code != 200:
            raise HTTPException(
                status_code=502,
                detail="Could not retrieve currently playing song."
            )

        data = response.json()
        track = data.get("item")

        if not track:
            return None

        artists = [
            artist.get("name", "")
            for artist in (track.get("artists") or [])
        ]

        album = track.get("album") or {}
        images = album.get("images") or []
        external_urls = track.get("external_urls") or {}

        return {
            "is_playing": data.get("is_playing", False),
            "track_name": track.get("name"),
            "artist_names": ", ".join(a for a in artists if a),
            "album_name": album.get("name"),
            "spotify_url": external_urls.get("spotify"),
            "artwork_url": images[0].get("url") if images else None,
        }

    except HTTPException:
        raise

    except httpx.HTTPError as exc:
        print("Currently playing request failed:", str(exc))
        return None


@router.get("/currently-playing")
async def get_currently_playing(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    track = await fetch_currently_playing_track(db, current_user.id)

    return {
        "is_playing": bool(track and track["is_playing"]),
        "track": track
    }


# ==========================================
# 18. AUTOMATIC SPOTIFY LISTENING HISTORY SYNC
# (background task - syncs EVERY connected user)
# ==========================================

async def spotify_auto_sync_loop():

    print("Spotify automatic sync service started.")

    while True:
        db_generator = get_db()
        db = None

        try:
            db = next(db_generator)

            # Find every user with a connected Spotify account
            connected_user_ids = [
                row.user_id
                for row in (
                    db.query(SpotifyConnection)
                    .filter(SpotifyConnection.access_token.isnot(None))
                    .all()
                )
            ]

            if not connected_user_ids:
                print("Spotify auto-sync: no connected accounts.")

            for user_id in connected_user_ids:

                try:
                    result = await sync_recently_played_for_user(
                        limit=50,
                        db=db,
                        user_id=user_id
                    )

                    if result["new_records_saved"] > 0:
                        print(
                            f"Spotify auto-sync (user {user_id}): "
                            f"{result['new_records_saved']} new songs saved."
                        )

                except HTTPException as error:
                    print(
                        f"Spotify auto-sync (user {user_id}):",
                        error.detail
                    )

        except Exception as error:
            print("Spotify background sync error:", str(error))

        finally:
            if db is not None:
                db.close()

            db_generator.close()

        # Check again after the configured sync interval
        await asyncio.sleep(AUTO_SYNC_INTERVAL_SECONDS)