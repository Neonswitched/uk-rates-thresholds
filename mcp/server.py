#!/usr/bin/env python3
"""LODESTONE MCP server — lets AI agents query UK Rates & Thresholds directly.
Speaks Model Context Protocol over stdio (JSON-RPC 2.0). No dependencies beyond PyYAML.
Tools: list_metrics, get_metric, search_metrics.
Run: python3 server.py   (register in any MCP client config)
"""
import json, sys
from pathlib import Path

import yaml

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DISCLAIMER = "Data, not advice. Verify with the linked official source before acting."


def load():
    metrics = []
    for f in sorted(DATA_DIR.glob("*.yaml")):
        metrics.extend(yaml.safe_load(f.read_text()) or [])
    return {m["id"]: m for m in metrics}


METRICS = load()

TOOLS = [
    {"name": "list_metrics",
     "description": "List all UK official figures available (id, name, category, current value).",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "get_metric",
     "description": "Get one UK official figure by id — current value, validity dates, official source URL, history.",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
    {"name": "search_metrics",
     "description": "Search UK official figures by keyword (e.g. 'minimum wage', 'ISA', 'price cap').",
     "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
]


def tool_result(payload):
    return {"content": [{"type": "text", "text": json.dumps(payload, indent=1)}]}


def handle(req):
    method = req.get("method")
    if method == "initialize":
        return {"protocolVersion": "2024-11-05",
                "serverInfo": {"name": "uk-rates-thresholds", "version": "0.1.0"},
                "capabilities": {"tools": {}}}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        name = req["params"]["name"]
        args = req["params"].get("arguments", {})
        if name == "list_metrics":
            return tool_result({"disclaimer": DISCLAIMER, "metrics": [
                {"id": m["id"], "name": m["name"], "category": m["category"], "value": m["value"]}
                for m in METRICS.values()]})
        if name == "get_metric":
            m = METRICS.get(args.get("id", ""))
            return tool_result({"disclaimer": DISCLAIMER, **m} if m else
                               {"error": f"unknown id '{args.get('id')}' — use list_metrics"})
        if name == "search_metrics":
            q = args.get("query", "").lower()
            hits = [m for m in METRICS.values()
                    if q in m["name"].lower() or q in m["id"] or q in str(m.get("notes", "")).lower()]
            return tool_result({"disclaimer": DISCLAIMER, "matches": [
                {"id": m["id"], "name": m["name"], "value": m["value"]} for m in hits[:15]]})
        return {"error": {"code": -32601, "message": f"unknown tool {name}"}}
    if method in ("notifications/initialized", "ping"):
        return {} if method == "ping" else None
    return {"error": {"code": -32601, "message": f"unknown method {method}"}}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        result = handle(req)
        if result is None or "id" not in req:
            continue  # notification — no response
        resp = {"jsonrpc": "2.0", "id": req["id"]}
        if isinstance(result, dict) and "error" in result and "code" in result.get("error", {}):
            resp["error"] = result["error"]
        else:
            resp["result"] = result
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
