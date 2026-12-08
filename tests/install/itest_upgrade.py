"""Upgrade test: a test HA set up with an older release (by default each of the last three releases in turn), then the working copy put in its place and HA restarted.
Checks that settings, devices and the mode survive, that nothing errors in the log, and that the hint for devices on
'Observe only' in the mode 'Active' appears after the update and its repair really switches the setting off.

The code is replaced completely by an update, the stored data (settings, devices, entity ids, learned values) is not:
the new code has to take what any of the older releases stored.

Run:  python tests/install/itest_upgrade.py [old tag ...]   (Docker needed; uses port 18128, container vw-upgrade)
Rule: before every release the update from each of the last three releases has to pass."""

from __future__ import annotations

import io
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
import itest as it  # noqa: E402

NAME, PORT, RUN = "vw-upgrade", 18128, HERE / "run_upgrade"
it.BASE = f"http://localhost:{PORT}"
it.CONTAINER = NAME
# the test container never reaches our real server (news file, device check), as vw-test in test_waechter.ps1 (review B-N1)
NO_SERVER = ("--add-host", "www.aiwhatelse.eu:127.0.0.1", "--add-host", "aiwhatelse.eu:127.0.0.1")
COMP = "custom_components/viertelstunden_waechter"
results: list[tuple[bool, str, str]] = []


def log(ok: bool, what: str, detail: str = "") -> None:
    results.append((bool(ok), what, detail))
    print(("PASS  " if ok else "FAIL  ") + what + (f"  [{detail}]" if detail else ""), flush=True)


def docker(*args: str) -> str:
    return subprocess.run(["docker", *args], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout


def put_component(ref: str | None) -> None:
    target = RUN / COMP
    if target.exists():
        shutil.rmtree(target)
    if ref is None:
        shutil.copytree(REPO / COMP, target)
        return
    data = subprocess.run(["git", "-C", str(REPO), "archive", "--format=tar", ref, COMP], capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(RUN, filter="data")


def manifest_version() -> str:
    import json
    return json.loads((RUN / COMP / "manifest.json").read_text(encoding="utf-8"))["version"]


def last_releases(n: int = 3) -> list[str]:
    import json
    tags = subprocess.run(["git", "-C", str(REPO), "tag", "--sort=-v:refname", "--list", "v*"], capture_output=True, text=True).stdout.split()
    current = "v" + json.loads((REPO / COMP / "manifest.json").read_text(encoding="utf-8"))["version"]
    # the tag of the manifest version counts too while the working copy is not that release (the version is raised only at the
    # release, so before it the last release has the same number; 30.11.2026: the update from 0.16.0 was left out)
    changed = subprocess.run(["git", "-C", str(REPO), "diff", "--quiet", current, "--", COMP], capture_output=True).returncode != 0
    return [t for t in tags if t != current or changed][:n]


def upgrade_from(OLD: str) -> None:
    docker("rm", "-f", NAME)
    if RUN.exists():
        shutil.rmtree(RUN)
    shutil.copytree(HERE / "config", RUN)
    put_component(OLD)
    old_version = manifest_version()
    docker("run", "-d", "--name", NAME, *NO_SERVER, "-p", f"{PORT}:8123", "-v", f"{RUN}:/config", "-e", "TZ=Europe/Vienna",
           "ghcr.io/home-assistant/home-assistant:stable")
    log(it.wait_ready(300), f"old version {old_version} ({OLD}) starts")
    ok, err = it.onboard()
    log(ok, "onboarding", err)
    it.wait_for(lambda: (it.state("sensor.netzbezug") or {}).get("state") not in (None, "unknown", "unavailable"), 120)
    _, err = it.flow_finish("/api/config/config_entries/flow", {"handler": "viertelstunden_waechter"},
                            {"name": "Viertelstunden-Wächter", "grid_power": "sensor.netzbezug", "limit_kw": 10.0, "margin_kw": 0.5})
    eid = it.api("GET", "/api/config/config_entries/entry?domain=viertelstunden_waechter")[1][0]["entry_id"]
    res, err = it.flow_finish("/api/config/config_entries/subentries/flow", {"handler": [eid, "wallbox"]},
                              {"name": "Wallbox", "priority": 1, "power_entity": "sensor.wallbox_leistung",
                               "current_entity": "input_number.wb_strom", "min_current": 6, "max_current": 16, "observe_only": True})
    log(bool(res), "old version: wallbox set up (with 'Observe only' where the version knows it)", str(err or ""))
    # 0.16.2 (review 2, B2-5): a switchable device of the old version, without the fields of the socket lock (start power,
    # running entity, rest after the run): after the update it must work as before
    res, err = it.flow_finish("/api/config/config_entries/subentries/flow", {"handler": [eid, "switch"]},
                              {"name": "Pool", "priority": 2, "switch_entity": "input_boolean.pool_pumpe",
                               "power_entity": "sensor.pool_leistung", "min_power_w": 100})
    log(bool(res), "old version: switchable device set up (without the fields of 0.16.2)", str(err or ""))
    time.sleep(10)
    it.svc("select", "select_option", {"entity_id": "select.viertelstunden_wachter_betriebsart", "option": "active"})
    time.sleep(5)
    log((it.state("select.viertelstunden_wachter_betriebsart") or {}).get("state") == "active", "old version: mode 'Active'")
    subs_before = it.ws_session()[0]({"type": "config_entries/subentries/list", "entry_id": eid})[0]["result"]
    had_observe = "beobachten" in _sub(subs_before, "Wallbox")["title"]
    pool_title = (_sub(subs_before, "Pool") or {}).get("title")
    entities_before = sorted(e["entity_id"] for e in it.ws_session()[0]({"type": "config/entity_registry/list"})[0]["result"]
                             if e["platform"] == "viertelstunden_waechter")

    # ---------- update: stop, new files, start (as HACS does it) ----------
    docker("stop", "-t", "120", NAME)   # time to write the last states, as a normal restart does
    put_component(None)
    new_version = manifest_version()
    docker("start", NAME)
    log(it.wait_ready(300), f"after the update to {new_version} HA starts")
    it.wait_for(lambda: (it.state("select.viertelstunden_wachter_betriebsart") or {}).get("state") not in (None, "unknown", "unavailable"), 120)
    time.sleep(10)
    call, ws = it.ws_session()
    entry = it.api("GET", "/api/config/config_entries/entry?domain=viertelstunden_waechter")[1][0]
    log(entry["state"] == "loaded", "the guard loads after the update", entry["state"])
    log((it.state("select.viertelstunden_wachter_betriebsart") or {}).get("state") == "active", "mode stays 'Active'")
    entities_after = sorted(e["entity_id"] for e in call({"type": "config/entity_registry/list"})[0]["result"]
                            if e["platform"] == "viertelstunden_waechter")
    missing = sorted(set(entities_before) - set(entities_after))
    log(not missing, "no entity lost", ", ".join(missing))
    subs = call({"type": "config_entries/subentries/list", "entry_id": eid})[0]["result"]
    log(len(subs) == 2 and _sub(subs, "Wallbox") is not None, "the wallbox is still there", str([s["title"] for s in subs]))

    # the switchable device of the old version (review 2, B2-5): same title, no socket lock, its dialog opens with the new fields
    pool = _sub(subs, "Pool") or {}
    log(pool_title is not None and pool.get("title") == pool_title and "vorsorglich" not in pool_title,
        "the switchable device is still there, its title unchanged", f"{pool_title} -> {pool.get('title')}")
    status = it.state("sensor.viertelstunden_wachter_status") or {}
    log(bool(status) and "precaution" not in (status.get("attributes") or {}),
        "after the update: no precautionary lock for the switchable device (no attribute 'precaution')")
    base = "/api/config/config_entries/subentries/flow"
    s, d = it.api("POST", base, {"handler": [eid, "switch"], "source": "reconfigure", "subentry_id": pool.get("subentry_id")})
    fields = {f["name"]: (f.get("description") or {}).get("suggested_value", f.get("default")) for f in (d or {}).get("data_schema", [])}
    log(s == 200 and d.get("type") == "form" and fields.get("start_kw") == 0 and fields.get("start_idle_min") == 30,
        "'Change device' of the switchable device opens: start power 0, rest after the run 30 min", str(fields)[:200])
    if isinstance(d, dict) and d.get("flow_id"):
        it.api("DELETE", f"{base}/{d['flow_id']}")   # closed without saving

    # pause (0.16.1) and its coupling with Plugwhen (0.16.1): new after the update, off, the switch on, a pause works
    pause = it.state("select.viertelstunden_wachter_pause") or {}
    log(pause.get("state") == "off" and {"pause_until", "pause_set_at", "pause_source"} <= set(pause.get("attributes") or {}),
        "after the update: the select 'Pause' is there, off, with its attributes", str(pause)[:160])
    log((it.state("switch.viertelstunden_wachter_pause_mit_plugwhen_koppeln") or {}).get("state") == "on",
        "after the update: 'Link pause with Plugwhen' is there and on")
    it.svc("select", "select_option", {"entity_id": "select.viertelstunden_wachter_pause", "option": "1h"})
    ok = it.wait_for(lambda: (it.state("sensor.viertelstunden_wachter_status") or {}).get("state") == "paused", 60, 5)
    log(bool(ok) and (it.state("select.viertelstunden_wachter_betriebsart") or {}).get("state") == "active",
        "after the update: a pause works and the mode stays", str((it.state("sensor.viertelstunden_wachter_status") or {}).get("state")))
    it.svc("select", "select_option", {"entity_id": "select.viertelstunden_wachter_pause", "option": "off"})
    it.wait_for(lambda: (it.state("sensor.viertelstunden_wachter_status") or {}).get("state") != "paused", 60, 5)

    # 0.16.2 (review B3): the new switches after the update - *News* on, the Beta switch *Use the saved budget* off, no extra
    # in the status sensor. Found by their unique_id in the registry, not by a fixed entity id
    reg = [e for e in call({"type": "config/entity_registry/list"})[0]["result"] if e["platform"] == "viertelstunden_waechter"]

    def by_key(key: str) -> str | None:
        return next((e["entity_id"] for e in reg if str(e.get("unique_id")) == f"{eid}_{key}"), None)

    news, budget = by_key("news"), by_key("saved_budget")
    log(news is not None and (it.state(news) or {}).get("state") == "on", "after the update: 'News' is there and on", str(news))
    log(budget is not None and (it.state(budget) or {}).get("state") == "off",
        "after the update: 'Use the saved budget of the quarter hour (Beta)' is there and off", str(budget))
    # 0.16.2 (switch-over hint): the switch *Hide the switch-over hint* is there and off (its default), the sensor is there and
    # shows no hint in the mode Active; the old store without `beobachtet` starts without an error
    hidden, hint = by_key("hint_hidden"), by_key("switch_hint")
    log(hidden is not None and (it.state(hidden) or {}).get("state") == "off",
        "after the update: 'Hide the switch-over hint' is there and off", str(hidden))
    log(hint is not None and (it.state(hint) or {}).get("state") == "none",
        "after the update: 'Switch-over hint' is there and shows none in the mode Active", str((it.state(hint) or {}).get("state")))
    status = it.state("sensor.viertelstunden_wachter_status") or {}
    log(bool(status) and "budget_extra_kw" not in (status.get("attributes") or {}),
        "after the update: the status sensor has no 'budget_extra_kw'", str(sorted(status.get("attributes") or {}))[:160])

    def issues():
        return [i["issue_id"] for i in call({"type": "repairs/list_issues"})[0]["result"]["issues"] if i["domain"] == "viertelstunden_waechter"]

    wb_title = _sub(subs, "Wallbox")["title"]
    if not had_observe:   # the old version did not know 'Observe only' per device (before 0.14.0): nothing to hint at
        log("observe_only_active" not in issues() and "beobachten" not in wb_title,
            "old version without 'Observe only': no hint, the wallbox acts", f"{wb_title} {issues()}")
        ws.close()
        check_log(OLD)
        return
    log("observe_only_active" in issues(), "hint under Repairs: 'Active' with the wallbox on 'Observe only'", str(issues()))
    s, d = it.api("POST", "/api/repairs/issues/fix", {"handler": "viertelstunden_waechter", "issue_id": "observe_only_active"})
    log(s == 200 and "Wallbox" in str(d.get("description_placeholders")), "the repair dialog names the wallbox", str(d)[:150])
    s, d = it.api("POST", f"/api/repairs/issues/fix/{d.get('flow_id')}", {})
    log(s == 200 and d.get("type") == "create_entry", "confirm", str(d)[:120])
    def wb_now() -> str:
        return _sub(call({"type": "config_entries/subentries/list", "entry_id": eid})[0]["result"], "Wallbox")["title"]

    ok = it.wait_for(lambda: "observe_only_active" not in issues() and "beobachten" not in wb_now(), 60)
    stored = docker("exec", NAME, "cat", "/config/.storage/core.config_entries")
    log(ok and '"observe_only":false' in stored.replace(" ", ""), "after the repair the wallbox is no longer on 'Observe only'",
        wb_now())
    ws.close()
    check_log(OLD)


def _sub(subs: list[dict], name: str) -> dict | None:
    """The device (subentry) whose title contains its name (the title begins with the priority)."""
    return next((s for s in subs if name in str(s.get("title"))), None)


def check_log(old: str) -> None:
    logs = subprocess.run(["docker", "logs", NAME], capture_output=True, text=True, encoding="utf-8", errors="replace")
    bad = [line for line in (logs.stdout + logs.stderr).splitlines()
           if "viertelstunden_waechter" in line and ("ERROR" in line or "Error importing" in line or "Traceback" in line)]
    log(not bad, f"{old}: no errors of the guard in the log", bad[0][:200] if bad else "")
    docker("rm", "-f", NAME)


def main() -> int:
    olds = sys.argv[1:] or last_releases()
    for old in olds:
        print(f"\n===== update from {old} =====", flush=True)
        try:
            upgrade_from(old)
        except Exception as exc:  # one broken run must not hide the others
            log(False, f"{old}: run broke off", f"{type(exc).__name__}: {exc}")
    passed = sum(1 for ok, _, _ in results if ok)
    print(f"\nERGEBNIS: {passed} von {len(results)} Pruefungen bestanden (Update von {', '.join(olds)})", flush=True)
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
