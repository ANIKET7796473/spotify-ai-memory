import { useEffect, useState } from "react";
import { spotifyAPI } from "./api";

function SpotifyPlayer() {
  const [player, setPlayer] = useState(null);
  const [deviceId, setDeviceId] = useState(null);
  const [status, setStatus] = useState("Initializing...");
  const [error, setError] = useState("");

  useEffect(() => {
    let spotifyPlayer;

    const initializePlayer = () => {
      if (!window.Spotify) {
        setError("Spotify SDK could not be loaded.");
        return;
      }

      spotifyPlayer = new window.Spotify.Player({
        name: "MelodyMind Web Player",

        getOAuthToken: async (callback) => {
          try {
            const data = await spotifyAPI.getWebPlayerToken();
            callback(data.access_token);
          } catch (err) {
            setError(err.message);
          }
        },

        volume: 0.5,
      });

      spotifyPlayer.addListener("ready", ({ device_id }) => {
        setDeviceId(device_id);
        setStatus("Ready to connect");
        console.log("Spotify device ID:", device_id);
      });

      spotifyPlayer.addListener("not_ready", () => {
        setStatus("Device is offline");
      });

      spotifyPlayer.addListener("initialization_error", ({ message }) => {
        setError(message);
      });

      spotifyPlayer.addListener("authentication_error", ({ message }) => {
        setError(message);
      });

      spotifyPlayer.addListener("account_error", ({ message }) => {
        setError(message);
      });

      spotifyPlayer.addListener("playback_error", ({ message }) => {
        setError(message);
      });

      spotifyPlayer.connect().then((success) => {
        if (!success) {
          setStatus("Connection failed");
        }
      });

      setPlayer(spotifyPlayer);
    };

    if (window.Spotify) {
      initializePlayer();
    } else {
      window.onSpotifyWebPlaybackSDKReady = initializePlayer;
    }

    return () => {
      window.onSpotifyWebPlaybackSDKReady = null;
      if (spotifyPlayer) {
        spotifyPlayer.disconnect();
      }
    };
  }, []);

  const connectPlayer = async () => {
    if (!player) return;

    setError("");
    setStatus("Connecting...");

    const success = await player.connect();

    if (success) {
      setStatus("Connected");
    } else {
      setStatus("Connection failed");
    }
  };

  return (
    <div className="spotify-player">
      <h2>{"\u{1F3B5}"} MelodyMind Spotify Player</h2>

      <p>Status: {status}</p>

      {deviceId && <p>Device ID: {deviceId}</p>}

      <button onClick={connectPlayer} disabled={!player}>
        Reconnect Spotify
      </button>

      {error && <p style={{ color: "red" }}>{error}</p>}
    </div>
  );
}

export default SpotifyPlayer;