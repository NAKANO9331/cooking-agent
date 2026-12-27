"""MCP Server：把烹饪工具以 Model Context Protocol 提供给外部 Agent（任何支援 MCP 的用戶端）

与内建对话机器人共用 app/agent/chat_tools.py 的同一套工具，只是换一个协议出口：
    内建对话：FastAPI /api/chat → LangGraph → 工具
    外部 Agent：MCP (stdio) → 工具

启动：python -m app.mcp_server
用戶端設定範例見 docs/agent.md「MCP Server」一節。
冰箱/偏好等个人数据以 MCP_USER_ID（默认 0，即访客）对应的使用者为准。
"""
import os

from mcp.server.mcpserver import MCPServer

from app.core.auth import init_db
from app.agent.chat_tools import (
    find_recipe, find_substitute, get_recipe_steps, recommend_recipes, rescue_dish,
    search_cooking_knowledge, update_fridge, view_fridge,
)

init_db()
USER_ID = int(os.getenv("MCP_USER_ID", "0"))
_CONFIG = {"configurable": {"user_id": USER_ID}}

mcp = MCPServer(
    name="smart-cooking",
    title="冰箱清庫存：冰箱料理對話助理",
    instructions="家庭料理工具：依冰箱庫存推薦菜色、查菜譜與缺料、廚藝知識檢索、翻車救援、食材替代、冰箱管理。"
                 "結果為繁體中文（台灣用語）；菜譜以工具結果為準。",
)


def _run(tool, **kwargs) -> str:
    # content_and_artifact 工具：MCP 只回给模型看的 content（已是台湾用语的精简 JSON）
    args = {k: v for k, v in kwargs.items() if v is not None}
    return tool.invoke({"type": "tool_call", "id": "mcp", "name": tool.name, "args": args},
                       _CONFIG).content


@mcp.tool(description=recommend_recipes.description)
def recommend(ingredients: list[str] | None = None, time_limit_minutes: int | None = None,
              no_spicy: bool = False, restrictions: list[str] | None = None,
              exclude_titles: list[str] | None = None, use_fridge: bool = True, top_n: int = 3) -> str:
    """ingredients 用「番茄 2顆」或「番茄」這種簡短字串即可"""
    items = []
    for s in ingredients or []:
        name, _, amount = s.partition(" ")
        items.append({"name": name, "amount": amount})
    return _run(recommend_recipes, ingredients=items, time_limit_minutes=time_limit_minutes,
                no_spicy=no_spicy, restrictions=restrictions, exclude_titles=exclude_titles,
                use_fridge=use_fridge, top_n=top_n)


@mcp.tool(description=find_recipe.description)
def find_dish(dish_name: str) -> str:
    return _run(find_recipe, dish_name=dish_name)


@mcp.tool(description=get_recipe_steps.description)
def recipe_steps(recipe_id: str) -> str:
    return _run(get_recipe_steps, recipe_id=recipe_id)


@mcp.tool(description=search_cooking_knowledge.description)
def cooking_knowledge(question: str) -> str:
    return _run(search_cooking_knowledge, question=question)


@mcp.tool(description=rescue_dish.description)
def rescue(problem: str) -> str:
    return _run(rescue_dish, problem=problem)


@mcp.tool(description=find_substitute.description)
def substitute(ingredient: str) -> str:
    return _run(find_substitute, ingredient=ingredient)


@mcp.tool(description=view_fridge.description)
def fridge() -> str:
    return _run(view_fridge)


@mcp.tool(description=update_fridge.description)
def fridge_update(add: list[str] | None = None, remove: list[str] | None = None) -> str:
    """add 用「雞蛋 10顆」這種字串"""
    items = []
    for s in add or []:
        name, _, amount = s.partition(" ")
        items.append({"name": name, "amount": amount})
    return _run(update_fridge, add=items, remove=remove)


if __name__ == "__main__":
    mcp.run("stdio")
