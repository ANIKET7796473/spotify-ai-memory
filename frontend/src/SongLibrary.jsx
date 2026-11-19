
import { useCallback, useEffect, useState } from "react";
import { songsAPI } from "./api";

export default function SongLibrary({ wishlistOnly = false }) {
  const [songs, setSongs] = useState([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const [form, setForm] = useState({
    title: "",
    artist: "",
    album: "",
    spotify_url: "",
    artwork_url: "",
  });

  // Load songs from the backend
  const loadSongs = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const data = await songsAPI.getAll({
        wishlist: wishlistOnly ? "true" : undefined,
        search: search.trim() || undefined,
      });

      setSongs(Array.isArray(data) ? data : []);
    } catch (err) {
      setError(err.message || "Unable to load songs.");
    } finally {
      setLoading(false);
    }
  }, [wishlistOnly, search]);

  useEffect(() => {
    loadSongs();
  }, [loadSongs]);

  // Update form fields
  function handleFormChange(event) {
    const { name, value } = event.target;

    setForm((previous) => ({
      ...previous,
      [name]: value,
    }));
  }

  // Add a new song
  async function addSong(event) {
    event.preventDefault();

    if (!form.title.trim()) {
      setError("Please enter a song title.");
      return;
    }

    setSaving(true);
    setError("");

    try {
      await songsAPI.create({
        title: form.title.trim(),
        artist: form.artist.trim() || null,
        album: form.album.trim() || null,
        spotify_url: form.spotify_url.trim() || null,
        artwork_url: form.artwork_url.trim() || null,
        source: "manual",
      });

      setForm({
        title: "",
        artist: "",
        album: "",
        spotify_url: "",
        artwork_url: "",
      });

      await loadSongs();
    } catch (err) {
      setError(err.message || "Could not add the song.");
    } finally {
      setSaving(false);
    }
  }

  // Add or remove a song from wishlist
  async function toggleWishlist(song) {
    setError("");

    try {
      const newWishlistStatus = !song.is_wishlisted;

      await songsAPI.update(song.id, {
        is_wishlisted: newWishlistStatus,
        status: newWishlistStatus ? "wishlisted" : "discovered",
      });

      await loadSongs();
    } catch (err) {
      setError(err.message || "Could not update wishlist.");
    }
  }

  // Delete a song
  async function removeSong(id) {
    const confirmed = window.confirm(
      "Are you sure you want to delete this song?"
    );

    if (!confirmed) return;

    setError("");

    try {
      await songsAPI.delete(id);
      await loadSongs();
    } catch (err) {
      setError(err.message || "Could not delete the song.");
    }
  }

  return (
    <section className="song-library">

      {/* Page heading */}
      <div className="section-heading">
        <div>
          <h2>
            {wishlistOnly ? "Your Wishlist" : "Music Library"}
          </h2>

          <p>
            {wishlistOnly
              ? "Songs you want to listen to."
              : "Manage your personal music collection."}
          </p>
        </div>

        <span className="count-pill">
          {songs.length} songs
        </span>
      </div>

      {/* Add song form - hidden in Wishlist */}
      {!wishlistOnly && (
        <form
          className="panel memory-form"
          onSubmit={addSong}
        >
          <h3>Add a song</h3>

          <div className="form-row">
            <label>
              Song title

              <input
                type="text"
                name="title"
                value={form.title}
                onChange={handleFormChange}
                placeholder="Enter song title"
                required
              />
            </label>

            <label>
              Artist

              <input
                type="text"
                name="artist"
                value={form.artist}
                onChange={handleFormChange}
                placeholder="Enter artist name"
              />
            </label>
          </div>

          <div className="form-row">
            <label>
              Album

              <input
                type="text"
                name="album"
                value={form.album}
                onChange={handleFormChange}
                placeholder="Enter album name"
              />
            </label>

            <label>
              Spotify URL

              <input
                type="url"
                name="spotify_url"
                value={form.spotify_url}
                onChange={handleFormChange}
                placeholder="https://open.spotify.com/..."
              />
            </label>
          </div>

          <label>
            Artwork URL

            <input
              type="url"
              name="artwork_url"
              value={form.artwork_url}
              onChange={handleFormChange}
              placeholder="Optional image URL"
            />
          </label>

          <button
            className="primary-button"
            type="submit"
            disabled={saving}
          >
            {saving ? "Adding..." : "Add song"}
          </button>
        </form>
      )}

      {/* Search songs */}
      <div className="filter-row">
        <input
          type="search"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Search songs, artists or albums..."
        />
      </div>

      {/* Error message */}
      {error && (
        <div className="alert error-alert">
          <p>{error}</p>

          <button
            type="button"
            onClick={() => setError("")}
          >
            ×
          </button>
        </div>
      )}

      {/* Loading state */}
      {loading ? (
        <div className="loading-panel">
          <div className="loader" />
          <p>Loading songs...</p>
        </div>

      ) : songs.length > 0 ? (

        /* Display songs */
        <div className="song-grid">

          {songs.map((song) => (
            <article className="song-card" key={song.id}>

              {song.artwork_url ? (
                <img
                  className="song-artwork"
                  src={song.artwork_url}
                  alt={`${song.title} artwork`}
                  onError={(event) => {
                    event.currentTarget.style.display = "none";
                  }}
                />
              ) : (
                <div className="song-artwork song-placeholder">
                  ♫
                </div>
              )}

              <div className="song-info">
                <h3>{song.title}</h3>

                <p>
                  {song.artist || "Unknown artist"}
                </p>

                <small>
                  {song.album || "Album not provided"}
                </small>
              </div>

              <div className="song-actions">

                {/* Wishlist button */}
                <button
                  type="button"
                  className="secondary-button"
                  onClick={() => toggleWishlist(song)}
                >
                  {song.is_wishlisted
                    ? "♥ Wishlisted"
                    : "♡ Add to wishlist"}
                </button>

                {/* Spotify link */}
                {song.spotify_url && (
                  <a
                    className="secondary-button"
                    href={song.spotify_url}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    Open Spotify ↗
                  </a>
                )}

                {/* Delete button */}
                <button
                  type="button"
                  className="delete-button"
                  onClick={() => removeSong(song.id)}
                >
                  Delete
                </button>

              </div>
            </article>
          ))}

        </div>

      ) : (

        /* Empty state */
        <div className="empty-panel">
          <span>♫</span>

          <h3>No songs found</h3>

          <p>
            {wishlistOnly
              ? "Add songs to your wishlist from the Music Library."
              : "Add your first song to your music collection."}
          </p>
        </div>
      )}

    </section>
  );
}
