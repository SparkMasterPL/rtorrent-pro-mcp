import asyncio
import json
import sys
import unittest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class ProtocolTests(unittest.TestCase):
    def test_client(self):
        asyncio.run(asyncio.wait_for(self.session(), 45))

    async def session(self):
        params = StdioServerParameters(command=sys.executable, args=["-m", "rtorrent_pro_mcp.server", "--demo"])
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
                self.assertEqual({t.name for t in tools}, {"rt3_refresh", "rt3_overview", "rt3_catalog",
                                                           "rt3_changes", "rt3_queue_budget"})
                for tool in tools:
                    self.assertTrue(tool.annotations.read_only_hint)
                    self.assertFalse(tool.annotations.destructive_hint)

                async def call(name, error=False, **kwargs):
                    result = await session.call_tool("rt3_" + name, kwargs)
                    self.assertEqual(result.is_error, error)
                    text = result.content[0].text
                    self.assertNotIn("a" * 40, text)
                    return None if error else json.loads(text)

                await call("overview", True)
                first = await call("refresh")
                self.assertTrue(first["demo"])
                self.assertEqual(await call("overview"), first)
                self.assertEqual((await call("catalog", snapshot=first["snapshot"]))["matched"], 3)
                self.assertIsNone((await call("queue_budget", ceiling=5))["available"])
                await call("refresh")
                await call("catalog", True, snapshot=first["snapshot"])
                self.assertEqual((await call("changes"))["completed"], 1)
                self.assertEqual((await call("queue_budget", ceiling=5, reserved=1))["available"], 2)
