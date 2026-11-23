import os
import sys
from contextlib import redirect_stdout

from mcp.server.fastmcp import FastMCP

from app.database import get_db
from app.models import Memory, SpotifyPlayHistory

# Redirect RAG initialization messages away from MCP stdout
with redirect_stdout(sys.stderr):
    from app.rag_engine import (
        retrieve_relevant_memories,
        index_all_memories
    )

    # Import asynchronous Spotify playback function
    from app.spotify_playback import play_song_async as spotify_play_song


# ==========================================
# INITIALIZE MCP SERVER
# ==========================================

mcp = FastMCP("MelodyMind MCP Server")


# ==========================================
# AUTHENTICATED USER (SUPPLIED BY THE BACKEND)
# ==========================================

def get_authenticated_user_id() -> int:
    """Read the trusted user ID supplied by the FastAPI backend."""

    user_id = os.getenv("MELODY_MIND_USER_ID")

    if not user_id:
        raise RuntimeError("Authenticated user ID is missing.")

    try:
        return int(user_id)
    except ValueError:
        raise RuntimeError("Invalid authenticated user ID.")


# ==========================================
# DATABASE SESSION HELPER
# ==========================================

def get_database_session():

    db_generator = get_db()
    db = next(db_generator)

    return db_generator, db


# ==========================================
# TOOL 1: SEARCH PERSONAL MEMORIES
# ==========================================

@mcp.tool()
def search_memories(question: str, limit: int = 5) -> dict:
    """
    Search personal music memories using ChromaDB.

    Use this tool when the user asks about their
    saved music preferences or personal memories.
    """

    if not question.strip():
        return {"error": "Question cannot be empty"}

    limit = max(1, min(limit, 10))

    try:

        user_id = get_authenticated_user_id()

        memories = retrieve_relevant_memories(
            question.strip(),
            user_id=user_id,
            limit=limit
        )

        return {
            "question": question,
            "count": len(memories),
            "memories": memories
        }

    except Exception as error:

        return {
            "error": str(error)
        }


# ==========================================
# TOOL 2: GET RECENTLY PLAYED SONGS
# ==========================================

@mcp.tool()
def get_recently_played(limit: int = 10) -> dict:
    """
    Get recently played Spotify songs from PostgreSQL.

    Use this tool when the user asks about their
    recent listening history.
    """

    limit = max(1, min(limit, 50))

    db_generator = None

    try:

        db_generator, db = get_database_session()

        user_id = get_authenticated_user_id()

        records = (
            db.query(SpotifyPlayHistory)
            .filter(SpotifyPlayHistory.user_id == user_id)
            .order_by(SpotifyPlayHistory.id.desc())
            .limit(limit)
            .all()
        )

        songs = []

        for record in records:

            songs.append({
                "track_name": record.track_name,
                "artist_names": record.artist_names,
                "album_name": record.album_name,
                "played_at": record.played_at,
                "spotify_url": record.spotify_url,
                "artwork_url": record.artwork_url
            })

        return {
            "count": len(songs),
            "songs": songs
        }

    except Exception as error:

        return {
            "error": str(error)
        }

    finally:

        if db_generator:
            db_generator.close()


# ==========================================
# TOOL 3: SAVE A PERSONAL MEMORY
# ==========================================

@mcp.tool()
def save_memory(
    title: str,
    content: str,
    category: str = "music",
    artist: str = ""
) -> dict:
    """
    Save a personal memory in PostgreSQL
    and index it in ChromaDB.
    """

    if not title.strip() or not content.strip():
        return {
            "error": "Title and content are required"
        }

    db_generator = None
    db = None

    try:

        db_generator, db = get_database_session()

        user_id = get_authenticated_user_id()

        new_memory = Memory(
            user_id=user_id,
            title=title.strip(),
            content=content.strip(),
            category=category.strip() or "music",
            artist=artist.strip() or None
        )

        db.add(new_memory)
        db.commit()
        db.refresh(new_memory)

        # Add/update memory vectors in ChromaDB.
        indexed_count = index_all_memories(db)

        return {
            "message": "Memory saved successfully",
            "memory_id": new_memory.id,
            "title": new_memory.title,
            "category": new_memory.category,
            "indexed_memories": indexed_count
        }

    except Exception as error:

        if db is not None:
            try:
                db.rollback()
            except Exception:
                pass

        return {
            "error": str(error)
        }

    finally:

        if db_generator:
            db_generator.close()


# ==========================================
# TOOL 4: PLAY SONG ON SPOTIFY
# ==========================================

@mcp.tool()
async def play_song(
    song_name: str,
    artist: str = "",
    device_id: str = ""
) -> dict:
    """
    Play a requested song on Spotify.

    By default, play on Spotify Desktop.
    If a valid device_id is provided, play on
    that Spotify device, including the browser player.

    Use this tool only when the user explicitly
    asks to play a song.
    """

    if not song_name.strip():
        return {
            "error": "Song name is required"
        }

    try:

        user_id = get_authenticated_user_id()

        # Await asynchronous Spotify playback
        result = await spotify_play_song(
            song_name.strip(),
            user_id,
            artist.strip(),
            device_id.strip() or None
        )

        return result

    except Exception as error:

        return {
            "error": str(error)
        }


# ==========================================
# START MCP SERVER (must stay at the bottom)
# ==========================================

if __name__ == "__main__":

    mcp.run(transport="stdio")