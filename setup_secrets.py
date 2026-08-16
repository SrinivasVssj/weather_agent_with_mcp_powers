"""One-time setup script: creates the Databricks secret scope and stores the
Lakebase connection URL. Run this from a notebook or with the Databricks CLI
configured - never commit the resulting secret value anywhere.

Usage:
    python setup_secrets.py
"""

from databricks.sdk import WorkspaceClient
from databricks.sdk.service import workspace
import getpass
import base64

w = WorkspaceClient()

print("Weather Agent MCP - Secret Setup")
print("=" * 50)

# Create secret scope if it doesn't exist
try:
    w.secrets.create_scope(scope="database")
    print("✅ Created secret scope: database")
except Exception as e:
    print(f"ℹ️  Secret scope 'database' already exists (or error: {e})")

# Store Lakebase connection URL
print("\nPaste your Lakebase Postgres connection URL:")
print("Format: postgresql://role:password@host:5432/databricks_postgres?sslmode=require")
lakebase_url = getpass.getpass("Lakebase URL: ")

# Base64 encode the URL (matching lakebase.py decoding)
encoded_url = base64.b64encode(lakebase_url.encode("utf-8")).decode("utf-8")

w.secrets.put_secret(
    scope="database",
    key="lakebase-url",
    string_value=encoded_url
)
print("✅ Stored secret: database/lakebase-url (base64 encoded)")

# Grant read access to all users
w.secrets.put_acl(
    scope="database",
    principal="users",
    permission=workspace.AclPermission.READ,
)
print("✅ Granted READ permission to all users")

print("\n" + "=" * 50)
print("Setup complete! Your MCP server can now access Lakebase.")
print("\nNext steps:")
print("1. Deploy MCP server: databricks apps deploy weather-mcp-server")
print("2. Create Agent Bricks agent and register MCP server URL")
print("3. Test with: 'What's the weather in San Francisco?'")
