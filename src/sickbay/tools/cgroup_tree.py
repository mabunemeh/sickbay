"""cgroup_tree: memory and pids files of a cgroup and its descendants, raw file text."""

from __future__ import annotations

from typing import Any

from sickbay.snapshot.hostview import HostView
from sickbay.tools.base import (
    Args,
    Result,
    Tool,
    decode,
    echo,
    read_regular,
    require_dir,
    rows_result,
    schema,
)
from sickbay.tools.paths import CGROUP_ROOT, cgroup_path, check_readable, join

MAX_NODES = 100
FILES = (
    "memory.current",
    "memory.max",
    "memory.high",
    "pids.current",
    "pids.max",
    "memory.events",
)


def _read_if_file(view: HostView, path: str) -> bytes | None:
    """A regular file's bytes; None for anything else (links are never followed)."""
    if view.kind(path) != "file":
        return None
    return read_regular(view, check_readable(path))


def _node(view: HostView, host: str, cg: str) -> dict[str, Any]:
    node: dict[str, Any] = {"path": cg}
    for name in FILES:
        data = _read_if_file(view, join(host, name))
        if data is not None:
            node[name] = decode(data)
    procs = _read_if_file(view, join(host, "cgroup.procs"))
    if procs is not None:
        node["procs_count"] = sum(1 for line in procs.splitlines() if line.strip())
    return node


def run(view: HostView, args: Args) -> Result:
    cg = args.get("path", "/")
    host = cgroup_path(cg)
    require_dir(
        view,
        host,
        missing=f"no cgroup {echo(cg)} in this snapshot",
        not_dir=f"not a cgroup directory: {echo(cg)}",
    )
    depth = args.get("depth", 1)
    found: list[tuple[str, str]] = []
    level = [(host, cg)]
    for d in range(depth + 1):
        found += level
        if d == depth:
            break
        nxt = []
        for parent, _ in level:
            for name in view.list_dir(parent):
                child = check_readable(join(parent, name))
                if view.kind(child) == "dir":  # files are read per node; links never followed
                    nxt.append((child, child[len(CGROUP_ROOT) :]))
        level = nxt
    result = rows_result("nodes", found, MAX_NODES)
    result["nodes"] = [_node(view, h, c) for h, c in result["nodes"]]
    return result


TOOL = Tool(
    name="cgroup_tree",
    description=(
        "Walk the cgroup v2 tree from a cgroup path ('/' is the root, e.g. '/system.slice') to "
        "the given depth: memory.current/max/high, pids.current/max, memory.events (raw file "
        "text; absent files omitted) and the number of processes in cgroup.procs."
    ),
    input_schema=schema(
        {
            "path": {
                "type": "string",
                "description": "Absolute cgroup path, default '/'.",
            },
            "depth": {
                "type": "integer",
                "minimum": 1,
                "maximum": 3,
                "description": "Levels below path to include (default 1).",
            },
        }
    ),
    run=run,
    rows_key="nodes",
)
