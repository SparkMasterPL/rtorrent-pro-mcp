"""MCP stdio entry point. The operator chooses the data source."""
import argparse
import json
from importlib.metadata import version

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from .monitor import Monitor, Refused, demo_source
from .rpc import Reader

READ = ToolAnnotations(read_only_hint=True, destructive_hint=False,
                       idempotent_hint=True, open_world_hint=False)
REFRESH = ToolAnnotations(read_only_hint=True, destructive_hint=False,
                          idempotent_hint=False, open_world_hint=True)


def create_server(monitor):
    server = MCPServer(name="rtorrent-pro-mcp", version=version("rtorrent-pro-mcp"),
                       instructions="Call rt3_refresh to observe the queue. Other tools use the last "
                       "successful observation. No automatic refresh or control operations.")

    def invoke(fn, *args):
        try:
            return json.dumps(fn(*args), separators=(",", ":"), sort_keys=True)
        except Refused as exc:
            raise ToolError(str(exc)) from None

    @server.tool(annotations=REFRESH, structured_output=False)
    def rt3_refresh() -> str:
        """Read one queue snapshot. Live requests are limited to one attempt per 15 seconds."""
        return invoke(monitor.refresh)

    @server.tool(annotations=READ, structured_output=False)
    def rt3_overview() -> str:
        """Show cached rates in bytes per second, remaining bytes and counts by state."""
        return invoke(monitor.overview)

    @server.tool(annotations=READ, structured_output=False)
    def rt3_catalog(snapshot: str, offset: int = 0, limit: int = 10, status: str = "all") -> str:
        """Return up to 50 anonymous rows for the given current snapshot and optional status."""
        return invoke(monitor.page, snapshot, offset, limit, status)

    @server.tool(annotations=READ, structured_output=False)
    def rt3_changes() -> str:
        """Compare membership, completion and status across the last two successful snapshots."""
        return invoke(monitor.changes)

    @server.tool(annotations=READ, structured_output=False)
    def rt3_queue_budget(ceiling: int, reserved: int | None = None) -> str:
        """What-if only. Count every incomplete item plus outstanding external reservations once."""
        return invoke(monitor.budget, ceiling, reserved)

    return server


def main():
    parser = argparse.ArgumentParser(description="Monitor a trusted rTorrent instance or try the synthetic demo.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true")
    mode.add_argument("--host", help="Trusted HTTPS host for /RPC2, without a scheme or path")
    parser.add_argument("--port", type=int, default=443)
    parser.add_argument("--ca-file", help="Trusted CA certificate bundle")
    args = parser.parse_args()
    try:
        reader = demo_source() if args.demo else Reader(args.host, args.port, args.ca_file)
    except Exception:
        parser.exit(2, "Invalid local configuration. Check host, port, CA and authentication.\n")
    create_server(Monitor(reader, demo=args.demo)).run("stdio")


if __name__ == "__main__":
    main()
