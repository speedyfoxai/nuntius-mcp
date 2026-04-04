#!/usr/bin/env python3
"""
Add, search, list, delete, or inspect entries in the nuntius_kb Qdrant collection.

Usage:
    # Add an entry
    python3 qdrant_add.py --action add --type decision --topic architecture \
        --title "Dual-mode design" --content "..."

    # Search
    python3 qdrant_add.py --action search --query "agentic loop tool calls" --limit 5

    # List all entries
    python3 qdrant_add.py --action list --limit 200

    # Collection stats
    python3 qdrant_add.py --action stats

    # Delete an entry
    python3 qdrant_add.py --action delete --id <uuid>

Fields:
    type:   decision | research | finding | issue | workflow | reference
    topic:  architecture | tools | mcp-proxy | agent | config | ui |
            infrastructure | testing | gotchas | decisions | general
"""

import argparse
import json
import sys
import urllib.request
import uuid
from datetime import date, datetime

OLLAMA_URL = "http://10.0.0.10:11434"
QDRANT_URL = "http://10.0.0.22:6333"
EMBED_MODEL = "snowflake-arctic-embed2:latest"
COLLECTION = "nuntius_kb"

VALID_TOPICS = [
    "architecture", "tools", "mcp-proxy", "agent", "config",
    "ui", "infrastructure", "testing", "gotchas", "decisions", "general",
]


# ── HTTP helpers ──────────────────────────────────────────────────────────────

def _post(url: str, body: dict, method: str = "POST") -> dict:
    data = json.dumps(body).encode()
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def _get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=10) as r:
        return json.loads(r.read())


# ── Core operations ───────────────────────────────────────────────────────────

def embed(text: str) -> list:
    result = _post(f"{OLLAMA_URL}/api/embed", {"model": EMBED_MODEL, "input": text})
    return result["embeddings"][0]


def create_collection():
    try:
        _get(f"{QDRANT_URL}/collections/{COLLECTION}")
        print(f"Collection '{COLLECTION}' already exists.")
        return
    except Exception:
        pass
    result = _post(
        f"{QDRANT_URL}/collections/{COLLECTION}",
        {"vectors": {"size": 1024, "distance": "Cosine"}},
        method="PUT",
    )
    print(f"Created collection '{COLLECTION}': {result}")


def add_point(point_id: str, vector: list, payload: dict) -> dict:
    return _post(
        f"{QDRANT_URL}/collections/{COLLECTION}/points",
        {"points": [{"id": point_id, "vector": vector, "payload": payload}]},
        method="PUT",
    )


def search_collection(query: str, limit: int = 5) -> list:
    vector = embed(query)
    result = _post(
        f"{QDRANT_URL}/collections/{COLLECTION}/points/search",
        {"vector": vector, "limit": limit, "with_payload": True},
    )
    return result["result"]


def list_points(limit: int = 500) -> list:
    result = _post(
        f"{QDRANT_URL}/collections/{COLLECTION}/points/scroll",
        {"limit": limit, "with_payload": True, "with_vector": False},
    )
    return result["result"]["points"]


def delete_point(point_id: str) -> dict:
    return _post(
        f"{QDRANT_URL}/collections/{COLLECTION}/points/delete",
        {"points": [point_id]},
    )


def collection_info() -> dict:
    return _get(f"{QDRANT_URL}/collections/{COLLECTION}")["result"]


# ── Actions ───────────────────────────────────────────────────────────────────

def do_add(args):
    if not args.content:
        print("--content required")
        sys.exit(1)
    embed_text = f"{args.title}\n{args.content}"
    vector = embed(embed_text)
    payload = {
        "type":    args.entry_type,
        "topic":   args.topic,
        "title":   args.title,
        "content": args.content,
        "date":    args.date,
        "status":  args.status,
    }
    point_id = str(uuid.uuid4())
    add_point(point_id, vector, payload)
    print(f"Added: {point_id}  [{args.topic}]  {args.title}")


def do_search(query: str, limit: int):
    results = search_collection(query, limit)
    if not results:
        print("(no results)")
        return
    for r in results:
        score = r["score"]
        p = r["payload"]
        print(f"\n  [{score:.3f}] id={r['id']}")
        print(f"  {p.get('title', '(no title)')}")
        print(f"  topic={p.get('topic', '?')}  type={p.get('type', '?')}  date={p.get('date', '?')}")
        content = p.get("content", "")
        if content:
            print(f"  {content[:250]}")


def do_list(limit: int):
    points = list_points(limit)
    print(f"Total: {len(points)} entries in {COLLECTION}\n")
    by_topic: dict = {}
    for p in points:
        pl = p["payload"]
        topic = pl.get("topic", "?")
        by_topic.setdefault(topic, []).append((p["id"], pl.get("title", "(no title)")))
    for topic in sorted(by_topic):
        print(f"  [{topic}]")
        for pid, title in by_topic[topic]:
            print(f"    {pid}  {title[:70]}")


def do_stats():
    info = collection_info()
    points_count = info.get("points_count", "?")
    points = list_points(500)
    by_topic: dict = {}
    for p in points:
        topic = p["payload"].get("topic", "unknown")
        by_topic[topic] = by_topic.get(topic, 0) + 1
    print(f"\n{'─'*50}")
    print(f"  Collection: {COLLECTION}  |  Total entries: {points_count}")
    print(f"{'─'*50}")
    print(f"\n  By topic:")
    for topic, count in sorted(by_topic.items(), key=lambda x: -x[1]):
        print(f"    {topic:<22} {count:>3} entries")
    print(f"{'─'*50}\n")


def do_delete(point_id: str):
    if not point_id:
        print("--id required")
        sys.exit(1)
    result = delete_point(point_id)
    print(f"Deleted {point_id}: {result}")


# ── CLI ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description=f"Manage {COLLECTION} Qdrant collection")
    parser.add_argument("--action",
                        choices=["add", "search", "list", "delete", "stats", "create"],
                        default="add")
    parser.add_argument("--type", dest="entry_type", default="reference",
                        choices=["decision", "research", "finding", "issue", "workflow", "reference"])
    parser.add_argument("--topic", default="general")
    parser.add_argument("--title", default="")
    parser.add_argument("--content", default="")
    parser.add_argument("--status", default="current")
    parser.add_argument("--date", default=str(date.today()))
    parser.add_argument("--query", default="")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--id", dest="point_id", default="")
    args = parser.parse_args()

    if args.action == "create":
        create_collection()
    elif args.action == "add":
        do_add(args)
    elif args.action == "search":
        if not args.query:
            print("--query required")
            sys.exit(1)
        do_search(args.query, args.limit)
    elif args.action == "list":
        do_list(args.limit)
    elif args.action == "stats":
        do_stats()
    elif args.action == "delete":
        do_delete(args.point_id)


if __name__ == "__main__":
    main()
