import asyncio
import logging

import httpx

from app.database import get_db
from app.spotify_routes import get_valid_access_token


logger = logging.getLogger(__name__)

SPOTIFY_API = "https://api.spotify.com/v1"


async def _play_song(
    song_name: str,
    user_id: int,
    artist: str = "",
    device_id: str | None = None
):
    db_generator = get_db()
    db = next(db_generator)

    try:
        access_token = await get_valid_access_token(db, user_id)

        headers = {
            "Authorization": f"Bearer {access_token}"
        }

        query = f"track:{song_name}"

        if artist:
            query += f" artist:{artist}"

        async with httpx.AsyncClient(timeout=20) as client:

            # 1. Search for the song
            search_response = await client.get(
                f"{SPOTIFY_API}/search",
                headers=headers,
                params={
                    "q": query,
                    "type": "track",
                    "limit": 5
                }
            )

            if search_response.status_code != 200:
                return {
                    "error": "Spotify song search failed",
                    "status_code": search_response.status_code,
                    "details": search_response.text
                }

            tracks = search_response.json().get(
                "tracks", {}
            ).get("items", [])

            if not tracks:
                return {
                    "error": "Song not found on Spotify"
                }

            track = tracks[0]
            track_uri = track["uri"]

            # 2. Get available Spotify devices
            devices_response = await client.get(
                f"{SPOTIFY_API}/me/player/devices",
                headers=headers
            )

            if devices_response.status_code != 200:
                return {
                    "error": "Could not retrieve Spotify devices",
                    "status_code": devices_response.status_code,
                    "details": devices_response.text
                }

            devices = devices_response.json().get(
                "devices", []
            )

            if not devices:
                return {
                    "error": "No active Spotify devices found",
                    "message": (
                        "Open Spotify Web Player, start the player, "
                        "and wait until MelodyMind shows Connected."
                    )
                }

            # 3. Select the requested device
            if device_id:

                selected_device = next(
                    (
                        device for device in devices
                        if device.get("id") == device_id
                    ),
                    None
                )

                if not selected_device:
                    return {
                        "error": "Requested Spotify device not found",
                        "message": (
                            "The Web Player device ID was not found "
                            "in Spotify's available device list. "
                            "Reconnect the Web Player and try again."
                        ),
                        "requested_device_id": device_id,
                        "available_devices": [
                            {
                                "name": d.get("name"),
                                "type": d.get("type"),
                                "id": d.get("id"),
                                "is_active": d.get("is_active")
                            }
                            for d in devices
                        ]
                    }

            else:
                # 4. Automatically select an active device.
                # Do not restrict selection to Desktop/Computer.
                selected_device = next(
                    (
                        device for device in devices
                        if device.get("is_active")
                        and device.get("id")
                    ),
                    None
                )

                # If no device is active, use the first available one.
                if not selected_device:
                    selected_device = next(
                        (
                            device for device in devices
                            if device.get("id")
                        ),
                        None
                    )

                if not selected_device:
                    return {
                        "error": "No usable Spotify device found"
                    }

            # 5. Start playback on the selected device
            play_response = await client.put(
                f"{SPOTIFY_API}/me/player/play",
                headers=headers,
                params={
                    "device_id": selected_device["id"]
                },
                json={
                    "uris": [track_uri]
                }
            )

            if play_response.status_code != 204:
                return {
                    "error": "Spotify could not start playback",
                    "status_code": play_response.status_code,
                    "details": play_response.text,
                    "selected_device": selected_device.get("name")
                }

            # 6. Listening history is NOT saved here.
            # It will be saved by the automatic Spotify Recently Played
            # synchronization after playback.

            logger.info(
                "Spotify playback started: %s on %s",
                track.get("name"),
                selected_device.get("name")
            )

            return {
                "success": True,
                "message": "Playback started successfully",
                "song": track.get("name"),
                "artist": ", ".join(
                    a["name"]
                    for a in track.get("artists", [])
                ),
                "device": selected_device.get("name"),
                "device_id": selected_device.get("id"),
                "spotify_uri": track_uri,
                "database_saved": False,
                "history_sync": "pending"
            }

    except Exception:
        logger.exception("Spotify playback failed")

        return {
            "error": "An unexpected error occurred during Spotify playback."
        }

    finally:
        db.close()
        db_generator.close()


# Async function for MCP server
async def play_song_async(
    song_name: str,
    user_id: int,
    artist: str = "",
    device_id: str | None = None
):
    return await _play_song(
        song_name=song_name,
        user_id=user_id,
        artist=artist,
        device_id=device_id
    )


# Sync function for normal scripts only
def play_song(
    song_name: str,
    user_id: int,
    artist: str = "",
    device_id: str | None = None
):
    return asyncio.run(
        _play_song(
            song_name=song_name,
            user_id=user_id,
            artist=artist,
            device_id=device_id
        )
    )