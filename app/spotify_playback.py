
import asyncio
import httpx
import sys
import traceback

from app.database import get_db
from app.spotify_routes import get_valid_access_token


SPOTIFY_API = "https://api.spotify.com/v1"


async def _play_song(song_name: str, artist: str = ""):

    db_generator = get_db()
    db = next(db_generator)

    try:
        # Get a valid Spotify access token
        access_token = await get_valid_access_token(db)

        headers = {
            "Authorization": f"Bearer {access_token}"
        }

        # Search for the requested song
        query = f"track:{song_name}"

        if artist:
            query += f" artist:{artist}"

        async with httpx.AsyncClient(timeout=20) as client:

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

            # Get available Spotify devices
            devices_response = await client.get(
                f"{SPOTIFY_API}/me/player/devices",
                headers=headers
            )

            if devices_response.status_code != 200:
                return {
                    "error": "Could not find Spotify devices",
                    "details": devices_response.text
                }

            devices = devices_response.json().get(
                "devices", []
            )

            desktop_devices = [
                device for device in devices
                if device.get("type") == "Computer"
                and device.get("id")
            ]

            if not desktop_devices:
                return {
                    "error": (
                        "Spotify Desktop device not found. "
                        "Open Spotify Desktop and try again."
                    ),
                    "available_devices": [
                        {
                            "name": d.get("name"),
                            "type": d.get("type")
                        }
                        for d in devices
                    ]
                }

            # Prefer the active desktop device
            desktop = next(
                (
                    device for device in desktop_devices
                    if device.get("is_active")
                ),
                desktop_devices[0]
            )

            # Start playback
            play_response = await client.put(
                f"{SPOTIFY_API}/me/player/play",
                headers=headers,
                params={
                    "device_id": desktop["id"]
                },
                json={
                    "uris": [track_uri]
                }
            )

            if play_response.status_code != 204:
                return {
                    "error": "Spotify could not start playback",
                    "status_code": play_response.status_code,
                    "details": play_response.text
                }

            return {
                "success": True,
                "message": "Playback started successfully",
                "song": track.get("name"),
                "artist": ", ".join(
                    a["name"] for a in track.get("artists", [])
                ),
                "device": desktop.get("name"),
                "spotify_uri": track_uri
            }

    except Exception as error:
        return {
            "error": str(error),
            "traceback": traceback.format_exc()
        }
    finally:
        db_generator.close()


# Async function for MCP server
async def play_song_async(song_name: str, artist: str = ""):
    return await _play_song(song_name, artist)


# Sync function for normal scripts only
def play_song(song_name: str, artist: str = ""):
    return asyncio.run(_play_song(song_name, artist))
