"""MCP Server：工具包装函式可直接呼叫，回传台湾用语的 JSON 字串"""
import json


def test_mcp_tools_registered_and_callable():
    import asyncio

    from app import mcp_server
    names = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert {"recommend", "find_dish", "cooking_knowledge", "rescue", "fridge"} <= names
    out = json.loads(mcp_server.recommend(ingredients=["番茄 2顆", "雞蛋 3顆"], use_fridge=False))
    assert out["recipes"][0]["missing"] == "無，可直接做"
    assert "鹹" in mcp_server.rescue("湯太鹹")
