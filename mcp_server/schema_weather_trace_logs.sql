-- Weather MCP Trace Logs Table
-- Stores every MCP tool call for observability and analytics

CREATE TABLE IF NOT EXISTS weather_trace_logs (
    id SERIAL PRIMARY KEY,
    session_id TEXT NOT NULL,
    timestamp TIMESTAMP NOT NULL DEFAULT NOW(),
    user_email TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    input_params JSONB,
    output_result JSONB,
    status TEXT NOT NULL,  -- 'success' or 'error'
    duration_ms NUMERIC(10, 2),
    error_message TEXT
);

-- Index for querying by session
CREATE INDEX IF NOT EXISTS idx_weather_trace_logs_session_id 
    ON weather_trace_logs(session_id);

-- Index for querying by timestamp
CREATE INDEX IF NOT EXISTS idx_weather_trace_logs_timestamp 
    ON weather_trace_logs(timestamp DESC);

-- Index for querying by user
CREATE INDEX IF NOT EXISTS idx_weather_trace_logs_user_email 
    ON weather_trace_logs(user_email);

-- Index for querying by tool name
CREATE INDEX IF NOT EXISTS idx_weather_trace_logs_tool_name 
    ON weather_trace_logs(tool_name);

-- Composite index for common queries
CREATE INDEX IF NOT EXISTS idx_weather_trace_logs_user_timestamp 
    ON weather_trace_logs(user_email, timestamp DESC);
