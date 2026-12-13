# rTorrent Pro MCP

[![Tests](https://github.com/SparkMasterPL/rtorrent-pro-mcp/actions/workflows/test.yml/badge.svg)](https://github.com/SparkMasterPL/rtorrent-pro-mcp/actions/workflows/test.yml)

**Ask what changed without sharing the names of your files.** This independent Model Context Protocol server summarizes a trusted rTorrent queue for a local stdio client. It can compare two observations, page through anonymous rows and estimate spare slots when external reservations are known.

The server never requests names, paths, peer addresses, labels or tracker URLs. It requests info hashes for matching across observations, then replaces them with pseudonyms keyed to this process. No raw hashes or credentials are returned by the tools. There are no download, delete, pause or configuration commands.

## Try it without a server

Activate a fresh Python 3.12 virtual environment and run:

```sh
git clone https://github.com/SparkMasterPL/rtorrent-pro-mcp.git
cd rtorrent-pro-mcp
python -m pip install .
python examples/make_demo.py
python -m unittest discover -s tests -v
```

The example simulates three queue entries and one completion. For an MCP session, replace the executable with the absolute path to Python in your virtual environment. On Windows, use a path such as `C:/work/venv/Scripts/python.exe`.

```json
{
  "mcpServers": {
    "rt-monitor": {
      "command": "/absolute/venv/bin/python",
      "args": ["-m", "rtorrent_pro_mcp.server", "--demo"]
    }
  }
}
```

Codex configuration:

```toml
[mcp_servers.rt-monitor]
command = "/absolute/venv/bin/python"
args = ["-m", "rtorrent_pro_mcp.server", "--demo"]
```

Try this prompt in a new demo session:

> Refresh once. Assume a ceiling of five and one external reservation. How many slots are free? Refresh again. Which counts changed, and how much capacity is left?

The first observation has three incomplete items and one available slot. In the second, one item has finished and two slots are available. An unknown reservation count yields `null`, even when no work is visible.

## Tools

| Name | Behavior |
| --- | --- |
| `rt3_refresh` | Read one new snapshot. Only this call can contact the configured host. |
| `rt3_overview` | Return the observation time, state totals, remaining bytes and transfer rates in bytes per second. |
| `rt3_catalog` | Supply the current `snapshot` token, optional `offset`, `limit` (1–50) and `status`. Rows are sorted by descending download rate then alias. |
| `rt3_changes` | Compare the last two successful observations. Report additions, removals, completions and status changes. |
| `rt3_queue_budget` | Supply an integer `ceiling` and optional `reserved` count. Estimate only. No reservations are made. |

Status filters are `all`, `waiting`, `stopped`, `checking`, `hash_error`, `downloading` and `seeding`. An active completed entry is called seeding even if its upload rate is zero. Counts are conservative: stopped and failed incomplete entries still consume capacity. Include external reservations only if they are absent from this queue. No RSS service is queried.

Each successful refresh creates a new token. Stale page requests fail. A failed refresh preserves the last good data, flags it and disables capacity estimates until a successful read. Check the timestamp before relying on a cached result. Nothing runs in the background.

## Optional live mode

Use only a trusted **HTTPS** service with a valid certificate and a restricted RPC account. See [security boundaries](SECURITY.md) first. Live mode expects HTTP Basic authentication on `/RPC2` and support for `d.multicall2` on the main view with the exact fields in [rpc.py](src/rtorrent_pro_mcp/rpc.py). Native SCGI sockets, HTTP, custom URL paths, redirects and automatic discovery are unsupported.

1. Provide `RTMON_USER` and `RTMON_PASSWORD` through the process environment using your local secret manager. Keep them out of source, command arguments and shared client configuration.
2. Replace `--demo` with `--host`, the DNS name of your server, and optionally `--port` and a port number (default 443). An optional `--ca-file` accepts a local trusted CA bundle. Do not disable certificate checks.
3. Start the server from the client. Call `rt3_refresh` once. Compare the timestamp, count and rates with the trusted administrative interface. Live refresh attempts are spaced at least 15 seconds apart.

A single read accepts up to 10,000 rows and an 8 MiB XML response, whichever limit is reached first. Incompatible, malformed and inconsistent rows reject the entire observation. There is no fallback to another endpoint.

## Compatibility

This release candidate tests the real MCP client/server exchange with synthetic data and the HTTPS transport with mocked responses. A live vendor instance has not been verified for this public build. Please report compatibility using [synthetic examples](CONTRIBUTING.md).

Independent MIT-licensed project. No affiliation with rTorrent, QNAP or the vendor of any commercial package.
