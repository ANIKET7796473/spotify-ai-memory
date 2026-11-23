import { useEffect, useRef, useState } from "react";
import { spotifyAPI } from "./api";

function SpotifyPlayer({ onDeviceReady }) {
  const [player, setPlayer] = useState(null);
  const [deviceId, setDeviceId] = useState(null);
  const [status, setStatus] = useState("Initializing...");
  const [error, setError] = useState("");

  const callbackRef = useRef(onDeviceReady);

  useEffect(() => {
    callbackRef.current = onDeviceReady;
  }, [onDeviceReady]);

  useEffect(() => {
    let spotifyPlayer;
    let cancelled = false;
    let sdkTimeout;

    const initializePlayer = async () => {
      if (cancelled || !window.Spotify?.Player) return;

      try {
        setStatus("Getting Spotify token...");
        setError("");

        spotifyPlayer = new window.Spotify.Player({
          name: "MelodyMind Web Player",

          getOAuthToken: async (callback) => {
            try {
              const data = await spotifyAPI.getWebPlayerToken();

              if (!data?.access_token) {
                throw new Error("Spotify access token missing.");
              }

              callback(data.access_token);
            } catch (err) {
              setError(err.message);
              setStatus("Token error");
            }
          },

          volume: 0.5,
        });

        setPlayer(spotifyPlayer);
        setStatus("Connecting to Spotify...");

        spotifyPlayer.addListener("ready", ({ device_id }) => {
          if (cancelled) return;

          setDeviceId(device_id);
          callbackRef.current?.(device_id);
          setStatus("Ready to play");
          setError("");

          console.log("MelodyMind Spotify device ready");
        });

        spotifyPlayer.addListener("not_ready", () => {
          setDeviceId(null);
          callbackRef.current?.(null);
          setStatus("Device disconnected");
        });

        spotifyPlayer.addListener(
          "initialization_error",
          ({ message }) => {
            setError(message);
            setStatus("Initialization failed");
          }
        );

        spotifyPlayer.addListener(
          "authentication_error",
          ({ message }) => {
            setError(message);
            setStatus("Authentication failed");
          }
        );

        spotifyPlayer.addListener("account_error", ({ message }) => {
          setError(message);
          setStatus("Account error");
        });

        spotifyPlayer.addListener("playback_error", ({ message }) => {
          setError(message);
          setStatus("Playback error");
        });

        const connected = await spotifyPlayer.connect();

        if (cancelled) return;

        if (!connected) {
          setStatus("Connection failed");
          setError("Spotify could not connect. Try reconnecting.");
        }
      } catch (err) {
        if (!cancelled) {
          setStatus("Player error");
          setError(err.message);
        }
      }
    };

    const handleSDKReady = () => {
      clearTimeout(sdkTimeout);
      initializePlayer();
    };

    if (window.Spotify?.Player) {
      initializePlayer();
    } else {
      window.onSpotifyWebPlaybackSDKReady = handleSDKReady;

      sdkTimeout = setTimeout(() => {
        if (!window.Spotify?.Player && !cancelled) {
          setStatus("SDK loading failed");
          setError("Spotify SDK did not load. Check your internet connection.");
        }
      }, 15000);
    }

    return () => {
      cancelled = true;
      clearTimeout(sdkTimeout);

      if (spotifyPlayer) {
        spotifyPlayer.disconnect();
      }

      callbackRef.current?.(null);
    };
  }, []);

  const reconnectPlayer = async () => {
    try {
      setError("");
      setStatus("Checking Spotify connection...");

      const statusData = await spotifyAPI.getStatus();

      // This MelodyMind user has not connected Spotify yet:
      // send them to Spotify's authorization page.
      if (!statusData?.connected) {
        setStatus("Opening Spotify authorization...");

        const loginData = await spotifyAPI.getLoginUrl();

        if (!loginData?.url) {
          throw new Error("Spotify authorization URL not received.");
        }

        window.location.href = loginData.url;
        return;
      }

      if (!player) {
        window.location.reload();
        return;
      }

      setStatus("Reconnecting player...");

      const connected = await player.connect();

      if (!connected) {
        setStatus("Connection failed");
        setError("Spotify could not reconnect.");
      }
    } catch (err) {
      setStatus("Connection failed");
      setError(err.message || "Could not connect Spotify.");
    }
  };

  return (
    <div style={{ padding: "15px 0" }}>
      <h2>🎵 MelodyMind Spotify Player</h2>

      <p>
        <strong>Status:</strong> {status}
      </p>

      {deviceId && (
        <p style={{ color: "#16c784" }}>
          Spotify browser device is ready.
        </p>
      )}

      {error && (
        <p style={{ color: "#ff5555" }}>
          {error}
        </p>
      )}

      <button onClick={reconnectPlayer}>
        Reconnect Spotify
      </button>
    </div>
  );
}

export default SpotifyPlayer;