import {
  useCallback,
  useEffect,
  useRef,
  useState
} from "react";

import { spotifyAPI, authStorage } from "./api";

const API_BASE =
  import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

const DASHBOARD_REFRESH_INTERVAL_MS = 15000;

// Builds the Authorization header only when a token exists
function authHeaders() {
  const token = authStorage.getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export default function SpotifyRecentlyPlayed() {
  const [tracks, setTracks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const isSyncingRef = useRef(false);
  const mountedRef = useRef(true);

  // 1. Load songs from PostgreSQL (up to 200)
  const loadTracks = useCallback(async () => {
    const response = await fetch(
      `${API_BASE}/api/spotify/recently-played?limit=200`,
      {
        headers: authHeaders()
      }
    );

    if (!response.ok) {
      throw new Error(
        "Could not load listening history from database."
      );
    }

    const data = await response.json();

    if (mountedRef.current) {
      setTracks(data.items || []);
    }

    return data;
  }, []);

  // 2. Check Spotify connection (uses authenticated API helper)
  const checkConnection = useCallback(async () => {
    const data = await spotifyAPI.getStatus();
    const isConnected = data.connected === true;

    if (mountedRef.current) {
      setConnected(isConnected);
    }

    return isConnected;
  }, []);

  // 3. Spotify sync function (Spotify returns at most 50 tracks per call)
  const performSync = useCallback(async () => {
    const response = await fetch(
      `${API_BASE}/api/spotify/recently-played/sync?limit=50`,
      {
        method: "POST",
        headers: authHeaders()
      }
    );

    const data = await response.json();

    if (!response.ok) {
      throw new Error(
        typeof data.detail === "string"
          ? data.detail
          : "Spotify sync failed."
      );
    }

    await loadTracks();

    return data;
  }, [loadTracks]);

  // 4. Manual sync using button
  const syncTracks = useCallback(async () => {
    if (isSyncingRef.current) return;

    isSyncingRef.current = true;

    setSyncing(true);
    setError("");
    setMessage("");

    try {
      const isConnected = await checkConnection();

      if (!isConnected) {
        throw new Error(
          "Please connect your Spotify account first."
        );
      }

      const data = await performSync();

      if (mountedRef.current) {
        setMessage(
          `${data.new_records_saved} new plays saved to PostgreSQL.`
        );
      }

    } catch (err) {
      if (mountedRef.current) {
        setError(err.message || "Something went wrong.");
      }
    } finally {
      isSyncingRef.current = false;

      if (mountedRef.current) {
        setSyncing(false);
      }
    }
  }, [checkConnection, performSync]);

  // 5. Connect Spotify (fetches the login URL with the JWT, then redirects)
  const connectSpotify = async () => {
    try {
      setError("");

      const data = await spotifyAPI.getLoginUrl();

      if (!data?.url) {
        throw new Error("Spotify login URL not received.");
      }

      window.location.href = data.url;
    } catch (err) {
      setError(err.message || "Could not connect Spotify.");
    }
  };

  // 6. Initial connection and database loading
  useEffect(() => {
    mountedRef.current = true;

    async function initialize() {
      setLoading(true);
      setError("");

      try {
        await checkConnection();
        await loadTracks();

      } catch (err) {
        if (mountedRef.current) {
          setError(err.message);
        }
      } finally {
        if (mountedRef.current) {
          setLoading(false);
        }
      }
    }

    initialize();

    return () => {
      mountedRef.current = false;
    };
  }, [checkConnection, loadTracks]);

  // 7. Automatic Spotify sync every 60 seconds (disabled for now)
  // useEffect(() => {
  //   if (!connected) return;
  //
  //   autoSyncTracks();
  //
  //   const intervalId = setInterval(() => {
  //     autoSyncTracks();
  //   }, AUTO_SYNC_INTERVAL_MS);
  //
  //   return () => {
  //     clearInterval(intervalId);
  //   };
  // }, [connected, autoSyncTracks]);

  // 8. Refresh dashboard from PostgreSQL every 15 seconds
  // (reads from your own database only, no Spotify requests)
  useEffect(() => {
    const intervalId = setInterval(() => {
      loadTracks().catch((err) => {
        console.error("Dashboard refresh error:", err);
      });
    }, DASHBOARD_REFRESH_INTERVAL_MS);

    return () => {
      clearInterval(intervalId);
    };
  }, [loadTracks]);

  // 9. Format played date
  function formatDate(value) {
    if (!value) return "Unknown play time";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
      return value;
    }

    return date.toLocaleString([], {
      dateStyle: "medium",
      timeStyle: "short"
    });
  }

  // 10. Dashboard UI
  return (
    <section className="panel spotify-recent-panel">

      <div className="section-heading">
        <div>
          <h3>Spotify Listening History</h3>

          <p>
            Recently played songs stored in your PostgreSQL database.
          </p>
        </div>

        <button
          className="secondary-button"
          onClick={syncTracks}
          disabled={syncing || !connected}
        >
          {syncing ? "Syncing..." : "↻ Sync Spotify"}
        </button>
      </div>

      {message && (
        <p className="spotify-sync-message">
          {message}
        </p>
      )}

      {error && (
        <div className="spotify-history-error">
          {error}
        </div>
      )}

      {!connected && !loading && (
        <div className="empty-panel">
          <h3>Spotify is not connected</h3>

          <p>
            Connect your account to sync your listening history.
          </p>

          <button
            className="primary-button"
            onClick={connectSpotify}
          >
            Connect Spotify
          </button>
        </div>
      )}

      {loading ? (
        <div className="empty-panel">
          <p>Loading saved listening history...</p>
        </div>
      ) : connected && tracks.length === 0 ? (
        <div className="empty-panel">
          <h3>No saved songs yet</h3>

          <p>
            Play songs on Spotify, then press Sync Spotify
            to save them to your history.
          </p>
        </div>
      ) : (
        tracks.length > 0 && (
          <div className="spotify-track-list">

            {tracks.map((track) => (
              <article
                className="spotify-track-card"
                key={track.id}
              >

                {track.artwork_url ? (
                  <img
                    className="spotify-track-artwork"
                    src={track.artwork_url}
                    alt={`${track.track_name} album artwork`}
                  />
                ) : (
                  <div className="spotify-track-placeholder">
                    ♫
                  </div>
                )}

                <div className="spotify-track-info">

                  <strong>{track.track_name}</strong>

                  <span>
                    {track.artist_names || "Unknown artist"}
                  </span>

                  <small>
                    {track.album_name || "Unknown album"}
                  </small>

                  <small>
                    Played: {formatDate(track.played_at)}
                  </small>

                </div>

                {track.spotify_url && (
                  <a
                    className="spotify-open-link"
                    href={track.spotify_url}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    Open ↗
                  </a>
                )}

              </article>
            ))}

          </div>
        )
      )}

    </section>
  );
}