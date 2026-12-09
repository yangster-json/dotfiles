#!/usr/bin/env python3
"""Query drives.app (starbase) like its search box, via the JSON API."""

import argparse
import json
import signal
import re
import ssl
import sys
import urllib.request

BASE = "https://drives.app.purestorage.com/api/starbase/api/v1"

# search key -> flattened drive field (mirrors the app bundle)
FIELDS = {
    "board": "board", "nand": "nand_name", "capacity_gb": "capacity_gb",
    "pcie_gen": "pcie_gen", "dies": "dies_per_package",
    "nand_iface": "nand_interface", "channels": "channel_count",
    "controller": "controller_vendor", "dram": "dram_size_gb",
    "plp": "power_backup", "suffix": "suffix", "location": "location",
    "serial": "serial_number", "model": "model", "testbed": "testbed",
    "bay": "slot", "slot": "device_slot",
}
COLS = ("testbed", "slot", "serial_number", "model", "board", "fw",
        "availability", "user", "ticket")


def fetch(path, insecure=False):
    ctx = ssl._create_unverified_context() if insecure else None
    with urllib.request.urlopen(BASE + path, context=ctx, timeout=60) as r:
        body = json.load(r)
    # list endpoints wrap rows in {"data": [...], "pagination": ...}
    return body["data"] if isinstance(body, dict) and "data" in body else body


def flatten(d):
    fc = d.get("flash_config") or {}
    slot = d.get("slot") or {}
    tb = d.get("testbed") or {}
    res = d.get("reservation") or None

    def s(v):
        return None if v is None else str(v)
    return {
        "serial_number": d.get("serial_number"), "model": fc.get("model", ""),
        "board": fc.get("board", ""), "slot": slot.get("label", ""),
        "device_slot": slot.get("device_slot"),
        "capacity_gb": s(fc.get("capacity_gb")) or "",
        "nand_name": fc.get("nand", ""), "pcie_gen": fc.get("pcie_gen", ""),
        "testbed": tb.get("name"), "suffix": fc.get("suffix"),
        "dies_per_package": s(fc.get("dies_per_package")),
        "nand_interface": fc.get("nand_interface"),
        "channel_count": s(fc.get("channel_count")),
        "controller_vendor": fc.get("controller_vendor"),
        "dram_size_gb": s(fc.get("dram_size_gb")),
        "power_backup": fc.get("plp_type"),
        "availability": d.get("availability"), "location": tb.get("location"),
        "reservation": res,
        # display only, not searched by bare words
        "_fw": d.get("firmware_rev"),
    }


def to_regex(text, whole):
    pat = re.sub(r"(?<![.])\*", ".*", text.strip())
    return re.compile(f"^(?:{pat})" + ("$" if whole else ""), re.I)


def parse_term(term):
    neg = term.startswith("!")
    body = term[1:].strip() if neg else term
    key, sep, val = body.partition(":")
    key = key.lower()
    if sep and key == "ras":
        return {"kind": "labels", "re": to_regex(val, False), "neg": neg}
    if sep and key in ("status", "user"):
        return {"kind": key, "re": to_regex(val, True), "neg": neg}
    if sep and key in FIELDS:
        return {"kind": "field", "field": FIELDS[key],
                "re": to_regex(val, True), "neg": neg}
    return {"kind": "any", "re": to_regex(body, False), "neg": neg}


def parse_query(q):
    return [[parse_term(t.strip()) for t in g.split("||") if t.strip()]
            for g in q.split("&&") if g.strip()]


def labels_index(launchpads):
    by_slot, by_name = {}, {}
    for lp in launchpads:
        labels = lp.get("labels") or []
        by_name[lp["name"]] = labels
        for ds in lp.get("partitioned_slots") or []:
            by_slot[(lp.get("testbed_name"), ds)] = labels
    return by_slot, by_name


def drive_labels(d, by_slot, by_name):
    tb = d["testbed"]
    if not tb:
        return []
    if d["device_slot"] and (tb, d["device_slot"]) in by_slot:
        return by_slot[(tb, d["device_slot"])]
    return by_name.get(f"lp-{tb}", by_name.get(tb, []))


def term_match(d, t, labels):
    rx = t["re"]
    if t["kind"] == "labels":
        hit = any(rx.search(x) for x in labels(d))
    elif t["kind"] == "status":
        hit = d["availability"] is not None and bool(rx.search(d["availability"]))
    elif t["kind"] == "user":
        who = (d["reservation"] or {}).get("created_by")
        hit = who is not None and bool(rx.search(who))
    elif t["kind"] == "field":
        v = d.get(t["field"])
        hit = v is not None and bool(rx.search(str(v)))
    else:
        hit = any(rx.search(str(v)) for k, v in d.items()
                  if v is not None and k != "reservation"
                  and not k.startswith("_"))
    return not hit if t["neg"] else hit


def row(d):
    r = d["reservation"] or {}
    return {"testbed": d["testbed"] or "", "slot": d["slot"],
            "serial_number": d["serial_number"], "model": d["model"],
            "board": d["board"], "fw": d["_fw"] or "",
            "availability": d["availability"] or "",
            "user": r.get("created_by", ""), "ticket": r.get("jira_ticket", "")}


def slot_key(r):
    s = r["slot"]
    return (r["testbed"], int(s) if str(s).isdigit() else 1 << 30, str(s))


def cmd_query(a):
    groups = parse_query(a.q)
    drives = [flatten(x) for x in fetch("/drives?limit=0", a.insecure)]
    cache = {}
    if any(t["kind"] == "labels" for g in groups for t in g):
        by_slot, by_name = labels_index(fetch("/launchpads", a.insecure))
    else:
        by_slot, by_name = {}, {}

    def labels(d):
        k = id(d)
        if k not in cache:
            cache[k] = drive_labels(d, by_slot, by_name)
        return cache[k]

    hits = [d for d in drives
            if all(any(term_match(d, t, labels) for t in g) for g in groups)]
    rows = sorted((row(d) for d in hits), key=slot_key)
    if a.json:
        json.dump(rows, sys.stdout, indent=1)
        print()
        return 0
    print(f"{len(rows)} of {len(drives)} drives match {a.q!r}")
    if rows:
        w = {c: max(len(c), *(len(str(r[c])) for r in rows)) for c in COLS}
        print("  ".join(c.ljust(w[c]) for c in COLS).rstrip())
        for r in rows:
            print("  ".join(str(r[c]).ljust(w[c]) for c in COLS).rstrip())
    return 0


def cmd_get(a):
    json.dump(fetch(a.path if a.path.startswith("/") else "/" + a.path,
                    a.insecure), sys.stdout, indent=1)
    print()
    return 0


def main():
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # quiet under head
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("-k", "--insecure", action="store_true",
                   help="skip TLS verification")
    sub = p.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("query", help="filter drives with app search syntax")
    q.add_argument("q")
    q.add_argument("--json", action="store_true")
    q.set_defaults(fn=cmd_query)
    g = sub.add_parser("get", help="raw GET of a starbase /api/v1 path")
    g.add_argument("path")
    g.set_defaults(fn=cmd_get)
    a = p.parse_args()
    try:
        return a.fn(a)
    except urllib.error.URLError as e:
        print(f"drives.app request failed: {e} (TLS? retry with -k)",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
