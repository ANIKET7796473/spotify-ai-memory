import asyncio
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func

from prometheus_fastapi_instrumentator import Instrumentator

from app.models import (
    Memory,
    ChatMessage,
    Song,
    SpotifyPlayHistory,
    User
)

from app.spotify_routes import (
    router as spotify_router,
    spotify_auto_sync_loop,
    fetch_currently_playing_track
)

from app.auth_routes import router as auth_router

# Dependency that returns the logged-in user from the JWT token
from app.security import get_current_user

from app.database import Base, engine, get_db
from app.ai_engine import generate_response, extract_memories

from app.rag_engine import (
    index_all_memories,
    collection,
    find_similar_memory,
    rebuild_chroma_index
)


# ==========================================
# PROJECT PATHS
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

FRONTEND_DIST = BASE_DIR / "frontend" / "dist"

FRONTEND_INDEX = FRONTEND_DIST / "index.html"


# ==========================================
# DATABASE + BACKGROUND TASK LIFESPAN
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    Base.metadata.create_all(bind=engine)

    print("MelodyMind database initialized.")

    # ChromaDB indexing temporarily disabled during deployment.
    # We will configure memory indexing separately.

    print("ChromaDB startup indexing skipped.")

    # Start automatic Spotify listening history sync
    spotify_task = asyncio.create_task(spotify_auto_sync_loop())

    print("Spotify automatic sync is enabled.")

    if FRONTEND_INDEX.exists():
        print("MelodyMind React dashboard is ready.")
    else:
        print("React frontend build not found.")
        print("Run npm run build inside the frontend folder.")

    try:
        yield

    finally:
        # Stop background task only if it was started
        if spotify_task is not None:
            spotify_task.cancel()

            try:
                await spotify_task
            except asyncio.CancelledError:
                print("Spotify automatic sync stopped.")

        print("MelodyMind application shutdown complete.")


# ==========================================
# FASTAPI APPLICATION
# ==========================================

app = FastAPI(
    title="MelodyMind API",
    description="Personalized AI Music Assistant with Long-Term Memory",
    version="2.5.0",
    lifespan=lifespan
)

app.include_router(spotify_router)

app.include_router(auth_router)


# ==========================================
# CORS CONFIGURATION
# ==========================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# ==========================================
# PROMETHEUS MONITORING
# ==========================================

# Exposes request counts, latency histograms, and in-progress
# request gauges for every route at GET /metrics.
# Must be registered BEFORE the static files mount at the bottom
# of this file, otherwise the "/" mount would swallow /metrics.

Instrumentator().instrument(app).expose(app, endpoint="/metrics")


# ==========================================
# PYDANTIC SCHEMAS
# ==========================================

class MemoryCreate(BaseModel):

    title: str
    content: str
    category: str = "general"
    artist: str | None = None


class MemoryUpdate(BaseModel):

    title: str | None = None
    content: str | None = None
    category: str | None = None
    artist: str | None = None


class ChatRequest(BaseModel):

    message: str
    playback_device_id: str | None = None


class SongCreate(BaseModel):

    title: str
    artist: str | None = None
    album: str | None = None
    artwork_url: str | None = None
    spotify_url: str | None = None
    source: str = "manual"


class SongUpdate(BaseModel):

    title: str | None = None
    artist: str | None = None
    album: str | None = None
    artwork_url: str | None = None
    spotify_url: str | None = None
    is_wishlisted: bool | None = None
    status: str | None = None


# ==========================================
# REINDEX MEMORIES IN CHROMADB
# ==========================================

def reindex_memories(db: Session):

    try:

        count = index_all_memories(db)

        print(f"ChromaDB: Indexed {count} memories")

        return count

    except Exception as error:

        print("ChromaDB indexing error:", str(error))

        return 0


# ==========================================
# HEALTH CHECK
# ==========================================

@app.get("/health")
def health_check():

    return {
        "status": "healthy",
        "application": "MelodyMind API"
    }


# ==========================================
# CREATE MEMORY
# ==========================================

@app.post("/api/memories", status_code=201)
def create_memory(
    memory: MemoryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    try:

        new_memory = Memory(
            user_id=current_user.id,
            title=memory.title,
            content=memory.content,
            category=memory.category,
            artist=memory.artist
        )

        db.add(new_memory)

        db.commit()

        db.refresh(new_memory)

        indexed_count = reindex_memories(db)

        return {
            "message": "Memory created successfully",
            "memory": new_memory,
            "indexed_memories": indexed_count
        }

    except Exception as error:

        db.rollback()

        raise HTTPException(
            status_code=500,
            detail=f"Could not create memory: {str(error)}"
        )


# ==========================================
# GET ALL MEMORIES
# ==========================================

@app.get("/api/memories")
def get_memories(
    category: str = "All",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    query = db.query(Memory).filter(
        Memory.user_id == current_user.id
    )

    if category.lower() != "all":

        query = query.filter(
            func.lower(Memory.category) == category.lower()
        )

    return query.order_by(
        Memory.created_at.desc()
    ).all()


# ==========================================
# GET SINGLE MEMORY
# ==========================================

@app.get("/api/memories/{memory_id}")
def get_memory(
    memory_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    memory = db.query(Memory).filter(
        Memory.id == memory_id,
        Memory.user_id == current_user.id
    ).first()

    if not memory:

        raise HTTPException(
            status_code=404,
            detail="Memory not found"
        )

    return memory


# ==========================================
# UPDATE MEMORY
# ==========================================

@app.put("/api/memories/{memory_id}")
def update_memory(
    memory_id: int,
    memory_data: MemoryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    memory = db.query(Memory).filter(
        Memory.id == memory_id,
        Memory.user_id == current_user.id
    ).first()

    if not memory:

        raise HTTPException(
            status_code=404,
            detail="Memory not found"
        )

    try:

        update_data = memory_data.model_dump(
            exclude_unset=True
        )

        for field, value in update_data.items():

            setattr(memory, field, value)

        db.commit()

        db.refresh(memory)

        indexed_count = reindex_memories(db)

        return {
            "message": "Memory updated successfully",
            "memory": memory,
            "indexed_memories": indexed_count
        }

    except Exception as error:

        db.rollback()

        raise HTTPException(
            status_code=500,
            detail=f"Could not update memory: {str(error)}"
        )


# ==========================================
# DELETE MEMORY FROM POSTGRESQL + CHROMADB
# ==========================================

@app.delete("/api/memories/{memory_id}")
def delete_memory(
    memory_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    memory = db.query(Memory).filter(
        Memory.id == memory_id,
        Memory.user_id == current_user.id
    ).first()

    if not memory:

        raise HTTPException(
            status_code=404,
            detail="Memory not found"
        )

    try:

        # Delete from PostgreSQL

        db.delete(memory)

        db.commit()

        print(
            f"PostgreSQL: Deleted memory ID {memory_id}"
        )

        # Delete from ChromaDB

        chroma_synced = True

        try:

            collection.delete(
                ids=[str(memory_id)]
            )

            print(
                f"ChromaDB: Deleted memory ID {memory_id}"
            )

        except Exception as chroma_error:

            chroma_synced = False

            print(
                "ChromaDB deletion error:",
                str(chroma_error)
            )

        return {
            "message": "Memory deleted from PostgreSQL",
            "memory_id": memory_id,
            "chromadb_synced": chroma_synced
        }

    except Exception as error:

        db.rollback()

        raise HTTPException(
            status_code=500,
            detail=f"Could not delete memory: {str(error)}"
        )


# ==========================================
# AI CHAT WITH AUTOMATIC MEMORY EXTRACTION
# + SPOTIFY LISTENING CONTEXT
# ==========================================

@app.post("/api/chat", status_code=201)
async def chat_with_ai(
    request: ChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    message = request.message.strip()

    if not message:

        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty"
        )

    try:

        # STEP 1: EXTRACT MEMORIES USING GROQ
        # (run in a worker thread so the blocking Groq call
        #  does not freeze the async event loop)

        extracted_memories = await asyncio.to_thread(
            extract_memories,
            message
        ) or []

        new_count = 0
        updated_count = 0
        unchanged_count = 0

        print("\n========== AUTOMATIC MEMORY EXTRACTION ==========")

        for item in extracted_memories:

            if not isinstance(item, dict):
                continue

            title = str(item.get("title") or "").strip()

            content = str(item.get("content") or "").strip()

            category = str(
                item.get("category") or "general"
            ).strip()

            artist = item.get("artist")

            if not title or not content:
                continue

            if artist is not None:

                artist = str(artist).strip() or None

            # STEP 2: CHECK EXACT TITLE AND CATEGORY

            existing_memory = (
                db.query(Memory)
                .filter(
                    Memory.user_id == current_user.id,
                    func.lower(Memory.title) == title.lower(),
                    func.lower(Memory.category) == category.lower()
                )
                .first()
            )

            # STEP 3: CHECK SIMILAR MEMORY USING CHROMADB

            if not existing_memory:

                similar_memory = find_similar_memory(
                    title=title,
                    content=content,
                    category=category,
                    artist=artist,
                    user_id=current_user.id
                )

                if similar_memory:

                    try:

                        candidate_id = int(
                            similar_memory.get("id")
                        )

                    except (TypeError, ValueError):

                        candidate_id = None

                    if candidate_id is not None:

                        candidate_memory = (
                            db.query(Memory)
                            .filter(
                                Memory.id == candidate_id,
                                Memory.user_id == current_user.id
                            )
                            .first()
                        )

                        # Only merge memories from the same category

                        if (
                            candidate_memory
                            and (candidate_memory.category or "").strip().lower()
                            == category.lower()
                        ):

                            existing_memory = candidate_memory

                            print(
                                "Similar memory detected:",
                                candidate_memory.title,
                                "| distance:",
                                similar_memory.get("distance")
                            )

            # STEP 4: UPDATE OR CREATE MEMORY

            if existing_memory:

                unchanged = (
                    (existing_memory.title or "").strip() == title
                    and (existing_memory.content or "").strip() == content
                    and existing_memory.artist == artist
                    and (existing_memory.category or "").strip().lower()
                    == category.lower()
                )

                if unchanged:

                    unchanged_count += 1

                    print(
                        "Existing memory unchanged:",
                        title
                    )

                    continue

                existing_memory.title = title

                existing_memory.content = content

                existing_memory.category = category

                existing_memory.artist = artist

                updated_count += 1

                print(
                    "Existing memory updated:",
                    title
                )

            else:

                new_memory = Memory(
                    user_id=current_user.id,
                    title=title,
                    content=content,
                    category=category,
                    artist=artist
                )

                db.add(new_memory)

                new_count += 1

                print(
                    "New memory saved:",
                    title
                )

        # STEP 5: SAVE MEMORIES IN POSTGRESQL

        db.commit()

        print("New memories:", new_count)

        print("Updated memories:", updated_count)

        print("Unchanged memories:", unchanged_count)

        print("=================================================\n")

        # STEP 6: INDEX MEMORIES IN CHROMADB

        indexed_count = reindex_memories(db)

        # STEP 7: LOAD RECENT CONVERSATION HISTORY

        # Fetch the previous 6 messages before saving the current message.
        # This gives the AI context for follow-up questions.

        recent_chats = (
            db.query(ChatMessage)
            .filter(ChatMessage.user_id == current_user.id)
            .order_by(
                ChatMessage.created_at.desc(),
                ChatMessage.id.desc()
            )
            .limit(6)
            .all()
        )

        # Reverse so the oldest message appears first.

        recent_chats.reverse()

        conversation_history = []

        for chat in recent_chats:

            conversation_history.append(
                f"User: {chat.user_message}\n"
                f"MelodyMind: {chat.ai_response}"
            )

        # ==========================================
        # STEP 8: BUILD SPOTIFY MUSIC CONTEXT
        # ==========================================

        music_context_parts = []

        # 1. Get currently playing song

        try:
            current_track = await fetch_currently_playing_track(
                db,
                current_user.id
            )

            if current_track and current_track.get("is_playing"):

                music_context_parts.append(
                    "CURRENTLY PLAYING SONG:\n"
                    f"Song: {current_track.get('track_name')}\n"
                    f"Artist: {current_track.get('artist_names')}\n"
                    f"Album: {current_track.get('album_name')}"
                )

            else:
                music_context_parts.append(
                    "Currently playing: No active Spotify track detected."
                )

        except Exception as error:

            print("Currently playing context unavailable:", str(error))

            music_context_parts.append(
                "Currently playing: Information unavailable."
            )


        # 2. Get recent listening history from PostgreSQL
        #    (only this user's history)

        recent_tracks = (
            db.query(SpotifyPlayHistory)
            .filter(SpotifyPlayHistory.user_id == current_user.id)
            .order_by(
                SpotifyPlayHistory.played_at.desc(),
                SpotifyPlayHistory.id.desc()
            )
            .limit(20)
            .all()
        )

        if recent_tracks:

            history_lines = []

            for index, track in enumerate(recent_tracks, start=1):

                history_lines.append(
                    f"{index}. "
                    f"Song: {track.track_name} | "
                    f"Artist: {track.artist_names or 'Unknown'} | "
                    f"Album: {track.album_name or 'Unknown'} | "
                    f"Played at: {track.played_at}"
                )

            music_context_parts.append(
                "RECENT SPOTIFY LISTENING HISTORY:\n"
                + "\n".join(history_lines)
            )

        else:

            music_context_parts.append(
                "No Spotify listening history is saved yet."
            )


        music_context = "\n\n".join(music_context_parts)


        print("\n========== SPOTIFY AI CONTEXT ==========")
        print(music_context)
        print("========================================\n")


        # ==========================================
        # STEP 9: GENERATE AI RESPONSE
        # (run in a worker thread so the blocking Groq call
        #  does not freeze the async event loop)
        # ==========================================

        answer = await asyncio.to_thread(
            generate_response,
            message,
            current_user.id,
            conversation_history=conversation_history,
            music_context=music_context,
            playback_device_id=request.playback_device_id
        )

        if not answer:

            raise HTTPException(
                status_code=502,
                detail="AI returned an empty response"
            )

        # STEP 10: SAVE CHAT HISTORY

        saved_chat = ChatMessage(
            user_id=current_user.id,
            user_message=message,
            ai_response=answer
        )

        db.add(saved_chat)

        db.commit()

        db.refresh(saved_chat)

        # STEP 11: RETURN RESPONSE

        return {

            "id": saved_chat.id,

            "message": saved_chat.user_message,

            "response": saved_chat.ai_response,

            "user_message": saved_chat.user_message,

            "ai_response": saved_chat.ai_response,

            "created_at": saved_chat.created_at,

            "indexed_memories": indexed_count,

            "new_memories": new_count,

            "updated_memories": updated_count,

            "unchanged_memories": unchanged_count

        }

    except HTTPException:

        db.rollback()

        raise

    except Exception as error:

        db.rollback()

        print("\n========== AI CHAT ERROR ==========")

        print(str(error))

        print("===================================\n")

        raise HTTPException(
            status_code=500,
            detail=f"AI chat failed: {str(error)}"
        )


# ==========================================
# GET CHAT HISTORY
# ==========================================

@app.get("/api/chats")
def get_chats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    return (
        db.query(ChatMessage)
        .filter(ChatMessage.user_id == current_user.id)
        .order_by(ChatMessage.created_at.desc())
        .all()
    )


# ==========================================
# CHAT STATISTICS
# ==========================================

@app.get("/api/chat/stats")
def get_chat_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    total_chats = (
        db.query(func.count(ChatMessage.id))
        .filter(ChatMessage.user_id == current_user.id)
        .scalar()
    )

    total_memories = (
        db.query(func.count(Memory.id))
        .filter(Memory.user_id == current_user.id)
        .scalar()
    )

    category_counts = (
        db.query(
            Memory.category,
            func.count(Memory.id)
        )
        .filter(Memory.user_id == current_user.id)
        .group_by(Memory.category)
        .all()
    )

    categories = {
        category: count
        for category, count in category_counts
    }

    return {
        "total_chats": total_chats or 0,
        "total_memories": total_memories or 0,
        "categories": categories
    }


# ==========================================
# SONG LIBRARY API
# ==========================================

@app.post("/api/songs", status_code=201)
def create_song(
    song_data: SongCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    title = song_data.title.strip()

    if not title:
        raise HTTPException(
            status_code=400,
            detail="Song title cannot be empty"
        )

    artist = (song_data.artist or "").strip() or None

    # Check duplicates only for the logged-in user
    duplicate_query = db.query(Song).filter(
        Song.user_id == current_user.id,
        func.lower(Song.title) == title.lower()
    )

    if artist:
        duplicate_query = duplicate_query.filter(
            func.lower(Song.artist) == artist.lower()
        )
    else:
        duplicate_query = duplicate_query.filter(
            (Song.artist.is_(None)) | (Song.artist == "")
        )

    existing = duplicate_query.first()

    if existing:
        return existing

    song = Song(
        user_id=current_user.id,
        title=title,
        artist=artist,
        album=song_data.album,
        artwork_url=song_data.artwork_url,
        spotify_url=song_data.spotify_url,
        source=song_data.source,
        status="discovered",
        is_wishlisted=False
    )

    try:
        db.add(song)
        db.commit()
        db.refresh(song)
        return song

    except Exception as error:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Could not save song: {str(error)}"
        )


@app.get("/api/songs")
def get_songs(
    wishlist: bool | None = None,
    search: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Only show this user's songs
    query = db.query(Song).filter(
        Song.user_id == current_user.id
    )

    if wishlist is not None:
        query = query.filter(
            Song.is_wishlisted == wishlist
        )

    if search and search.strip():
        term = f"%{search.strip()}%"

        query = query.filter(
            (Song.title.ilike(term))
            | (Song.artist.ilike(term))
            | (Song.album.ilike(term))
        )

    return query.order_by(
        Song.created_at.desc(),
        Song.id.desc()
    ).all()


# IMPORTANT: Keep stats before /{song_id}
@app.get("/api/songs/stats")
def get_song_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    total = db.query(
        func.count(Song.id)
    ).filter(
        Song.user_id == current_user.id
    ).scalar() or 0

    wishlisted = db.query(
        func.count(Song.id)
    ).filter(
        Song.user_id == current_user.id,
        Song.is_wishlisted.is_(True)
    ).scalar() or 0

    discovered = db.query(
        func.count(Song.id)
    ).filter(
        Song.user_id == current_user.id,
        Song.status == "discovered"
    ).scalar() or 0

    return {
        "total_songs": total,
        "wishlisted_songs": wishlisted,
        "discovered_songs": discovered
    }


@app.get("/api/songs/{song_id}")
def get_song(
    song_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    song = db.query(Song).filter(
        Song.id == song_id,
        Song.user_id == current_user.id
    ).first()

    if not song:
        raise HTTPException(
            status_code=404,
            detail="Song not found"
        )

    return song


@app.put("/api/songs/{song_id}")
def update_song(
    song_id: int,
    song_data: SongUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    song = db.query(Song).filter(
        Song.id == song_id,
        Song.user_id == current_user.id
    ).first()

    if not song:
        raise HTTPException(
            status_code=404,
            detail="Song not found"
        )

    try:
        update_data = song_data.model_dump(
            exclude_unset=True
        )

        for field, value in update_data.items():
            setattr(song, field, value)

        db.commit()
        db.refresh(song)

        return song

    except Exception as error:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Could not update song: {str(error)}"
        )


@app.delete("/api/songs/{song_id}")
def delete_song(
    song_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    song = db.query(Song).filter(
        Song.id == song_id,
        Song.user_id == current_user.id
    ).first()

    if not song:
        raise HTTPException(
            status_code=404,
            detail="Song not found"
        )

    try:
        db.delete(song)
        db.commit()

        return {
            "message": "Song deleted successfully",
            "song_id": song_id
        }

    except Exception as error:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Could not delete song: {str(error)}"
        )


# ==========================================
# ROOT: SERVE REACT DASHBOARD
# ==========================================

@app.get("/")
def root():

    if FRONTEND_INDEX.is_file():

        return FileResponse(
            str(FRONTEND_INDEX)
        )

    return {
        "message": "MelodyMind API is running",
        "status": "running",
        "docs": "/docs",
        "health": "/health",
        "metrics": "/metrics",
        "instruction": "Run npm run build inside the frontend folder."
    }


# ==========================================
# SERVE REACT STATIC ASSETS
# ==========================================

# Keep this mount at the VERY END.
# All API routes (including /metrics) must be registered before this mount.

if FRONTEND_DIST.is_dir():

    app.mount(
        "/",
        StaticFiles(
            directory=str(FRONTEND_DIST),
            html=True
        ),
        name="frontend"
    )

    print("MelodyMind React dashboard enabled.")

else:

    print("React frontend build not found.")

    print("Run npm run build inside the frontend folder.")