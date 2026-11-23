import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { memoriesAPI, chatAPI, healthAPI } from "./api";
import SongLibrary from "./SongLibrary";
import "./App.css";
import SpotifyRecentlyPlayed from "./SpotifyRecentlyPlayed";
import SpotifyPlayer from "./SpotifyPlayer";

const NAV_ITEMS = [
  { id: "overview", icon: "▦", label: "Overview" },
  { id: "memories", icon: "▤", label: "Memory Library" },
  { id: "songs", icon: "♫", label: "Music Library" },
  { id: "wishlist", icon: "♥", label: "Wishlist" },
  { id: "profile", icon: "♫", label: "Music Profile" },
  { id: "assistant", icon: "✧", label: "AI Assistant" },
];

const SUGGESTIONS = [
  "Which singer do I like?",
  "Recommend songs based on my preferences",
  "What do you remember about my music taste?",
  "Suggest some relaxing songs",
];

function formatDate(value) {
  if (!value) return "Recently";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Recently"
    : date.toLocaleString([], {
        dateStyle: "medium",
        timeStyle: "short",
      });
}

function getInitials(value = "MelodyMind") {
  return value.slice(0, 1).toUpperCase();
}

function App() {
  const [activePage, setActivePage] = useState("overview");
  const [memories, setMemories] = useState([]);
  const [chats, setChats] = useState([]);
  const [health, setHealth] = useState("checking");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("all");

  const [memoryForm, setMemoryForm] = useState({
    title: "",
    content: "",
    category: "music",
    artist: "",
  });

  const [message, setMessage] = useState("");
  const [sending, setSending] = useState(false);
  const messagesEndRef = useRef(null);

  // Spotify Web Playback SDK device ID (set by <SpotifyPlayer />)
  const [playbackDeviceId, setPlaybackDeviceId] = useState(null);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError("");

    // Check backend health independently
    try {
      const healthData = await healthAPI.check();

      setHealth(
        healthData?.status === "healthy" ? "online" : "offline"
      );
    } catch (healthError) {
      setHealth("offline");
      console.error("Backend health check failed:", healthError);
    }

    // Load memories and chats independently
    const [memoryResult, chatResult] = await Promise.allSettled([
      memoriesAPI.getAll({ limit: 500 }),
      chatAPI.getHistory({ limit: 100 }),
    ]);

    const loadErrors = [];

    if (memoryResult.status === "fulfilled") {
      const memoryData = memoryResult.value;
      setMemories(Array.isArray(memoryData) ? memoryData : []);
    } else {
      console.error("Memory API failed:", memoryResult.reason);
      loadErrors.push(
        "Could not load memories: " +
          (memoryResult.reason?.message || "Unknown error")
      );
    }

    if (chatResult.status === "fulfilled") {
      const chatData = chatResult.value;
      setChats(Array.isArray(chatData) ? [...chatData].reverse() : []);
    } else {
      console.error("Chat API failed:", chatResult.reason);
      loadErrors.push(
        "Could not load chat history: " +
          (chatResult.reason?.message || "Unknown error")
      );
    }

    // Show every load problem together so one error never hides another
    if (loadErrors.length > 0) {
      setError(loadErrors.join(" | "));
    }

    setLoading(false);
  }, []);

  const loadMemories = useCallback(async () => {
    try {
      const data = await memoriesAPI.getAll({ limit: 500 });
      setMemories(Array.isArray(data) ? data : []);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  const loadChats = useCallback(async () => {
    try {
      const data = await chatAPI.getHistory({ limit: 100 });
      setChats(Array.isArray(data) ? [...data].reverse() : []);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chats, sending, activePage]);

  const categories = useMemo(() => {
    return [
      "all",
      ...new Set(
        memories
          .map((item) => item.category)
          .filter(Boolean)
      ),
    ];
  }, [memories]);

  const filteredMemories = useMemo(() => {
    return memories.filter((item) => {
      const matchesCategory =
        category === "all" || item.category === category;

      const term = search.toLowerCase().trim();
      const matchesSearch =
        !term ||
        [item.title, item.content, item.artist, item.category]
          .filter(Boolean)
          .some((value) => value.toLowerCase().includes(term));

      return matchesCategory && matchesSearch;
    });
  }, [memories, search, category]);

  const musicMemories = useMemo(() => {
    return memories.filter((item) => {
      const text = `${item.category || ""} ${item.title || ""} ${item.content || ""}`;
      return /music|artist|song|singer|album|genre|preference/i.test(text);
    });
  }, [memories]);

  const artists = useMemo(() => {
    const names = memories
      .map((item) => item.artist)
      .filter(Boolean);

    return [...new Set(names)];
  }, [memories]);

  const stats = [
    {
      icon: "▤",
      label: "Memory Storage",
      value: memories.length,
      description: "Total memories saved",
      tone: "purple",
    },
    {
      icon: "♫",
      label: "Music Collection",
      value: musicMemories.length,
      description: "Music-related memories",
      tone: "green",
    },
    {
      icon: "♪",
      label: "Artist Profile",
      value: artists.length,
      description: "Unique artists saved",
      tone: "orange",
    },
    {
      icon: "✧",
      label: "AI Activity",
      value: chats.length,
      description: "Saved conversations",
      tone: "blue",
    },
  ];

  async function handleCreateMemory(event) {
    event.preventDefault();
    setError("");

    if (!memoryForm.title.trim() || !memoryForm.content.trim()) {
      setError("Please enter a memory title and content.");
      return;
    }

    try {
      await memoriesAPI.create({
        title: memoryForm.title.trim(),
        content: memoryForm.content.trim(),
        category: memoryForm.category,
        artist: memoryForm.artist.trim() || null,
      });

      setMemoryForm({
        title: "",
        content: "",
        category: "music",
        artist: "",
      });

      await loadMemories();
    } catch (err) {
      setError(`Could not save memory: ${err.message}`);
    }
  }

  async function handleDeleteMemory(id) {
    const confirmed = window.confirm(
      "Are you sure you want to delete this memory?"
    );

    if (!confirmed) return;

    try {
      await memoriesAPI.delete(id);
      await loadMemories();
    } catch (err) {
      setError(`Could not delete memory: ${err.message}`);
    }
  }

  async function handleSendMessage(event, suggestedMessage) {
    event?.preventDefault();

    const text = (suggestedMessage ?? message).trim();
    if (!text || sending) return;

    setMessage("");
    setSending(true);
    setError("");

    // Show the user's message immediately.
    const temporaryId = `temporary-${Date.now()}`;

    setChats((previous) => [
      ...previous,
      {
        id: temporaryId,
        user_message: text,
        ai_response: "",
        pending: true,
      },
    ]);

    try {
      // Pass the Spotify device ID so the backend can play on this browser
      const result = await chatAPI.sendMessage(text, playbackDeviceId);

      setChats((previous) => [
        ...previous.filter((chat) => chat.id !== temporaryId),
        {
          id: result.id,
          user_message: result.user_message ?? result.message ?? text,
          ai_response: result.ai_response ?? result.response ?? "",
          created_at: result.created_at,
        },
      ]);

      // Reload from PostgreSQL so the UI matches saved history.
      await loadChats();
    } catch (err) {
      setChats((previous) =>
        previous.filter((chat) => chat.id !== temporaryId)
      );
      setMessage(text);
      setError(`Message could not be sent: ${err.message}`);
    } finally {
      setSending(false);
    }
  }

  function openAssistant() {
    setActivePage("assistant");
  }

  function renderMemoryCard(memory) {
    return (
      <article className="memory-card" key={memory.id}>
        <div className="memory-card-top">
          <span className="category-tag">
            {memory.category || "general"}
          </span>
          <button
            className="delete-button"
            onClick={() => handleDeleteMemory(memory.id)}
            title="Delete memory"
          >
            Delete
          </button>
        </div>

        <h3>{memory.title}</h3>
        <p>{memory.content}</p>

        {memory.artist && (
          <div className="memory-artist">
            <span>♫</span> {memory.artist}
          </div>
        )}

        <div className="memory-date">
          {formatDate(memory.created_at)}
        </div>
      </article>
    );
  }

  function renderOverview() {
    return (
      <>
        <section className="hero-card">
          <div className="hero-copy">
            <span className="eyebrow">YOUR PERSONAL MUSIC SPACE</span>
            <h1>
              Welcome to <span>MelodyMind.</span>
            </h1>
            <p>
              Your music preferences, memories and AI conversations,
              all in one place.
            </p>
            <button className="primary-button hero-button" onClick={openAssistant}>
              Start a conversation <span>→</span>
            </button>
          </div>

          <div className="hero-art" aria-hidden="true">
            <div className="music-orbit orbit-one">✧</div>
            <div className="music-orbit orbit-two">♫</div>
            <div className="music-disc">♫</div>
            <div className="music-orbit orbit-three">♪</div>
          </div>
        </section>

        <section className="stats-grid">
          {stats.map((stat) => (
            <article className="stat-card" key={stat.label}>
              <div className={`stat-icon ${stat.tone}`}>{stat.icon}</div>
              <div className="stat-label">{stat.label}</div>
              <div className="stat-value">{stat.value}</div>
              <div className="stat-description">{stat.description}</div>
            </article>
          ))}
        </section>

        <section className="section-block">
          <div className="section-heading">
            <div>
              <h2>Quick actions</h2>
              <p>Choose what you want to do today.</p>
            </div>
          </div>

          <div className="quick-actions">
            <button onClick={() => setActivePage("memories")}>
              <span className="action-icon green">▤</span>
              <span>
                <strong>Explore memories</strong>
                <small>View your saved information</small>
              </span>
              <span className="action-arrow">→</span>
            </button>

            <button onClick={() => setActivePage("profile")}>
              <span className="action-icon orange">♫</span>
              <span>
                <strong>View music profile</strong>
                <small>Explore your music preferences</small>
              </span>
              <span className="action-arrow">→</span>
            </button>

            <button onClick={openAssistant}>
              <span className="action-icon blue">✧</span>
              <span>
                <strong>Chat with MelodyMind</strong>
                <small>Ask your personal AI assistant</small>
              </span>
              <span className="action-arrow">→</span>
            </button>
          </div>
        </section>

        <section className="section-block">
          <div className="section-heading">
            <div>
              <h2>Recently saved memories</h2>
              <p>Your latest additions to MelodyMind.</p>
            </div>
            <button className="text-button" onClick={() => setActivePage("memories")}>
              View all →
            </button>
          </div>

          {memories.length ? (
            <div className="memory-grid">
              {memories.slice(0, 4).map(renderMemoryCard)}
            </div>
          ) : (
            <div className="empty-panel">
              <span>▤</span>
              <h3>No memories yet</h3>
              <p>Save your first music memory to get started.</p>
              <button className="primary-button" onClick={() => setActivePage("memories")}>
                Add a memory
              </button>
            </div>
          )}
        </section>
      </>
    );
  }

  function renderMemories() {
    return (
      <>
        <section className="section-heading page-section-heading">
          <div>
            <h2>Your Memory Library</h2>
            <p>Manage the information MelodyMind remembers about you.</p>
          </div>
          <span className="count-pill">{memories.length} memories</span>
        </section>

        <section className="panel memory-create-panel">
          <div className="panel-title">
            <div className="panel-icon green">＋</div>
            <div>
              <h3>Add a new memory</h3>
              <p>Save a song, artist, preference or personal detail.</p>
            </div>
          </div>

          <form className="memory-form" onSubmit={handleCreateMemory}>
            <div className="form-row">
              <label>
                Memory title
                <input
                  value={memoryForm.title}
                  onChange={(e) =>
                    setMemoryForm({ ...memoryForm, title: e.target.value })
                  }
                  placeholder="e.g. Favorite artist"
                  required
                />
              </label>

              <label>
                Category
                <select
                  value={memoryForm.category}
                  onChange={(e) =>
                    setMemoryForm({ ...memoryForm, category: e.target.value })
                  }
                >
                  <option value="music">Music</option>
                  <option value="artist">Artist</option>
                  <option value="song">Song</option>
                  <option value="preference">Preference</option>
                  <option value="general">General</option>
                </select>
              </label>
            </div>

            <label>
              Memory content
              <textarea
                value={memoryForm.content}
                onChange={(e) =>
                  setMemoryForm({ ...memoryForm, content: e.target.value })
                }
                placeholder="Tell MelodyMind what it should remember..."
                required
              />
            </label>

            <label>
              Artist name <span className="optional">(optional)</span>
              <input
                value={memoryForm.artist}
                onChange={(e) =>
                  setMemoryForm({ ...memoryForm, artist: e.target.value })
                }
                placeholder="e.g. Arijit Singh"
              />
            </label>

            <button className="primary-button form-submit" type="submit">
              Save memory <span>＋</span>
            </button>
          </form>
        </section>

        <section className="panel">
          <div className="section-heading">
            <div>
              <h3>All memories</h3>
              <p>Search and filter your saved information.</p>
            </div>
            <button className="secondary-button" onClick={loadMemories}>
              ↻ Refresh
            </button>
          </div>

          <div className="filter-row">
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search memories, artists, content..."
            />

            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            >
              {categories.map((item) => (
                <option value={item} key={item}>
                  {item === "all" ? "All categories" : item}
                </option>
              ))}
            </select>
          </div>

          <div className="results-caption">
            Showing {filteredMemories.length} of {memories.length} memories
          </div>

          {filteredMemories.length ? (
            <div className="memory-grid">
              {filteredMemories.map(renderMemoryCard)}
            </div>
          ) : (
            <div className="empty-panel">
              <span>⌕</span>
              <h3>No matching memories</h3>
              <p>Try a different search or category.</p>
            </div>
          )}
        </section>
      </>
    );
  }

  function renderProfile() {
    return (
      <>
        <section className="profile-hero">
          <div className="profile-avatar">♫</div>
          <div>
            <span className="eyebrow">YOUR PERSONAL MUSIC IDENTITY</span>
            <h2>Your Music Profile</h2>
            <p>A view of your music preferences stored in MelodyMind.</p>
          </div>
        </section>

        <section className="stats-grid profile-stats">
          <article className="stat-card">
            <div className="stat-icon green">♫</div>
            <div className="stat-label">Music memories</div>
            <div className="stat-value">{musicMemories.length}</div>
            <div className="stat-description">Music-related records</div>
          </article>
          <article className="stat-card">
            <div className="stat-icon orange">♪</div>
            <div className="stat-label">Artists</div>
            <div className="stat-value">{artists.length}</div>
            <div className="stat-description">Unique artist names</div>
          </article>
          <article className="stat-card">
            <div className="stat-icon purple">▤</div>
            <div className="stat-label">All memories</div>
            <div className="stat-value">{memories.length}</div>
            <div className="stat-description">Stored in your library</div>
          </article>
        </section>
        <SpotifyRecentlyPlayed />

        <section className="panel">
          <div className="section-heading">
            <div>
              <h3>Artists you have saved</h3>
              <p>Artist names found in your saved memory records.</p>
            </div>
          </div>

          {artists.length ? (
            <div className="artist-grid">
              {artists.map((artist) => (
                <div className="artist-card" key={artist}>
                  <div className="artist-avatar">♫</div>
                  <strong>{artist}</strong>
                  <span>Saved artist</span>
                </div>
              ))}
            </div>
          ) : (
            <div className="empty-panel">
              <span>♫</span>
              <h3>No artist names saved yet</h3>
              <p>Add an artist to a memory to build your profile.</p>
              <button className="primary-button" onClick={() => setActivePage("memories")}>
                Add artist memory
              </button>
            </div>
          )}
        </section>

        <section className="panel">
          <div className="section-heading">
            <div>
              <h3>Music-related memories</h3>
              <p>Records identified by their category or title.</p>
            </div>
            <button className="text-button" onClick={() => setActivePage("memories")}>
              Open library →
            </button>
          </div>
          {musicMemories.length ? (
            <div className="memory-grid">
              {musicMemories.slice(0, 6).map(renderMemoryCard)}
            </div>
          ) : (
            <div className="empty-panel">
              <p>No music-related memories found.</p>
            </div>
          )}
        </section>
      </>
    );
  }

  function renderAssistant() {
    return (
      <>
        <section className="assistant-intro">
          <div className="assistant-logo">♫</div>
          <div className="assistant-intro-copy">
            <span className="eyebrow">POWERED BY GROQ + RAG</span>
            <h2>Meet MelodyMind AI</h2>
            <p>Your personal music assistant, powered by your saved memories.</p>
          </div>
          <div className="assistant-status">
            <span className="live-dot" /> AI Assistant
          </div>
        </section>

        <section className="chat-panel">
          <div className="chat-header">
            <div>
              <h3>Conversation</h3>
              <p>Your previous conversations are saved automatically.</p>
            </div>
            <button className="secondary-button" onClick={loadChats}>
              ↻ Refresh history
            </button>
          </div>

          <div className="chat-messages">
            {chats.length === 0 && !sending ? (
              <div className="chat-empty">
                <div className="chat-empty-icon">♫</div>
                <h2>How can I help you today?</h2>
                <p>
                  Ask about your music preferences, discover new songs,
                  or explore recommendations based on your memories.
                </p>

                <div className="suggestion-grid">
                  {SUGGESTIONS.map((suggestion) => (
                    <button
                      key={suggestion}
                      onClick={() => handleSendMessage(null, suggestion)}
                      disabled={sending}
                    >
                      <span>✧</span>
                      {suggestion}
                      <span className="suggestion-arrow">↗</span>
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <>
                {chats.map((chat) => (
                  <div className="conversation-pair" key={chat.id}>
                    <div className="chat-bubble user-bubble">
                      <div className="chat-role">YOU</div>
                      <p>{chat.user_message ?? chat.message}</p>
                      <div className="chat-date">
                        {formatDate(chat.created_at)}
                      </div>
                    </div>

                    <div className="chat-bubble ai-bubble">
                      <div className="chat-role">♫ MELODYMIND</div>
                      <p>
                        {chat.pending
                          ? "Thinking..."
                          : chat.ai_response ?? chat.response}
                      </p>
                    </div>
                  </div>
                ))}

                <div ref={messagesEndRef} />
              </>
            )}

            {sending && chats.length === 0 && (
              <div className="typing-indicator">MelodyMind is thinking...</div>
            )}
          </div>

          <form
            className="chat-form"
            onSubmit={(event) => handleSendMessage(event)}
          >
            <input
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder="Ask MelodyMind anything about music..."
              disabled={sending}
            />
            <button
              className="primary-button send-button"
              type="submit"
              disabled={!message.trim() || sending}
            >
              {sending ? "Sending..." : "Send"} <span>➤</span>
            </button>
          </form>

          <p className="chat-note">
            MelodyMind uses your saved memories to personalize responses.
          </p>
        </section>
      </>
    );
  }

  const pageTitles = {
    overview: "Overview",
    memories: "Memory Library",
    songs: "Music Library",
    wishlist: "Wishlist",
    profile: "Music Profile",
    assistant: "AI Assistant",
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">♫</div>
          <div>
            <h2>MelodyMind</h2>
            <p>PERSONAL AI MUSIC</p>
          </div>
        </div>

        <div className="workspace-label">WORKSPACE</div>

        <nav className="navigation">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              className={`nav-item ${activePage === item.id ? "active" : ""}`}
              onClick={() => setActivePage(item.id)}
            >
              <span className="nav-icon">{item.icon}</span>
              {item.label}
              {activePage === item.id && <span className="nav-indicator" />}
            </button>
          ))}
        </nav>

        <div className="sidebar-promo">
          <div className="promo-icon">✧</div>
          <h3>Your music. Your memory.</h3>
          <p>A personal AI assistant that learns your music preferences.</p>
          <button onClick={openAssistant}>Talk to MelodyMind →</button>
        </div>

        <div className="sidebar-bottom">
          <div className="backend-label">Backend status</div>
          <div className="backend-status">
            <span className={`status-dot ${health}`} />
            <span>
              {health === "online"
                ? "Connected"
                : health === "checking"
                  ? "Checking..."
                  : "Unavailable"}
            </span>
            <button onClick={loadDashboard} title="Refresh backend status">
              ↻
            </button>
          </div>
          <div className="sidebar-copyright">MelodyMind © 2026</div>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb">
            <span>Workspace</span>
            <span>/</span>
            <strong>{pageTitles[activePage]}</strong>
          </div>

          <div className="topbar-right">
            <div className="system-status">
              <span className={`status-dot ${health}`} />
              {health === "online" ? "System online" : "System offline"}
            </div>
            <div className="user-avatar">{getInitials()}</div>
          </div>
        </header>

        <div className="page-title-row">
          <div>
            <h1>{pageTitles[activePage]}</h1>
            <p>Manage your personal music intelligence workspace.</p>
          </div>
          <button className="secondary-button page-refresh" onClick={loadDashboard}>
            ↻ Refresh data
          </button>
        </div>

        {error && (
          <div className="alert error-alert">
            <span>!</span>
            <p>{error}</p>
            <button onClick={() => setError("")}>×</button>
          </div>
        )}

        {loading ? (
          <div className="loading-panel">
            <div className="loader" />
            <h3>Loading your MelodyMind workspace</h3>
            <p>Connecting to your saved memories and conversations...</p>
          </div>
        ) : (
          <div className="page-content">
            <SpotifyPlayer onDeviceReady={setPlaybackDeviceId} />

            {activePage === "overview" && renderOverview()}
            {activePage === "memories" && renderMemories()}

            {activePage === "songs" && (
              <SongLibrary wishlistOnly={false} />
            )}

            {activePage === "wishlist" && (
              <SongLibrary wishlistOnly={true} />
            )}

            {activePage === "profile" && renderProfile()}
            {activePage === "assistant" && renderAssistant()}
          </div>
        )}
      </main>
    </div>
  );
}

export default App;