
import {
  useCallback,
  useEffect,
  useRef,
  useState
} from "react";

const API_BASE =
  import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

const AUTO_SYNC_INTERVAL_MS = 60000;
const DASHBOARD_REFRESH_INTERVAL_MS = 15000;

export default function SpotifyRecentlyPlayed() {
  const [tracks, setTracks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [lastAutoSync, setLastAutoSync] = useState(null);

  const isSyncingRef = useRef(false);
  const mountedRef = useRef(true);

  // 1. Load songs from PostgreSQL
  const loadTracks = useCallback(async () => {
    const response = await fetch(
      `${API_BASE}/api/spotify/recently-played?limit=50`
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

  // 2. Check Spotify connection
  const checkConnection = useCallback(async () => {
    const response = await fetch(
      `${API_BASE}/api/spotify/status`
    );

    if (!response.ok) {
      throw new Error("Could not check Spotify connection.");
    }

    const data = await response.json();
    const isConnected = data.connected === true;

    if (mountedRef.current) {
      setConnected(isConnected);
    }

    return isConnected;
  }, []);

  // 3. Common Spotify sync function
  const performSync = useCallback(async () => {
    const response = await fetch(
      `${API_BASE}/api/spotify/recently-played/sync?limit=50`,
      {
        method: "POST"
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

  // 5. Automatic Spotify sync
  const autoSyncTracks = useCallback(async () => {
    if (!connected || isSyncingRef.current) return;

    isSyncingRef.current = true;

    try {
      const data = await performSync();

      if (mountedRef.current) {
        setLastAutoSync(new Date());

        if (data.new_records_saved > 0) {
          setMessage(
            `${data.new_records_saved} new plays automatically saved to PostgreSQL.`
          );
        }
      }

      console.log("Automatic Spotify sync completed:", data);

    } catch (err) {
      console.error("Automatic Spotify sync error:", err);
    } finally {
      isSyncingRef.current = false;
    }
  }, [connected, performSync]);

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

  // 7. Automatic Spotify sync every 60 seconds
  useEffect(() => {
    if (!connected) return;

    // Sync immediately after connection
    autoSyncTracks();

    const intervalId = setInterval(() => {
      autoSyncTracks();
    }, AUTO_SYNC_INTERVAL_MS);

    return () => {
      clearInterval(intervalId);
    };
  }, [connected, autoSyncTracks]);

  // 8. Refresh dashboard from PostgreSQL every 15 seconds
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

          {connected && (
            <small>
              Auto-sync every 60 seconds
              {lastAutoSync && (
                <>
                  {" · Last synced "}
                  {lastAutoSync.toLocaleTimeString([], {
                    hour: "2-digit",
                    minute: "2-digit",
                    second: "2-digit"
                  })}
                </>
              )}
            </small>
          )}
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

          <a
            className="primary-button"
            href={`${API_BASE}/api/spotify/login`}
          >
            Connect Spotify
          </a>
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
            Play songs on Spotify. Your listening history
            will be collected automatically.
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
