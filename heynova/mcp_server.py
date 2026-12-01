"""Minimal JSON-RPC 2.0 stdio MCP server for HeyNova tasks, notes, and memories."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict

from heynova.storage import LocalStore

TOOLS = [
    {
        "name": "add_task",
        "description": "Add a task to HeyNova's local to-do list.",
        "inputSchema": {
            "type": "object",
            "properties": {"title": {"type": "string"}},
            "required": ["title"],
        },
    },
    {
        "name": "list_tasks",
        "description": "List open HeyNova tasks.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "complete_task",
        "description": "Mark a HeyNova task ID as completed.",
        "inputSchema": {
            "type": "object",
            "properties": {"task_id": {"type": "integer"}},
            "required": ["task_id"],
        },
    },
    {
        "name": "add_note",
        "description": "Save a quick note in HeyNova.",
        "inputSchema": {
            "type": "object",
            "properties": {"content": {"type": "string"}},
            "required": ["content"],
        },
    },
    {
        "name": "list_notes",
        "description": "Search or list recent HeyNova notes.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
        },
    },
    {
        "name": "add_memory",
        "description": "Store a persistent memory fact in HeyNova.",
        "inputSchema": {
            "type": "object",
            "properties": {"fact": {"type": "string"}},
            "required": ["fact"],
        },
    },
    {
        "name": "list_memories",
        "description": "List saved HeyNova memories.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _handle_tool(store: LocalStore, name: str, args: dict) -> str:
    if name == "add_task":
        tid = store.add_task(str(args.get("title") or ""))
        return json.dumps({"ok": True, "id": tid})
    if name == "list_tasks":
        return json.dumps([asdict(t) for t in store.list_tasks()])
    if name == "complete_task":
        ok = store.complete_task(int(args.get("task_id") or 0))
        return json.dumps({"ok": ok})
    if name == "add_note":
        nid = store.add_note(str(args.get("content") or ""))
        return json.dumps({"ok": True, "id": nid})
    if name == "list_notes":
        return json.dumps([asdict(n) for n in store.list_notes(str(args.get("query") or ""))])
    if name == "add_memory":
        mid = store.add_memory(str(args.get("fact") or ""))
        return json.dumps({"ok": True, "id": mid})
    if name == "list_memories":
        return json.dumps([asdict(m) for m in store.list_memories()])
    raise ValueError(f"Unknown tool: {name}")


def run_mcp_stdio() -> int:
    store = LocalStore()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(req, dict):
            continue

        req_id = req.get("id")
        method = str(req.get("method") or "")
        params = req.get("params")
        if not isinstance(params, dict):
            params = {}

        if method == "notifications/initialized":
            continue

        if method == "initialize":
            result = {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "heynova", "version": "1.2.3"},
            }
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            tool_name = str(params.get("name") or "")
            tool_args = params.get("arguments")
            if not isinstance(tool_args, dict):
                tool_args = {}
            try:
                text = _handle_tool(store, tool_name, tool_args)
                result = {"content": [{"type": "text", "text": text}]}
            except Exception as exc:
                result = {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
        else:
            result = {}

        if req_id is not None:
            resp = {"jsonrpc": "2.0", "id": req_id, "result": result}
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0
