# 🎵 MelodyMind – Spotify Personalized AI Memory System

**Your Music. Your Memories. Your AI Companion.**

MelodyMind is an AI-powered Spotify music assistant that remembers your listening preferences, understands your music history, and provides personalized music recommendations through natural-language conversations.

It combines Large Language Models (LLMs), Retrieval-Augmented Generation (RAG), Model Context Protocol (MCP), and Spotify integration to create an intelligent music experience.

## 🚀 Key Features

- **AI Music Assistant:** Chat with an AI assistant to discover music and explore your listening history.
- **Spotify Integration:** Connect with Spotify and access recently played tracks.
- **Personalized Music Memory:** Store and retrieve music-related memories using ChromaDB.
- **RAG Pipeline:** Retrieve relevant listening memories to generate context-aware AI responses.
- **AI-Powered Conversations:** Use Groq LLM (`openai/gpt-oss-20b`) for intelligent responses.
- **MCP Integration:** Use Model Context Protocol tools to interact with music data and Spotify playback.
- **Song Playback:** Play songs through Spotify integration.
- **PostgreSQL Database:** Store application data using PostgreSQL and SQLAlchemy.
- **Monitoring Dashboard:** Monitor backend and database metrics using Prometheus and Grafana.

## 🛠️ Tech Stack

| Category | Technologies |
|---|---|
| Frontend | React.js, Vite, JavaScript, CSS |
| Backend | Python, FastAPI |
| Database | PostgreSQL |
| Vector Database | ChromaDB |
| AI / LLM | Groq, GPT-OSS-20B |
| Embeddings | Sentence Transformers, all-MiniLM-L6-v2 |
| AI Architecture | RAG, MCP |
| Music Integration | Spotify API |
| Monitoring | Prometheus, Grafana |
| ORM | SQLAlchemy |
| Version Control | Git, GitHub |

## 🏗️ System Architecture

```text
              USER
                |
                v
         REACT FRONTEND
                |
                v
          FASTAPI BACKEND
                |
       +--------+---------+
       |        |         |
       v        v         v
    GROQ LLM  RAG ENGINE  SPOTIFY API
       |        |         |
       |        v         |
       |    CHROMADB      |
       |        |         |
       +--------+---------+
                |
                v
          MCP INTEGRATION
                |
       +--------+---------+
       |                  |
       v                  v
  SEARCH MEMORIES   SPOTIFY PLAYBACK

                |
                v
           POSTGRESQL
                |
                v
       PROMETHEUS + GRAFANA
```

## 📂 Project Structure

```text
spotify-ai-memory/
│
├── app/
│   ├── main.py
│   ├── ai_engine.py
│   ├── database.py
│   ├── models.py
│   ├── rag_engine.py
│   ├── mcp_client.py
│   ├── mcp_server.py
│   ├── spotify_playback.py
│   └── spotify_routes.py
│
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   ├── SongLibrary.jsx
│   │   ├── SpotifyRecentlyPlayed.jsx
│   │   ├── api.js
│   │   └── App.css
│   ├── package.json
│   └── vite.config.js
│
├── monitoring/
│   ├── docker-compose.yml
│   └── prometheus/
│       └── prometheus.yml
│
├── rebuild_index.py
├── test_groq.py
├── test_mcp.py
├── test_mcp_client.py
├── test_rag.py
├── view_chroma.py
├── .gitignore
└── README.md
```

## ⚙️ Installation and Setup

### 1. Clone the Repository

```bash
git clone https://github.com/ANIKET7796473/spotify-ai-memory.git
cd spotify-ai-memory
```

### 2. Backend Setup

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it on Windows:

```powershell
.venv\Scripts\activate
```

Install the required Python dependencies:

```bash
pip install fastapi uvicorn sqlalchemy psycopg[binary] python-dotenv chromadb sentence-transformers openai
```

Install any additional packages required by the application.

### 3. Configure Environment Variables

Create a `.env` file in the project root.

Configure your own credentials:

```env
DATABASE_URL=your_postgresql_connection_string

GROQ_API_KEY=your_groq_api_key

SPOTIFY_CLIENT_ID=your_spotify_client_id
SPOTIFY_CLIENT_SECRET=your_spotify_client_secret
```

Never upload your `.env` file or expose API credentials on GitHub.

### 4. Start the Backend

```bash
python -m uvicorn app.main:app --reload
```

Backend URL:

```text
http://127.0.0.1:8000
```

API documentation:

```text
http://127.0.0.1:8000/docs
```

### 5. Frontend Setup

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

Frontend URL:

```text
http://localhost:5173
```

### 6. Monitoring Setup

Make sure Docker Desktop is running.

Start monitoring services:

```bash
cd monitoring
docker compose up -d
```

Monitoring interfaces:

| Service | URL |
|---|---|
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3000 |
| PostgreSQL Exporter | http://localhost:9187 |

## 🧠 AI and RAG Workflow

MelodyMind uses a Retrieval-Augmented Generation architecture.

1. Collect music-related information and listening history.
2. Convert relevant text into vector embeddings.
3. Store embeddings in ChromaDB.
4. Retrieve relevant memories based on user questions.
5. Pass the retrieved context to the Groq LLM.
6. Generate personalized AI responses.

## 🔌 MCP Tools

The project integrates MCP tools for interacting with music-related functionality.

| Tool | Purpose |
|---|---|
| `search_memories` | Search previously stored music memories |
| `get_recently_played` | Retrieve recently played Spotify tracks |
| `play_song` | Trigger Spotify song playback |

## 📊 Monitoring and Observability

Prometheus and Grafana are used to monitor the application.

Monitoring includes:

- Backend health
- API request metrics
- API response-time metrics
- PostgreSQL database health
- Prometheus target status

## 🔮 Future Enhancements

- Deploy the complete application to cloud infrastructure.
- Add advanced personalized music recommendations.
- Improve long-term conversational memory.
- Add music mood and genre analysis.
- Implement advanced analytics and user listening insights.
- Enhance the AI agent with additional Spotify tools.

## 👨‍💻 Developer

**Aniket Kolekar**

Computer Science & Engineering | Python Developer | Data Science | Machine Learning | Generative AI | Agentic AI

- **GitHub:** https://github.com/ANIKET7796473
- **LinkedIn:** https://www.linkedin.com/in/aniket-kolekar-88ba3b2b0
- **Try MelodyMind here: https://melodymind-1.onrender.com/

---

⭐ If you find this project interesting, consider giving the repository a star!

**Built with Python, React, AI, and a passion for music.**
