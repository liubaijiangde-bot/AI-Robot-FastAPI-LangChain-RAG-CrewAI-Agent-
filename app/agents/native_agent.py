# -*- coding: utf-8 -*-
"""原生 Tool-Calling 多步 Agent 编排引擎（支持复合意图 + 动态接入插件系统）。
基于 LangChain bind_tools + ToolMessage 多步循环，无需额外重型框架依赖，
支持一次对话中顺序/并发调用多个工具（如同时查订单 + 查退货规则 + 调用天气等插件）。
"""
import asyncio
import json
import logging
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from pydantic import Field, create_model

from app.agents.tools import after_sale_rule, query_order
from app.plugins.base import plugin_manager
from app.rag.retriever import get_active_kb

logger = logging.getLogger("airobot.native_agent")

_TYPE_MAP = {
    "string": str,
    "integer": int,
    "number": float,
    "boolean": bool,
    "array": list,
    "object": dict,
}

AGENT_SYSTEM_PROMPT = (
    "你是二手交易平台的智能客服助手。你可以调用提供的工具来查询知识库、订单物流、售后规则以及扩展插件。"
    "当用户的问题包含多个子问题（例如既查订单又问退货政策）时，请依次或同时调用所需工具，再综合所有真实结果作答。"
    "严格依据工具返回的事实回答，禁止编造信息；回答使用简洁友好的中文。"
)


def _build_plugin_tools() -> List[StructuredTool]:
    """将 plugin_manager 中已注册的插件动态包装为 LangChain StructuredTool。"""
    tools: List[StructuredTool] = []
    for name, plugin in plugin_manager.plugins.items():
        meta = plugin.metadata
        fields: Dict[str, Any] = {}
        for p in meta.parameters:
            py_type = _TYPE_MAP.get(p.type.lower(), Any)
            if p.required:
                fields[p.name] = (py_type, Field(..., description=p.description))
            else:
                fields[p.name] = (Optional[py_type], Field(default=p.default, description=p.description))
        args_model = create_model(f"PluginArgs_{name}", **fields) if fields else None

        def _make_runner(plugin_name: str):
            def _run(**kwargs) -> str:
                res = plugin_manager.execute_plugin(plugin_name, **kwargs)
                return res if isinstance(res, str) else json.dumps(res, ensure_ascii=False)
            return _run

        tools.append(
            StructuredTool.from_function(
                func=_make_runner(name),
                name=f"plugin_{name}",
                description=f"[插件] {meta.description}",
                args_schema=args_model,
            )
        )
    return tools


def build_agent_tools(collected_sources: List[str]) -> List[StructuredTool]:
    """构建内置业务工具 + 已注册插件工具。"""

    def _search_kb(query: str) -> str:
        kb = get_active_kb()
        if kb.chunk_count == 0:
            return "知识库当前为空，未检索到相关资料。"
        docs = kb.search(query)
        if not docs:
            return "未在知识库中检索到相关内容。"
        for d in docs:
            src = f"{d.metadata.get('title', '')}#{d.metadata.get('chunk', 0)}"
            if src not in collected_sources:
                collected_sources.append(src)
        return "\n\n".join(
            f"[{d.metadata.get('title', '')}#{d.metadata.get('chunk', 0)}] {d.page_content}"
            for d in docs
        )

    def _query_order(order_query: str) -> str:
        return query_order(order_query)

    def _after_sale(question: str = "") -> str:
        return after_sale_rule(question)

    builtin = [
        StructuredTool.from_function(
            func=_search_kb,
            name="search_knowledge",
            description="检索平台知识库（退换货、运费、规则、常见问题等），返回最相关的知识片段。",
        ),
        StructuredTool.from_function(
            func=_query_order,
            name="query_order",
            description="根据订单号或用户描述查询订单状态与物流信息。",
        ),
        StructuredTool.from_function(
            func=_after_sale,
            name="after_sale_rule",
            description="查询平台售后与七天无理由退货基础规则。",
        ),
    ]
    return builtin + _build_plugin_tools()


async def run_native_agent(
    message: str,
    llm,
    history: Optional[List[BaseMessage]] = None,
    max_steps: int = 4,
) -> Dict[str, Any]:
    """执行多步原生 Tool-Calling 对话循环。"""
    collected_sources: List[str] = []
    tools = build_agent_tools(collected_sources)
    tool_map = {t.name: t for t in tools}

    llm_with_tools = llm.bind_tools(tools)
    messages: List[BaseMessage] = [SystemMessage(content=AGENT_SYSTEM_PROMPT)]
    if history:
        messages.extend(history)
    messages.append(HumanMessage(content=message))

    executed_tools: List[str] = []
    final_reply = ""

    for _ in range(max_steps):
        ai_msg = await llm_with_tools.ainvoke(messages)
        messages.append(ai_msg)
        tool_calls = getattr(ai_msg, "tool_calls", None) or []
        if not tool_calls:
            final_reply = str(ai_msg.content or "").strip()
            break

        for tc in tool_calls:
            t_name = tc.get("name", "")
            t_args = tc.get("args") or {}
            t_id = tc.get("id") or f"call_{len(executed_tools)}"
            executed_tools.append(t_name)
            tool_obj = tool_map.get(t_name)
            if not tool_obj:
                obs = f"工具 {t_name} 不存在。"
            else:
                try:
                    obs = await asyncio.to_thread(tool_obj.invoke, t_args)
                except Exception as exc:
                    logger.warning("工具 %s 执行失败: %s", t_name, exc)
                    obs = f"工具执行失败: {exc}"
            messages.append(ToolMessage(content=str(obs), tool_call_id=t_id))
    else:
        # 达到最大步数时，让模型基于已有观察做最终总结
        summary_msg = await llm.ainvoke(messages)
        final_reply = str(summary_msg.content or "").strip()

    return {
        "reply": final_reply or "已处理您的请求，如需进一步帮助请告诉我。",
        "intent": "agent",
        "sources": collected_sources,
        "tool_calls": executed_tools,
        "engine": "native_agent",
    }
