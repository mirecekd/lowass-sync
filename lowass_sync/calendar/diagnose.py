# lowass_sync/calendar/diagnose.py
"""Structure report of a UI Automation tree for debugging the Outlook parser. Titles and organizers are masked, so the
output can be pasted into a chat; ancestor classes, ids and the name shape are kept."""
from __future__ import annotations

import re
from collections import Counter

from lowass_sync.calendar.outlook_name import fold
from lowass_sync.uia.tree import Node

TIME_NAME = re.compile(r", \d{1,2}:\d{2} \S+ \d{1,2}:\d{2},")
SAMPLES = 4
NAV_TEXT = re.compile(r"tyd|dalsi|predchoz|dnes|today|next|prev|week|mesic|month|zobrazeni|view")
NAV_LIMIT = 30


def mask_name(name: str) -> str:
    """TITLE, <rest>; the organizer after 'Od: ' becomes ORG (the last two segments, state and recurrence, stay)."""
    found = TIME_NAME.search(name)
    if not found:
        return f"NO-TIME-PATTERN len={len(name)}"
    rest = name[found.start():]
    org = rest.find("Od: ")
    if org >= 0:
        tail = rest[org:].split(", ")
        rest = rest[:org] + "Od: ORG, " + ", ".join(tail[-2:])
    return "TITLE" + rest


def mask_all_day(name: str) -> str:
    """Name with the title replaced: keeps only what follows the first comma (dates, state words)."""
    _head, sep, tail = name.partition(", ")
    return f"TITLE{sep}{tail}" if sep else f"TITLE(len={len(name)})"


def chain(ancestors: list[Node]) -> str:
    return " > ".join(f"{a.control_type}[{a.class_name[:45]}|{a.automation_id[:30]}|{a.name[:25] if a.control_type == 'Group' and len(a.name) < 25 else ''}]"
                      for a in ancestors[-8:])


def diagnose(nodes: list[Node]) -> list[str]:
    out = [f"nodes: {len(nodes)}; " + ", ".join(f"{k}={v}" for k, v in Counter(n.control_type for n in nodes).most_common(8))]
    buttons = sum(n.control_type == "Button" and "content-" in n.class_name for n in nodes)
    boxes = sum("resizebox" in n.class_name.lower() for n in nodes)
    containers = sum("indayscrollcontainer" in (n.name + n.automation_id).lower() for n in nodes)
    out.append(f"class 'content-' buttons: {buttons}; resizeBox groups: {boxes}; inDayScrollContainer: {containers}")
    ancestors: list[Node] = []
    shown = 0
    timed = 0
    for node in nodes:
        del ancestors[node.depth:]
        if TIME_NAME.search(node.name):
            timed += 1
            if shown < SAMPLES:
                shown += 1
                out.append(f"sample {shown}: {node.control_type} class='{node.class_name[:60]}' id='{node.automation_id[:30]}'")
                out.append(f"  name: {mask_name(node.name)}")
                out.append(f"  under: {chain(ancestors)}")
        ancestors.append(node)
    out.append(f"nodes with a 'H:MM do H:MM' name: {timed}")
    for node in nodes:
        folded = fold(node.name)
        if "dnes" in folded or "today" in folded:
            out.append(f"today?: {node.control_type} class='{node.class_name[:40]}' name='{node.name[:100]}'")
    out.append("event-like buttons without a time (all-day candidates), shape only:")
    seen = 0
    ancestors = []
    for node in nodes:
        del ancestors[node.depth:]
        in_grid = any("indayscrollcontainer" in f"{a.name} {a.automation_id} {a.class_name}".lower() for a in ancestors)
        ancestors.append(node)
        if node.control_type == "Button" and "content-" in node.class_name and not TIME_NAME.search(node.name) and seen < SAMPLES:
            seen += 1
            out.append(f"allday?: class='{node.class_name[:50]}' in_day_grid={in_grid} name_shape={mask_all_day(node.name)}")
    out.append("navigation candidates (controls that are not events):")
    shown_nav = 0
    for node in nodes:
        if shown_nav >= NAV_LIMIT:
            break
        if TIME_NAME.search(node.name) or "content-" in node.class_name or not node.name:
            continue
        if node.control_type in ("Button", "MenuItem", "Text", "TabItem", "SplitButton") and NAV_TEXT.search(fold(node.name)):
            shown_nav += 1
            out.append(f"nav: {node.control_type} id='{node.automation_id[:20]}' class='{node.class_name[:30]}' name='{node.name[:90]}'")
    return out
