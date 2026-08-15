# Weather MCP Server

A Model Context Protocol (MCP) server providing real-time weather data and forecasting capabilities through the Open-Meteo API. Designed to run as a Databricks App and integrate with AI assistants for weather-related queries.

## Overview

This MCP server exposes three primary tools for weather analysis:
* **Current Weather** - Real-time conditions including temperature, humidity, wind
* **Weather Forecast** - Multi-day forecasts with precipitation probabilities
* **Umbrella Prediction** - Smart recommendations based on precipitation heuristics

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                   AI Assistant / Client                  │
│              (Databricks Assistant, Claude)              │
└───────────────────────┬─────────────────────────────────┘
                        │
                        │ MCP Protocol
                        │ (Tool Calls)
                        ▼
┌─────────────────────────────────────────────────────────┐
│              weather_mcp_server.py (FastMCP)            │
│  ┌────────────────────────────────────────────────────┐ │
│  │  @mcp.tool() get_current_weather()                 │ │
│  │  @mcp.tool() get_forecast()                        │ │
│  │  @mcp.tool() predict_umbrella_needed()             │ │
│  └────────────────────┬───────────────────────────────┘ │
└───────────────────────┼─────────────────────────────────┘
                        │
                        │ Python API
                        ▼
┌─────────────────────────────────────────────────────────┐
│              weather_adapter.py (HTTP Client)            │
│  ┌────────────────────────────────────────────────────┐ │
│  │  _parse_location()     - Geocoding                 │ │
│  │  _weathercode_to_description() - WMO decoder       │ │
│  │  get_current_weather() - Current conditions        │ │
│  │  get_forecast()        - Multi-day forecast        │ │
│  │  predict_umbrella_needed() - Rain analysis         │ │
│  └────────────────────┬───────────────────────────────┘ │
└───────────────────────┼─────────────────────────────────┘
                        │
                        │ HTTPS
                        ▼
┌─────────────────────────────────────────────────────────┐
│                 Open-Meteo API (Public)                  │
│              https://api.open-meteo.com/v1              │
│  • Geocoding API   - City name → lat/lon               │
│  • Forecast API    - Weather data & predictions         │
│  • No auth required - Free tier available               │
└─────────────────────────────────────────────────────────┘
```

## Setup Instructions

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

Required packages:
* `fastmcp>=0.2.0` - MCP server framework
* `requests>=2.31.0` - HTTP client
* `databricks-sdk>=0.38.0` - Databricks integration

### 2. Deploy as Databricks App

```bash
# Navigate to the mcp_server directory
cd mcp_server

# Deploy the app (requires Databricks CLI configured)
databricks apps create weather-mcp-server --source-code-path .

# Start the app
databricks apps start weather-mcp-server

# Check status
databricks apps get weather-mcp-server
```

### 3. Local Testing

```bash
# Run the server locally
python weather_mcp_server.py

# The server will start on the default MCP transport
# Connect your MCP client (e.g., Claude Desktop) to test
```

## Available Tools

### 1. `get_current_weather`

**Description**: Retrieves real-time weather conditions for any location.

**Parameters**:
* `location` (str, required): City name or "lat,lon" coordinates

**Returns**:
```json
{
  "location": "San Francisco",
  "latitude": 37.7749,
  "longitude": -122.4194,
  "temperature": 62.5,
  "conditions": "Partly cloudy",
  "humidity": 75,
  "wind_speed": 12.3,
  "timestamp": "2024-01-15T14:30:00"
}
```

**Example Usage**:
```python
# By city name
get_current_weather(location="London")

# By coordinates
get_current_weather(location="51.5074,-0.1278")
```

---

### 2. `get_forecast`

**Description**: Provides multi-day weather forecast with daily summaries.

**Parameters**:
* `location` (str, required): City name or "lat,lon" coordinates
* `days` (int, optional): Number of forecast days (1-16, default: 7)

**Returns**:
```json
{
  "location": "Tokyo",
  "latitude": 35.6762,
  "longitude": 139.6503,
  "forecast": [
    {
      "date": "2024-01-16",
      "temperature_max": 45.3,
      "temperature_min": 32.1,
      "conditions": "Light rain",
      "precipitation_probability": 70,
      "precipitation_sum": 5.2
    },
    ...
  ]
}
```

**Example Usage**:
```python
# 7-day forecast (default)
get_forecast(location="Paris")

# 3-day forecast
get_forecast(location="35.6762,139.6503", days=3)
```

---

### 3. `predict_umbrella_needed`

**Description**: Analyzes precipitation forecast and provides umbrella recommendation.

**Heuristic Logic**:
* **≥ 60% precipitation** → Umbrella recommended (high risk)
* **40-59% precipitation** → Umbrella suggested (moderate risk)
* **< 40% precipitation** → Umbrella not needed (low risk)

**Parameters**:
* `location` (str, required): City name or "lat,lon" coordinates
* `target_date` (str, optional): Date in YYYY-MM-DD format (default: tomorrow)

**Returns**:
```json
{
  "location": "Seattle",
  "latitude": 47.6062,
  "longitude": -122.3321,
  "date": "2024-01-17",
  "umbrella_needed": true,
  "recommendation": "Yes, bring an umbrella - high chance of rain",
  "precipitation_probability": 85,
  "precipitation_sum": 12.4,
  "conditions": "Moderate rain",
  "temperature_max": 52.0,
  "temperature_min": 45.0
}
```

**Example Usage**:
```python
# Predict for tomorrow (default)
predict_umbrella_needed(location="Seattle")

# Predict for specific date
predict_umbrella_needed(location="London", target_date="2024-01-20")
```

## Demonstration Examples

### Example 1: Planning a Trip

**User Query**: "I'm traveling to Paris next week. Should I pack an umbrella?"

**Tool Calling Sequence**:
1. `get_forecast(location="Paris", days=7)`
2. Analyze precipitation probabilities across the week
3. `predict_umbrella_needed(location="Paris", target_date="2024-01-22")` for specific days

**Expected Response**: "Based on the 7-day forecast, Paris will have moderate rain on Jan 18 (65% chance) and Jan 20 (80% chance). I recommend packing an umbrella for your trip."

---

### Example 2: Current Conditions Check

**User Query**: "What's the weather like in Tokyo right now?"

**Tool Calling Sequence**:
1. `get_current_weather(location="Tokyo")`

**Expected Response**: "Tokyo is currently 45°F with partly cloudy skies. Humidity is at 68% with winds at 8 mph."

---

### Example 3: Multi-Location Comparison

**User Query**: "Compare the weather in New York and Los Angeles for the next 3 days."

**Tool Calling Sequence**:
1. `get_forecast(location="New York", days=3)`
2. `get_forecast(location="Los Angeles", days=3)`
3. Compare temperature ranges and precipitation

**Expected Response**: "New York will be cooler (38-42°F) with 60% chance of snow on Jan 17. Los Angeles will be warmer (58-72°F) and sunny with no precipitation expected."

---

### Example 4: Umbrella Decision for Tomorrow

**User Query**: "Do I need an umbrella in Seattle tomorrow?"

**Tool Calling Sequence**:
1. `predict_umbrella_needed(location="Seattle")`

**Expected Response**: "Yes, bring an umbrella - high chance of rain. Seattle has an 85% precipitation probability tomorrow with expected rainfall of 12.4mm. Moderate rain is forecasted with temperatures between 45-52°F."

## Agent System Prompt

When integrating this MCP server with an AI assistant, use the following system prompt:

```
You are a weather assistant with access to real-time weather data through the Weather MCP Server. You can provide current conditions, forecasts, and umbrella recommendations for any location worldwide.

## Available Tools

1. **get_current_weather(location)** - Get real-time weather conditions
   * Use for: "What's the weather like...", "Current conditions...", "Temperature in..."
   * Input: City name or "lat,lon" coordinates

2. **get_forecast(location, days)** - Get multi-day weather forecast
   * Use for: "Forecast for...", "Weather next week...", "Will it rain..."
   * Input: City name or coordinates, optionally number of days (default 7)

3. **predict_umbrella_needed(location, target_date)** - Umbrella recommendation
   * Use for: "Do I need an umbrella...", "Should I bring...", "Will I get wet..."
   * Input: City name or coordinates, optionally specific date (default tomorrow)

## Tool Calling Order

* For **current conditions** → Call `get_current_weather()` directly
* For **future planning** → Start with `get_forecast()` to get overview, then use `predict_umbrella_needed()` for specific recommendations
* For **umbrella decisions** → Call `predict_umbrella_needed()` directly (it internally fetches forecast data)
* For **location clarification** → If user provides ambiguous location, ask for clarification or use coordinates

## Best Practices

1. **Location Handling**:
   * Accept both city names ("London") and coordinates ("51.5074,-0.1278")
   * If geocoding fails, suggest nearby major cities or ask for coordinates

2. **Temperature Units**: All temperatures are in Fahrenheit. Convert to Celsius if user requests (C = (F - 32) × 5/9)

3. **Precipitation Interpretation**:
   * < 40% → Low risk, no umbrella needed
   * 40-59% → Moderate risk, consider umbrella
   * ≥ 60% → High risk, bring umbrella

4. **Error Handling**: If a tool returns an error, explain the issue clearly and suggest alternatives

5. **Context Awareness**: Remember previously queried locations to provide comparative insights

## Example Interactions

**User**: "What's the weather in San Francisco?"
**Assistant**: *Calls get_current_weather("San Francisco")* → "San Francisco is currently 62°F with partly cloudy skies. Humidity is at 75% with gentle winds at 12 mph."

**User**: "Do I need an umbrella tomorrow?"
**Assistant**: "I need to know your location. Which city are you in?"
**User**: "Seattle"
**Assistant**: *Calls predict_umbrella_needed("Seattle")* → "Yes, bring an umbrella - high chance of rain. Seattle has an 85% precipitation probability tomorrow with 12.4mm expected rainfall."

**User**: "What's the forecast for Paris next week?"
**Assistant**: *Calls get_forecast("Paris", 7)* → "Paris 7-day forecast: Mostly mild (42-55°F) with rain likely on Jan 18 (65% chance) and Jan 20 (80% chance). Pack an umbrella for your trip."
```

## Technical Details

### WMO Weather Codes

The adapter maps WMO weather codes to human-readable descriptions:
* `0` - Clear sky
* `1-3` - Mainly clear to overcast
* `45-48` - Fog
* `51-57` - Drizzle (light to freezing)
* `61-67` - Rain (slight to freezing)
* `71-77` - Snow
* `80-82` - Rain showers
* `85-86` - Snow showers
* `95-99` - Thunderstorms

### API Rate Limits

Open-Meteo free tier limits:
* 10,000 API calls per day
* No authentication required
* Fair use policy applies

For production use, consider:
* Caching responses (TTL: 10-15 minutes for current weather)
* Rate limiting on the MCP server side
* Upgrading to Open-Meteo commercial tier if needed

### Error Handling

All tools return error objects on failure:
```json
{"error": "Error message describing the issue"}
```

Common error scenarios:
* Invalid location → "Location not found: XYZ"
* Invalid date → "Invalid date format. Use YYYY-MM-DD: ABC"
* API timeout → "Weather service unavailable: Connection timeout"
* Date out of range → "Target date must be within 16 days"

## Troubleshooting

### Server Won't Start
* Verify all dependencies installed: `pip install -r requirements.txt`
* Check Python version ≥ 3.8
* Review logs: `databricks apps logs weather-mcp-server`

### Geocoding Failures
* Try using coordinates instead of city name: `"lat,lon"`
* Check spelling of city name
* Use major city names (e.g., "New York" instead of "NYC")

### API Timeouts
* Check internet connectivity
* Verify Open-Meteo API status: https://open-meteo.com
* Increase timeout in `weather_adapter.py` if needed

## Contributing

To extend functionality:
1. Add new methods to `weather_adapter.py` for additional Open-Meteo endpoints
2. Expose methods as `@mcp.tool()` functions in `weather_mcp_server.py`
3. Update this README with new tool documentation
4. Test thoroughly with various locations and edge cases

## License

This project is provided as-is for demonstration purposes.

## Resources

* Open-Meteo API Documentation: https://open-meteo.com/en/docs
* FastMCP Documentation: https://github.com/jlowin/fastmcp
* Model Context Protocol Specification: https://modelcontextprotocol.io
* Databricks Apps Documentation: https://docs.databricks.com/apps/
