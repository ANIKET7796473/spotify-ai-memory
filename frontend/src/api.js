export const API_BASE_URL =
  import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";


// ==========================================
// AUTHENTICATION TOKEN MANAGEMENT
// ==========================================

export const authStorage = {
  getToken() {
    return localStorage.getItem("melodymind_token");
  },

  saveToken(token) {
    localStorage.setItem("melodymind_token", token);
  },

  clearToken() {
    localStorage.removeItem("melodymind_token");
  },
};


// ==========================================
// COMMON API REQUEST FUNCTION
// (automatically attaches the JWT token)
// ==========================================

async function request(endpoint, options = {}) {
  const token = authStorage.getToken();

  const response = await fetch(
    `${API_BASE_URL}${endpoint}`,
    {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(token
          ? { Authorization: `Bearer ${token}` }
          : {}),
        ...options.headers,
      },
    }
  );

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));

    throw new Error(
      errorData.detail || `API error: ${response.status}`
    );
  }

  if (response.status === 204) {
    return null;
  }

  return response.json();
}


// ==========================================
// QUERY STRING HELPER
// Skips undefined, null and empty values
// ==========================================

function buildQuery(params = {}) {
  const cleanParams = {};

  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      cleanParams[key] = value;
    }
  });

  const query = new URLSearchParams(cleanParams).toString();

  return query ? `?${query}` : "";
}


// ==========================================
// AUTHENTICATION API
// ==========================================

export const authAPI = {
  register(data) {
    return request("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  login(data) {
    return request("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  getMe() {
    return request("/api/auth/me");
  },

  logout() {
    authStorage.clearToken();
  },
};


// ==========================================
// MEMORY API
// ==========================================

export const memoriesAPI = {
  getAll(params = {}) {
    return request(`/api/memories${buildQuery(params)}`);
  },

  getById(id) {
    return request(`/api/memories/${id}`);
  },

  create(memory) {
    return request("/api/memories", {
      method: "POST",
      body: JSON.stringify(memory),
    });
  },

  update(id, memory) {
    return request(`/api/memories/${id}`, {
      method: "PUT",
      body: JSON.stringify(memory),
    });
  },

  delete(id) {
    return request(`/api/memories/${id}`, {
      method: "DELETE",
    });
  },
};


// ==========================================
// CHAT API
// ==========================================

export const chatAPI = {
  sendMessage(message, playbackDeviceId = null) {
    return request("/api/chat", {
      method: "POST",
      body: JSON.stringify({
        message,
        playback_device_id: playbackDeviceId,
      }),
    });
  },

  getHistory(params = {}) {
    return request(`/api/chats${buildQuery(params)}`);
  },

  getStats() {
    return request("/api/chat/stats");
  },
};


// ==========================================
// SONG LIBRARY API
// ==========================================

export const songsAPI = {
  getAll(params = {}) {
    return request(`/api/songs${buildQuery(params)}`);
  },

  getById(id) {
    return request(`/api/songs/${id}`);
  },

  create(song) {
    return request("/api/songs", {
      method: "POST",
      body: JSON.stringify(song),
    });
  },

  update(id, song) {
    return request(`/api/songs/${id}`, {
      method: "PUT",
      body: JSON.stringify(song),
    });
  },

  delete(id) {
    return request(`/api/songs/${id}`, {
      method: "DELETE",
    });
  },

  getStats() {
    return request("/api/songs/stats");
  },

  getWishlist() {
    return request("/api/songs?wishlist=true");
  },
};


// ==========================================
// HEALTH API
// ==========================================

export const healthAPI = {
  check() {
    return request("/health");
  },
};


// ==========================================
// MCP API
// ==========================================

export const mcpAPI = {
  getStatus() {
    return request("/api/mcp/status");
  },

  getTools() {
    return request("/api/mcp/tools");
  },
};


// ==========================================
// SPOTIFY WEB PLAYER API
// ==========================================

export const spotifyAPI = {
  getStatus() {
    return request("/api/spotify/status");
  },

  getLoginUrl() {
    return request("/api/spotify/login-url");
  },

  getWebPlayerToken() {
    return request("/api/spotify/web-player-token");
  },
};