# Weather Assistant Chat 🌤️

A **ChatGPT-like chat interface** powered by:
- 🤖 **Databricks Foundation Model** (Llama 3.3 70B) with tool calling
- 🔧 **MCP Tools** for real-time weather data
- 💾 **Lakebase Postgres** for chat history

## Architecture

```
User → Flask UI → Databricks FM (with tools) → MCP Server → Weather API
                        ↓
                   Lakebase
                (chat history)
```

## Features

✅ **ChatGPT-like UI** - Clean, modern chat interface  
✅ **Real-time Weather** - Via MCP tools (get_current_weather, get_forecast, predict_umbrella_needed)  
✅ **Tool Calling** - LLM automatically calls appropriate weather tools  
✅ **Chat History** - Persisted in Lakebase, restored on refresh  
✅ **Session Management** - Start new conversations anytime  

## MCP Tools Available

1. **`get_current_weather(location)`**
   - Get current conditions, temperature, humidity, wind

2. **`get_forecast(location, days)`**
   - Multi-day forecast (1-16 days)

3. **`predict_umbrella_needed(location, target_date)`**
   - Smart umbrella prediction with reasoning

## Quick Start

### 1. Setup Lakebase Project

Ensure your Lakebase project exists (the MCP server should have already created it):

```bash
# Check if project exists
databricks lakebase projects get weather-intelligence-lakebase
```

### 2. Create Flask Secret

```bash
# Generate a random secret key
python -c "import secrets; print(secrets.token_hex(32))"

# Store it in Databricks secrets
databricks secrets create-scope weather-chat
databricks secrets put-secret weather-chat flask-secret --string-value "<your-generated-secret>"
```

### 3. Deploy the App

```bash
cd /Users/<your-email>/weather_agent_with_mcp_powers

# Deploy as Databricks App
databricks apps deploy weather-chat-app --source-code-path .
```

### 4. Access the Chat UI

Once deployed, navigate to:
```
https://weather-chat-app-<workspace-id>.cloud.databricksapps.com
```

## Example Conversations

**User:** "What's the weather in Chicago?"

**Assistant:**  
*Calls `get_current_weather("Chicago")`*  
"Chicago is currently 72°F with partly cloudy skies. Humidity is 65% with light winds from the southwest at 8 mph. It's a pleasant day!"

**User:** "Will it rain in Seattle tomorrow?"

**Assistant:**  
*Calls `predict_umbrella_needed("Seattle")`*  
"Yes, you'll need an umbrella tomorrow in Seattle. There's an 85% chance of rain with showers expected throughout the day. Rainfall totals of 0.3 inches are predicted."

## Technical Details

### Backend Flow

1. **User sends message** → Flask `/api/chat` endpoint
2. **Load conversation history** from Lakebase
3. **Call Databricks FM** with system prompt + history + tools
4. **If LLM requests tools:**
   - Make HTTP POST to MCP server: `POST /call/{tool_name}`
   - Get weather data from MCP server
   - Add tool result to conversation
   - Call LLM again with tool results
5. **Save all messages** (user, assistant, tool) to Lakebase
6. **Return response** to frontend

### Frontend

- Pure HTML/CSS/JavaScript (no frameworks)
- Real-time typing indicators
- Auto-resizing text input
- Chat history persistence
- Example prompts for first-time users

### Database Schema

**`chat_sessions`**
```sql
session_id TEXT PRIMARY KEY
user_email TEXT
created_at TIMESTAMPTZ
last_active_at TIMESTAMPTZ
```

**`chat_messages`**
```sql
id SERIAL PRIMARY KEY
session_id TEXT (FK)
role TEXT (user | assistant | tool)
content TEXT
tool_calls JSONB
tool_call_id TEXT
created_at TIMESTAMPTZ
```

## Troubleshooting

### "MCP server not responding"

Check if the MCP server is running:
```bash
databricks apps list | grep weather-mcp-server
databricks apps logs weather-mcp-server
```

### "Database connection failed"

Verify Lakebase project:
```bash
databricks lakebase projects get weather-intelligence-lakebase
```

### "Tool calls not working"

Check that `MCP_SERVER_URL` in `app.yaml` points to your deployed MCP server.

## Development

Run locally:

```bash
# Set environment variables
export MCP_SERVER_URL="https://weather-mcp-server-<id>.aws.databricksapps.com/mcp"
export LAKEBASE_PROJECT="weather-intelligence-lakebase"
export LAKEBASE_BRANCH="main"

# Run Flask app
python chat_app.py

# Open browser
open http://localhost:8080
```

## What's Next?

🎨 **Customize the UI** - Edit `templates/chat.html`  
🔧 **Add more tools** - Extend the MCP server with new weather tools  
📊 **Analytics** - Query chat logs in Lakebase for insights  
🌐 **Share** - Deploy and share the URL with your team  

---

**Built with:**
- Databricks Foundation Models
- Databricks Apps
- Lakebase Postgres
- MCP (Model Context Protocol)
- Flask + vanilla JS
