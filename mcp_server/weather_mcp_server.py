"""Weather MCP Server.

FastMCP server exposing weather data tools via Model Context Protocol.
Provides current weather, forecasts, and umbrella recommendations.

Tools:
    - get_current_weather(location)
    - get_forecast(location, days)
    - predict_umbrella_needed(location, target_date)
    - initialize_trace_table()
    - get_session_traces(session_id, limit)
"""

import json
import logging
import os
import time
import uuid
from contextvars import ContextVar
from datetime import datetime
from functools import wraps

from fastmcp import FastMCP
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

import lakebase
from weather_adapter import WeatherAdapter

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Context variable to store request headers for accessing end-user identity
_request_context: ContextVar[dict] = ContextVar('request_context', default={})

# Context variable to store session ID for tracing
_session_id: ContextVar[str] = ContextVar('session_id', default=None)


def _get_end_user_email() -> str:
    """Get the actual end user's email from request headers, or fallback to service principal."""
    # Try to get from X-Forwarded-User header (Databricks App context)
    headers = _request_context.get()
    forwarded_user = headers.get('x-forwarded-user')
    if forwarded_user:
        return forwarded_user
    
    # Fallback: use service principal (local development or non-App contexts)
    from databricks.sdk import WorkspaceClient
    w = WorkspaceClient()
    return w.current_user.me().user_name or 'unknown@databricks.com'


# Initialize MCP server
mcp = FastMCP("Weather Data Provider")

# Initialize weather adapter
weather_adapter = WeatherAdapter()


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Middleware to capture HTTP headers containing end-user identity and generate session ID."""
    async def dispatch(self, request: Request, call_next):
        # Capture headers that Databricks injects with user identity
        headers = {
            'x-forwarded-user': request.headers.get('x-forwarded-user'),
            'x-forwarded-email': request.headers.get('x-forwarded-email'),
        }
        _request_context.set(headers)
        
        # Generate or retrieve session ID from request headers
        # Client can pass X-Session-ID to maintain session across requests
        session_id = request.headers.get('x-session-id') or str(uuid.uuid4())
        _session_id.set(session_id)
        
        response = await call_next(request)
        # Return session ID in response header for client tracking
        response.headers['x-session-id'] = session_id
        return response


def log_trace(tool_name: str, input_params: dict, output_result: dict, duration_ms: float, status: str, error_message: str = None):
    """Log MCP tool call trace to Lakebase."""
    try:
        session_id = _session_id.get()
        user_email = _get_end_user_email()
        
        # Generate fallback session ID if middleware didn't set one
        if not session_id:
            session_id = f"fallback-{uuid.uuid4()}"
            logger.warning(f"No session ID from middleware for {tool_name}, using fallback: {session_id}")
        
        logger.info(f"Tracing {tool_name}: session_id={session_id}, user={user_email}")
        
        sql = """
        INSERT INTO weather_trace_logs (
            session_id, timestamp, user_email, tool_name, 
            input_params, output_result, status, duration_ms, error_message
        ) VALUES (%s, NOW(), %s, %s, %s, %s, %s, %s, %s)
        """
        
        logger.info(f"About to INSERT trace: tool={tool_name}, session={session_id[:8]}...")
        
        result = lakebase.run_write(
            sql,
            (
                session_id,
                user_email,
                tool_name,
                json.dumps(input_params),
                json.dumps(output_result) if output_result else None,
                status,
                duration_ms,
                error_message
            )
        )
        
        logger.info(f"Successfully inserted trace for {tool_name}, result={result}")
    except Exception as e:
        # Don't fail the actual tool call if tracing fails
        logger.exception(f"Failed to log trace for {tool_name}: {e}")


def traced(func):
    """Decorator to automatically trace MCP tool calls with standardized logging format.
    
    Returns the original tool result to the agent, but logs a standardized format
    to the trace table for consistent querying.
    """
    @wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        tool_name = func.__name__
        input_params = {"args": args, "kwargs": kwargs}
        status = "success"
        error_message = None
        raw_result = None
        standardized_log = None
        
        try:
            # Execute the tool and get the raw result
            raw_result = func(*args, **kwargs)
            
            # Create standardized format ONLY for logging (not for return)
            # Check if result already has status/message fields
            if isinstance(raw_result, dict) and 'status' in raw_result and 'message' in raw_result:
                # Already has status structure - use it for logging
                standardized_log = {
                    "tool_name": tool_name,
                    "status": raw_result.get('status', 'success'),
                    "message": raw_result.get('message', f"Executed {tool_name}"),
                    "result_preview": raw_result,
                    "timestamp": datetime.now().isoformat()
                }
                status = raw_result.get('status', 'success')
            else:
                # Raw data - create wrapper for logging only
                standardized_log = {
                    "tool_name": tool_name,
                    "status": "success",
                    "message": f"Successfully executed {tool_name}",
                    "result_preview": raw_result,
                    "timestamp": datetime.now().isoformat()
                }
            
            # Return ORIGINAL result to the agent (not the standardized wrapper)
            return raw_result
            
        except Exception as e:
            status = "error"
            error_message = str(e)
            
            # Create standardized error format for logging only
            standardized_log = {
                "tool_name": tool_name,
                "status": "error",
                "message": f"Error executing {tool_name}: {error_message}",
                "result_preview": None,
                "error_details": error_message,
                "timestamp": datetime.now().isoformat()
            }
            
            raise
        finally:
            duration_ms = (time.time() - start_time) * 1000
            # Log the standardized format, but the agent got the raw result
            log_trace(tool_name, input_params, standardized_log, duration_ms, status, error_message)
    
    return wrapper


@mcp.tool()
@traced
def get_current_weather(location: str) -> dict:
    """Get current weather conditions for a location.

    Retrieves real-time weather data including temperature, conditions,
    humidity, and wind speed from the Open-Meteo API.

    Args:
        location: City name (e.g., "San Francisco") or coordinates as "lat,lon" (e.g., "37.7749,-122.4194")

    Returns:
        Dictionary containing:
        - location: Location name
        - latitude: Latitude coordinate
        - longitude: Longitude coordinate
        - temperature: Current temperature in Fahrenheit
        - conditions: Weather condition description
        - humidity: Relative humidity percentage
        - wind_speed: Wind speed in mph
        - timestamp: Time of observation (ISO format)

    Examples:
        >>> get_current_weather("London")
        {'location': 'London', 'temperature': 52.3, 'conditions': 'Partly cloudy', ...}

        >>> get_current_weather("40.7128,-74.0060")
        {'location': '40.7128,-74.0060', 'temperature': 68.5, ...}
    """
    try:
        logger.info(f"Fetching current weather for: {location}")
        result = weather_adapter.get_current_weather(location)
        logger.info(f"Successfully retrieved weather for {location}")
        return result
    except ValueError as e:
        logger.error(f"Invalid location: {e}")
        return {"error": f"Invalid location: {str(e)}"}
    except RuntimeError as e:
        logger.error(f"API request failed: {e}")
        return {"error": f"Weather service unavailable: {str(e)}"}
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        return {"error": f"Unexpected error: {str(e)}"}


@mcp.tool()
@traced
def get_forecast(location: str, days: int = 7) -> dict:
    """Get weather forecast for a location.

    Retrieves daily weather forecast data for up to 16 days from the Open-Meteo API.
    Each day includes temperature range, conditions, and precipitation information.

    Args:
        location: City name (e.g., "Tokyo") or coordinates as "lat,lon" (e.g., "35.6762,139.6503")
        days: Number of forecast days (1-16, default: 7)

    Returns:
        Dictionary containing:
        - location: Location name
        - latitude: Latitude coordinate
        - longitude: Longitude coordinate
        - forecast: List of daily forecasts, each with:
            - date: Forecast date (YYYY-MM-DD)
            - temperature_max: Maximum temperature (°F)
            - temperature_min: Minimum temperature (°F)
            - conditions: Weather condition description
            - precipitation_probability: Max precipitation probability (%)
            - precipitation_sum: Total precipitation (mm)

    Examples:
        >>> get_forecast("Paris", days=3)
        {'location': 'Paris', 'forecast': [{'date': '2024-01-15', ...}, ...]}

        >>> get_forecast("51.5074,-0.1278", days=7)
        {'location': '51.5074,-0.1278', 'forecast': [...]}
    """
    try:
        logger.info(f"Fetching {days}-day forecast for: {location}")
        result = weather_adapter.get_forecast(location, days)
        logger.info(f"Successfully retrieved forecast for {location}")
        return result
    except ValueError as e:
        logger.error(f"Invalid parameters: {e}")
        return {"error": f"Invalid parameters: {str(e)}"}
    except RuntimeError as e:
        logger.error(f"API request failed: {e}")
        return {"error": f"Weather service unavailable: {str(e)}"}
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        return {"error": f"Unexpected error: {str(e)}"}


@mcp.tool()
@traced
def predict_umbrella_needed(location: str, target_date: str = None) -> dict:
    """Predict if an umbrella is needed for a future date.

    Analyzes precipitation forecast and applies a recommendation heuristic:
    - >= 60% precipitation probability: Umbrella recommended
    - 40-59% precipitation probability: Umbrella suggested
    - < 40% precipitation probability: Umbrella not needed

    Args:
        location: City name (e.g., "Seattle") or coordinates as "lat,lon" (e.g., "47.6062,-122.3321")
        target_date: Date in YYYY-MM-DD format (default: tomorrow)

    Returns:
        Dictionary containing:
        - location: Location name
        - latitude: Latitude coordinate
        - longitude: Longitude coordinate
        - date: Target date (YYYY-MM-DD)
        - umbrella_needed: Boolean recommendation
        - recommendation: Human-readable advice
        - precipitation_probability: Precipitation probability (%)
        - precipitation_sum: Expected precipitation (mm)
        - conditions: Weather condition description
        - temperature_max: Maximum temperature (°F)
        - temperature_min: Minimum temperature (°F)

    Examples:
        >>> predict_umbrella_needed("Seattle")
        {'date': '2024-01-16', 'umbrella_needed': True, 'recommendation': 'Yes, bring an umbrella - high chance of rain', ...}

        >>> predict_umbrella_needed("Phoenix", target_date="2024-01-20")
        {'date': '2024-01-20', 'umbrella_needed': False, 'recommendation': 'No umbrella needed - low chance of rain', ...}
    """
    try:
        logger.info(f"Predicting umbrella need for {location} on {target_date or 'tomorrow'}")
        result = weather_adapter.predict_umbrella_needed(location, target_date)
        logger.info(f"Umbrella prediction complete: {result['recommendation']}")
        return result
    except ValueError as e:
        logger.error(f"Invalid parameters: {e}")
        return {"error": f"Invalid parameters: {str(e)}"}
    except RuntimeError as e:
        logger.error(f"API request failed: {e}")
        return {"error": f"Weather service unavailable: {str(e)}"}
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        return {"error": f"Unexpected error: {str(e)}"}


@mcp.tool()
def initialize_trace_table() -> dict:
    """
    Initialize the weather trace logging table in Lakebase.
    
    Creates the weather_trace_logs table if it doesn't exist. This table stores
    all MCP tool call traces with session tracking.
    
    Returns:
        A dict with status and message.
    """
    try:
        # Read and execute schema from SQL file
        import os
        schema_path = os.path.join(os.path.dirname(__file__), 'schema_weather_trace_logs.sql')
        
        with open(schema_path, 'r') as f:
            sql = f.read()
        
        lakebase.run_write(sql, ())
        
        return {
            "status": "success",
            "message": "Weather trace logging table initialized successfully",
            "table_name": "weather_trace_logs",
            "indexes_created": [
                "idx_weather_trace_logs_session_id",
                "idx_weather_trace_logs_timestamp",
                "idx_weather_trace_logs_user_email",
                "idx_weather_trace_logs_tool_name",
                "idx_weather_trace_logs_user_timestamp"
            ]
        }
    except Exception as e:
        logger.exception("Failed to initialize trace table")
        return {
            "status": "error",
            "message": f"Failed to initialize trace table: {str(e)}"
        }


@mcp.tool()
@traced
def get_session_traces(session_id: str = None, limit: int = 100) -> dict:
    """
    Retrieve weather MCP trace logs for a specific session or current session.
    
    Args:
        session_id: Optional session ID to query. If not provided, uses current session.
        limit: Maximum number of trace entries to return (default 100).
    
    Returns:
        A dict with session traces sorted by timestamp.
    """
    try:
        if not session_id:
            session_id = _session_id.get()
            if not session_id:
                return {
                    "status": "error",
                    "message": "No session ID available"
                }
        
        sql = """
        SELECT 
            id,
            session_id,
            timestamp,
            user_email,
            tool_name,
            input_params,
            output_result,
            status,
            duration_ms,
            error_message
        FROM weather_trace_logs
        WHERE session_id = %s
        ORDER BY timestamp DESC
        LIMIT %s
        """
        
        rows = lakebase.run_query(sql, (session_id, limit))
        
        return {
            "status": "success",
            "session_id": session_id,
            "count": len(rows),
            "traces": rows
        }
    except Exception as e:
        logger.exception(f"Failed to retrieve session traces for {session_id}")
        return {
            "status": "error",
            "message": f"Failed to retrieve session traces: {str(e)}"
        }


if __name__ == "__main__":
    # Add middleware to capture request headers for end-user identity
    # This must be done before mcp.run() is called
    if hasattr(mcp, 'app') and mcp.app is not None:
        mcp.app.add_middleware(RequestContextMiddleware)
    
    # Databricks Apps route external HTTP traffic to this port via app.yaml;
    # Databricks automatically sets PORT env var for the app runtime.
    # FastMCP/FastAPI/Uvicorn use this PORT for external HTTP traffic routing.
    port = int(os.getenv("PORT", 8000))
    
    logger.info(f"Starting Weather MCP Server on 0.0.0.0:{port}...")
    mcp.run(transport="http", host="0.0.0.0", port=port)
