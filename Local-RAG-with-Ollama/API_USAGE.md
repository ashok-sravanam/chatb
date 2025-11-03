# Sky Transport Solutions Chatbot API - Usage Guide

## Quick Start

### 1. Extract Q&A Cache from Chat Logs

First, extract questions and answers from your chat logs:

```bash
python utils/extract_qa_cache.py
```

This will:
- Parse `chats_-axIPuDMOj7l1k3LYouMw_2025-10-01~2025-11-02.json`
- Extract Q&A pairs
- Save to `cache/qa_cache.db`

### 2. Start the FastAPI Backend

```bash
cd Local-RAG-with-Ollama
uvicorn api.chatbot_api:app --host 0.0.0.0 --port 8000
```

The API will be available at `http://localhost:8000`

### 3. Test the API

**Health Check:**
```bash
curl http://localhost:8000/api/health
```

**Chat Endpoint:**
```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "tell me about DOT registration"}'
```

### 4. Run Streamlit Frontend

```bash
streamlit run 3_chatbot.py
```

## API Endpoints

### POST /api/chat

Main chatbot endpoint.

**Request:**
```json
{
  "message": "What is IFTA?",
  "user_id": "optional-user-id",
  "session_id": "optional-session-id"
}
```

**Response:**
```json
{
  "answer": "Full response text...",
  "simplified_answer": "Simple version...",
  "cached": true,
  "response_time_ms": 45,
  "sources": ["https://skytransportsolutions.com/ifta.html"],
  "cache_type": "memory"
}
```

### GET /api/health

Health check endpoint.

### GET /api/cache/stats

Get cache statistics.

### POST /api/cache/refresh

Refresh cache (admin endpoint).

## Environment Variables

Add to `.env`:

```env
# API Configuration
API_HOST=0.0.0.0
API_PORT=8000
API_BASE_URL=http://localhost:8000

# Cache Configuration
CACHE_DB_PATH=./cache/qa_cache.db
USER_DB_PATH=./cache/users.db

# Enable/Disable Features
USE_API=true
ENABLE_CACHE=true
ENABLE_SIMPLIFICATION=true
```

## Performance

- **Cached responses:** <100ms
- **Cache misses (RAG):** <3 seconds
- **Language simplification:** Automatic based on complexity

## Integration with Website

To integrate with your website, use JavaScript:

```javascript
async function askChatbot(message, userId = null) {
  const response = await fetch('http://your-api-url:8000/api/chat', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      message: message,
      user_id: userId
    })
  });
  
  const data = await response.json();
  return data.simplified_answer; // or data.answer for full version
}
```

## Troubleshooting

1. **API not responding:** Check if uvicorn is running
2. **Slow responses:** Run `python utils/extract_qa_cache.py` to populate cache
3. **Import errors:** Make sure all dependencies are installed: `pip install -r requirements.txt`

