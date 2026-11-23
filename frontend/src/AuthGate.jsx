import { useEffect, useState } from "react";
import App from "./App";
import { authAPI, authStorage } from "./api";

function AuthGate() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(true);
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  useEffect(() => {
    let active = true;

    async function verifySession() {
      const token = authStorage.getToken();

      if (!token) {
        if (active) setChecking(false);
        return;
      }

      try {
        const currentUser = await authAPI.getMe();

        if (active) setUser(currentUser);
      } catch (err) {
        authStorage.clearToken();

        if (active) setError("Your session expired. Please log in again.");
      } finally {
        if (active) setChecking(false);
      }
    }

    verifySession();

    return () => {
      active = false;
    };
  }, []);

  async function handleSubmit(event) {
    event.preventDefault();

    setError("");
    setSuccess("");

    if (!email.trim() || !password) {
      setError("Please enter your email and password.");
      return;
    }

    setLoading(true);

    try {
      if (mode === "register") {
        await authAPI.register({
          email: email.trim(),
          password,
        });

        setSuccess("Registration successful! Please log in.");
        setMode("login");
        setPassword("");
      } else {
        const result = await authAPI.login({
          email: email.trim(),
          password,
        });

        if (!result.access_token) {
          throw new Error("Login response did not contain an access token.");
        }

        authStorage.saveToken(result.access_token);

        const currentUser = await authAPI.getMe();
        setUser(currentUser);
      }
    } catch (err) {
      authStorage.clearToken();
      setError(err.message || "Something went wrong.");
    } finally {
      setLoading(false);
    }
  }

  function handleLogout() {
    authAPI.logout();
    setUser(null);
    setEmail("");
    setPassword("");
    setMode("login");
    setError("");
    setSuccess("You have been logged out.");
  }

  if (checking) {
    return (
      <div style={styles.loading}>
        <h2>MelodyMind</h2>
        <p>Checking your session...</p>
      </div>
    );
  }

  if (user?.role === "admin") {
    return (
      <div style={styles.loading}>
        <h2>MelodyMind Admin</h2>
        <p>Welcome, {user.email}</p>
        <p>The admin panel will be built in the next phase.</p>
        <button style={styles.button} onClick={handleLogout}>
          Logout
        </button>
      </div>
    );
  }

  if (user) {
    return <App />;
  }

  return (
    <div style={styles.page}>
      <div style={styles.card}>
        {/* Unicode escape avoids file-encoding corruption of the symbol */}
        <div style={styles.logo}>{"\u266B"}</div>

        <h1 style={styles.title}>MelodyMind</h1>
        <p style={styles.subtitle}>
          Your music. Your memory. Your AI assistant.
        </p>

        <div style={styles.tabs}>
          <button
            type="button"
            style={mode === "login" ? styles.activeTab : styles.tab}
            onClick={() => {
              setMode("login");
              setError("");
              setSuccess("");
            }}
          >
            Login
          </button>

          <button
            type="button"
            style={mode === "register" ? styles.activeTab : styles.tab}
            onClick={() => {
              setMode("register");
              setError("");
              setSuccess("");
            }}
          >
            Register
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          <label style={styles.label}>Email address</label>
          <input
            style={styles.input}
            type="email"
            placeholder="Enter your email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="email"
            required
          />

          <label style={styles.label}>Password</label>
          <input
            style={styles.input}
            type="password"
            placeholder="Enter your password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={
              mode === "login" ? "current-password" : "new-password"
            }
            required
          />

          {error && <p style={styles.error}>{error}</p>}
          {success && <p style={styles.success}>{success}</p>}

          <button
            type="submit"
            style={styles.button}
            disabled={loading}
          >
            {loading
              ? "Please wait..."
              : mode === "login"
                ? "Login to MelodyMind"
                : "Create Account"}
          </button>
        </form>

        <p style={styles.footer}>
          Personal AI Music Intelligence Platform
        </p>
      </div>
    </div>
  );
}

const styles = {
  page: {
    minHeight: "100vh",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    background: "#10101a",
    padding: "20px",
    color: "#ffffff",
    fontFamily: "Arial, sans-serif",
  },
  card: {
    width: "100%",
    maxWidth: "420px",
    background: "#1b1b29",
    padding: "36px",
    borderRadius: "16px",
    boxShadow: "0 15px 50px rgba(0,0,0,0.35)",
  },
  logo: {
    fontSize: "38px",
    textAlign: "center",
    color: "#a78bfa",
  },
  title: {
    textAlign: "center",
    marginBottom: "8px",
  },
  subtitle: {
    textAlign: "center",
    color: "#aaaabb",
    marginBottom: "28px",
  },
  tabs: {
    display: "flex",
    gap: "8px",
    marginBottom: "24px",
  },
  tab: {
    flex: 1,
    padding: "12px",
    background: "#29293b",
    color: "#ccccdd",
    border: "none",
    borderRadius: "8px",
    cursor: "pointer",
  },
  activeTab: {
    flex: 1,
    padding: "12px",
    background: "#7655df",
    color: "#ffffff",
    border: "none",
    borderRadius: "8px",
    cursor: "pointer",
  },
  label: {
    display: "block",
    marginBottom: "8px",
    marginTop: "16px",
    color: "#dddded",
  },
  input: {
    width: "100%",
    boxSizing: "border-box",
    padding: "13px",
    borderRadius: "8px",
    border: "1px solid #414158",
    background: "#11111c",
    color: "#ffffff",
    outline: "none",
  },
  button: {
    width: "100%",
    marginTop: "24px",
    padding: "14px",
    background: "#7655df",
    color: "#ffffff",
    border: "none",
    borderRadius: "8px",
    fontWeight: "bold",
    cursor: "pointer",
  },
  error: {
    color: "#ff7777",
    fontSize: "14px",
  },
  success: {
    color: "#62d69b",
    fontSize: "14px",
  },
  footer: {
    textAlign: "center",
    color: "#888899",
    fontSize: "12px",
    marginTop: "24px",
  },
  loading: {
    minHeight: "100vh",
    display: "flex",
    flexDirection: "column",
    alignItems: "center",
    justifyContent: "center",
    background: "#10101a",
    color: "#ffffff",
    fontFamily: "Arial, sans-serif",
  },
};

export default AuthGate;