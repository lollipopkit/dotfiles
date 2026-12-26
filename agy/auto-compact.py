#!/usr/bin/env python3
"""Antigravity Stop hook: auto-send /compact in tmux when context exceeds a
token threshold (default 200k) or the conversation has been idle (default 55m).

Config overrides (highest priority first):
  1. Environment variables:
       AGY_AUTO_COMPACT_DISABLE=1
       AGY_AUTO_COMPACT_TOKENS=200000          (0 disables token trigger)
       AGY_AUTO_COMPACT_IDLE_MINUTES=55        (0 disables idle trigger)
       AGY_AUTO_COMPACT_MIN_IDLE_TOKENS=30000  (skip idle compact on tiny chats)
       AGY_AUTO_COMPACT_COOLDOWN_SECONDS=300
       AGY_AUTO_COMPACT_ALLOW_BG_TASKS=1       (allow trigger when fullyIdle is false)
  2. Optional JSON file: ~/.gemini/config/auto-compact.json
       {"max_tokens": 200000, "idle_minutes": 55, "min_idle_tokens": 30000, "cooldown_seconds": 300}
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time

CACHE_DIR = Path.home() / ".cache" / "agy-auto-compact"
CONFIG_FILE = Path.home() / ".gemini" / "config" / "auto-compact.json"
LOG_FILE = CACHE_DIR / "events.log"
DEFAULTS = {
    "max_tokens": 200_000,
    "idle_minutes": 55,
    "min_idle_tokens": 30_000,
    "cooldown_seconds": 300,
}

USER_REQUEST_RE = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.DOTALL)
PROMPT_LINE_RE = re.compile(r"^\s*[❯›>]\s*(.*)$")
MODAL_HINT_RE = re.compile(r"(Esc to cancel|Always Allow|Yes,\s*allow|Allow once|Do you want to proceed)", re.I)


def load_config() -> dict[str, int]:
    cfg = dict(DEFAULTS)
    if CONFIG_FILE.is_file():
        try:
            raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for key in cfg:
                    val = raw.get(key)
                    if isinstance(val, (int, float)) and not isinstance(val, bool):
                        cfg[key] = max(0, int(val))
        except Exception:
            pass
    env_map = {
        "AGY_AUTO_COMPACT_TOKENS": "max_tokens",
        "AGY_AUTO_COMPACT_IDLE_MINUTES": "idle_minutes",
        "AGY_AUTO_COMPACT_MIN_IDLE_TOKENS": "min_idle_tokens",
        "AGY_AUTO_COMPACT_COOLDOWN_SECONDS": "cooldown_seconds",
    }
    for env_key, cfg_key in env_map.items():
        val = os.environ.get(env_key)
        if val is not None and val.strip():
            try:
                cfg[cfg_key] = max(0, int(val))
            except ValueError:
                pass
    return cfg


def log_event(msg: str) -> None:
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(f"[{ts}] {msg}\n")
    except Exception:
        pass


def safe_id(raw: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in raw) or "unknown"


def conv_state_path(conv_id: str) -> Path:
    return CACHE_DIR / f"conv_{safe_id(conv_id)}.json"


def pane_state_path(pane: str) -> Path:
    return CACHE_DIR / f"pane_{safe_id(pane)}.json"


@contextmanager
def state_lock(name: str):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    lock_file = CACHE_DIR / f"{safe_id(name)}.lock"
    with lock_file.open("a+", encoding="utf-8") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def write_json_atomic(path: Path, data: dict) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(path)


def find_tmux() -> str | None:
    for candidate in (shutil.which("tmux"), "/opt/homebrew/bin/tmux", "/usr/local/bin/tmux", "/usr/bin/tmux"):
        if candidate and os.access(candidate, os.X_OK):
            return candidate
    return None


def ps_table() -> dict[int, tuple[int, str]]:
    """Single `ps` pass: pid -> (ppid, comm_basename)."""
    out: dict[int, tuple[int, str]] = {}
    try:
        res = subprocess.run(["ps", "-eo", "pid=,ppid=,comm="], capture_output=True, text=True, timeout=2)
        if res.returncode != 0:
            return out
        for line in res.stdout.splitlines():
            parts = line.strip().split(None, 2)
            if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
                out[int(parts[0])] = (int(parts[1]), os.path.basename(parts[2].strip()))
    except Exception:
        pass
    return out


def ancestor_chain(pid: int, table: dict[int, tuple[int, str]]) -> list[tuple[int, str]]:
    chain: list[tuple[int, str]] = []
    seen: set[int] = set()
    cur = pid
    while cur > 1 and cur not in seen and cur in table:
        seen.add(cur)
        ppid, comm = table[cur]
        chain.append((cur, comm))
        cur = ppid
    return chain


def find_agy_pid(chain: list[tuple[int, str]]) -> int:
    for pid, comm in chain:
        if comm == "agy" or comm.startswith("agy-") or comm == "antigravity":
            return pid
    return 0


def resolve_tmux_context(tmux_bin: str) -> tuple[str, str, int] | None:
    """Return (tmux_env, pane_id, agy_pid) if running inside tmux, else None."""
    table = ps_table()
    chain = ancestor_chain(os.getpid(), table)
    agy_pid = find_agy_pid(chain)

    env_pane = os.environ.get("TMUX_PANE", "").strip()
    env_tmux = os.environ.get("TMUX", "").strip()
    # Require both TMUX and TMUX_PANE to avoid targeting a different tmux server.
    if env_pane and env_tmux:
        return env_tmux, env_pane, agy_pid

    try:
        res = subprocess.run(
            [tmux_bin, "list-panes", "-a", "-F", "#{pane_id} #{pane_pid}"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return None
        pid_to_pane: dict[int, str] = {}
        for line in res.stdout.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1].isdigit():
                pid_to_pane[int(parts[1])] = parts[0]
        for pid, _ in chain:
            if pid in pid_to_pane:
                return env_tmux, pid_to_pane[pid], agy_pid
    except Exception:
        return None
    return None


def parse_iso_ts(s: str) -> float | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp()
    except ValueError:
        return None


def inspect_transcript(path: str) -> dict:
    """Inspect transcript.jsonl tail for context tokens, latest step, checkpoints, and last user input."""
    info = {
        "ok": False,
        "ctx_tokens": 0,
        "last_step": -1,
        "last_planner_step": -1,
        "last_checkpoint_step": -1,
        "last_ts": 0.0,
        "last_user_input": "",
    }
    p = Path(path)
    if not p.is_file():
        return info
    try:
        st = p.stat()
        with p.open("rb") as f:
            size = st.st_size
            if size > 512 * 1024:
                f.seek(size - 512 * 1024)
                f.readline()  # drop partial first line
            lines = f.read().decode("utf-8", errors="ignore").splitlines()
    except Exception:
        return info

    parsed_any = False
    for line in lines:
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        parsed_any = True
        idx = rec.get("step_index")
        if isinstance(idx, int) and idx > info["last_step"]:
            info["last_step"] = idx
        ts = parse_iso_ts(str(rec.get("created_at", "")))
        if ts is not None and ts > info["last_ts"]:
            info["last_ts"] = ts
        rtype = rec.get("type")
        if rtype == "CHECKPOINT":
            info["ctx_tokens"] = 0
            if isinstance(idx, int) and idx > info["last_checkpoint_step"]:
                info["last_checkpoint_step"] = idx
        elif rtype == "PLANNER_RESPONSE":
            in_tok = rec.get("input_tokens") or 0
            cache_tok = rec.get("cache_read_tokens") or 0
            if isinstance(in_tok, (int, float)) and isinstance(cache_tok, (int, float)):
                total = int(in_tok + cache_tok)
                if total > 0:
                    info["ctx_tokens"] = total
                    if isinstance(idx, int) and idx > info["last_planner_step"]:
                        info["last_planner_step"] = idx
        elif rtype == "USER_INPUT":
            content = rec.get("content")
            if isinstance(content, str):
                info["last_user_input"] = content.strip()
    info["ok"] = parsed_any
    return info


def extract_user_text(text: str) -> str:
    t = text.strip()
    m = USER_REQUEST_RE.search(t)
    if m:
        return m.group(1).strip()
    return t


def is_compact_command(text: str) -> bool:
    t = extract_user_text(text)
    return t == "/compact" or t.startswith("/compact ")


def kill_old_watcher(pid: int | None, conv_id: str, nonce: str | None) -> None:
    if not isinstance(pid, int) or pid <= 1 or pid == os.getpid() or not nonce:
        return
    try:
        ps = subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(pid)], capture_output=True, text=True, timeout=2)
        if ps.returncode != 0:
            return
        cmd = ps.stdout.strip()
        if "--watch" not in cmd or conv_id not in cmd or nonce not in cmd:
            return
        os.kill(pid, signal.SIGTERM)
    except Exception:
        pass


def tmux_env_for(tmux_env: str) -> dict[str, str]:
    env = dict(os.environ)
    if tmux_env:
        env["TMUX"] = tmux_env
    return env


def pid_descends_from(child_pid: int, ancestor_pid: int, table: dict[int, tuple[int, str]]) -> bool:
    if child_pid <= 1 or ancestor_pid <= 1:
        return False
    return any(pid == ancestor_pid for pid, _ in ancestor_chain(child_pid, table))


def pane_ready(tmux_bin: str, tmux_env: str, pane: str, expected_agy_pid: int) -> tuple[bool, str]:
    try:
        res = subprocess.run(
            [tmux_bin, "display-message", "-p", "-t", pane, "#{pane_dead}|#{pane_in_mode}|#{pane_pid}|#{pane_current_command}"],
            capture_output=True,
            text=True,
            timeout=2,
            env=tmux_env_for(tmux_env),
        )
        if res.returncode != 0:
            return False, "pane_gone"
        parts = res.stdout.strip().split("|")
        if len(parts) != 4:
            return False, "bad_format"
        dead, in_mode, pane_pid_s, cmd = parts
        if dead != "0":
            return False, "pane_dead"
        if in_mode != "0":
            return False, "pane_in_copy_mode"
        if expected_agy_pid > 1 and pane_pid_s.isdigit():
            table = ps_table()
            if expected_agy_pid not in table:
                return False, "agy_exited"
            if not pid_descends_from(expected_agy_pid, int(pane_pid_s), table):
                return False, "agy_not_in_pane"
        return True, cmd
    except Exception as e:
        return False, f"tmux_error:{e}"


def capture_pane_tail(tmux_bin: str, tmux_env: str, pane: str, lines: int = 12) -> str | None:
    try:
        cap = subprocess.run(
            [tmux_bin, "capture-pane", "-p", "-t", pane, "-S", f"-{lines}"],
            capture_output=True,
            text=True,
            timeout=2,
            env=tmux_env_for(tmux_env),
        )
        return cap.stdout if cap.returncode == 0 else None
    except Exception:
        return None


def input_state_safe(pane_tail: str | None) -> tuple[bool, str]:
    """Ensure the TUI is not showing an interactive modal or a user draft."""
    if pane_tail is None:
        return True, "ok"
    if MODAL_HINT_RE.search(pane_tail):
        return False, "modal_visible"
    # Check the last prompt line for non-empty user text.
    non_empty = [ln for ln in pane_tail.splitlines() if ln.strip()]
    for ln in reversed(non_empty[-6:]):
        m = PROMPT_LINE_RE.match(ln)
        if m:
            body = m.group(1).strip()
            # Common placeholder hints in agy/CLI prompts are ignored; user drafts abort send.
            if body and not body.lower().startswith(("ask ", "type ", "enter ", "press ")):
                return False, "user_draft_present"
            break
    return True, "ok"


def prompt_has_unsubmitted_compact(pane_tail: str | None) -> bool:
    if not pane_tail:
        return False
    for ln in reversed([x for x in pane_tail.splitlines() if x.strip()][-6:]):
        m = PROMPT_LINE_RE.match(ln)
        if m:
            return m.group(1).strip().startswith("/compact")
    return False


def send_compact(tmux_bin: str, tmux_env: str, pane: str, transcript: str, base_step: int, agy_pid: int) -> bool:
    ready, detail = pane_ready(tmux_bin, tmux_env, pane, agy_pid)
    if not ready:
        log_event(f"skip send_compact pane={pane} reason={detail}")
        return False
    tail_before = capture_pane_tail(tmux_bin, tmux_env, pane)
    safe, why = input_state_safe(tail_before)
    if not safe:
        log_event(f"skip send_compact pane={pane} reason={why}")
        return False

    env = tmux_env_for(tmux_env)
    # Defer SIGTERM during keystroke injection so we never leave half-typed /compact behind.
    prev_handler = signal.signal(signal.SIGTERM, signal.SIG_IGN)
    try:
        subprocess.run([tmux_bin, "send-keys", "-t", pane, "-l", "/compact"], check=True, timeout=3, env=env)
        time.sleep(0.25)
        subprocess.run([tmux_bin, "send-keys", "-t", pane, "Enter"], check=True, timeout=3, env=env)
        time.sleep(1.5)
        after = inspect_transcript(transcript)
        if after["ok"] and after["last_step"] <= base_step:
            tail_after = capture_pane_tail(tmux_bin, tmux_env, pane)
            if prompt_has_unsubmitted_compact(tail_after):
                subprocess.run([tmux_bin, "send-keys", "-t", pane, "Enter"], check=True, timeout=3, env=env)
        return True
    except Exception as e:
        log_event(f"send_compact error pane={pane}: {e}")
        return False
    finally:
        signal.signal(signal.SIGTERM, prev_handler)


def can_trigger(state: dict, info: dict, cooldown_seconds: int, now: float, last_user_hint: str = "") -> tuple[bool, str]:
    if not info.get("ok"):
        return False, "transcript_unreadable"
    if is_compact_command(info["last_user_input"]) or is_compact_command(last_user_hint):
        return False, "last_input_was_compact"
    if info["last_checkpoint_step"] >= info["last_planner_step"] and info["last_checkpoint_step"] >= 0:
        return False, "already_checkpointed"
    last_at = float(state.get("last_compact_at", 0.0) or 0.0)
    last_step = int(state.get("last_compact_step", -1) if state.get("last_compact_step") is not None else -1)
    if now - last_at < cooldown_seconds:
        return False, f"cooldown({int(now - last_at)}s<{cooldown_seconds}s)"
    if info["last_step"] <= last_step:
        return False, f"no_new_steps({info['last_step']}<={last_step})"
    return True, "ok"


def still_owns_watcher(conv_id: str, pane: str, nonce: str) -> bool:
    cstate = read_json(conv_state_path(conv_id))
    if cstate.get("watcher_pid") != os.getpid() or cstate.get("watcher_nonce") != nonce:
        return False
    pstate = read_json(pane_state_path(pane))
    if pstate.get("conv_id") != conv_id:
        return False
    return True


def record_compact_and_release(conv_id: str, step: int, reason: str, now: float, nonce: str) -> None:
    with state_lock(f"conv_{conv_id}"):
        st = read_json(conv_state_path(conv_id))
        st["last_compact_at"] = now
        st["last_compact_step"] = step
        st["last_compact_reason"] = reason
        if st.get("watcher_pid") == os.getpid() and st.get("watcher_nonce") == nonce:
            st.pop("watcher_pid", None)
            st.pop("watcher_nonce", None)
            st.pop("watcher_mode", None)
        write_json_atomic(conv_state_path(conv_id), st)


def run_watcher(args: argparse.Namespace) -> None:
    cfg = load_config()
    tmux_bin = find_tmux()
    if not tmux_bin:
        return

    conv_id = args.conv_id
    transcript = args.transcript
    pane = args.pane
    tmux_env = args.tmux_env
    base_step = args.base_step
    agy_pid = args.agy_pid
    nonce = args.nonce

    if args.mode == "immediate":
        time.sleep(2.5)
        info = inspect_transcript(transcript)
        if not info["ok"] or info["last_step"] > base_step:
            log_event(f"conv={conv_id} immediate aborted: activity or read error ({base_step}->{info['last_step']})")
            return
        with state_lock(f"conv_{conv_id}"):
            if not still_owns_watcher(conv_id, pane, nonce):
                return
            state = read_json(conv_state_path(conv_id))
            now = time.time()
            ok, reason = can_trigger(state, info, cfg["cooldown_seconds"], now)
            if not ok:
                log_event(f"conv={conv_id} immediate skipped: {reason}")
                return
            if cfg["max_tokens"] <= 0 or info["ctx_tokens"] < cfg["max_tokens"]:
                return
        if send_compact(tmux_bin, tmux_env, pane, transcript, base_step, agy_pid):
            record_compact_and_release(conv_id, info["last_step"], f"tokens:{info['ctx_tokens']}", time.time(), nonce)
            log_event(f"conv={conv_id} sent /compact (reason=tokens {info['ctx_tokens']}>={cfg['max_tokens']}, pane={pane})")
        return

    idle_sec = cfg["idle_minutes"] * 60
    if idle_sec <= 0:
        return
    deadline = time.time() + idle_sec
    while True:
        remaining = deadline - time.time()
        if remaining <= 0:
            break
        time.sleep(min(30.0, remaining))
        if not still_owns_watcher(conv_id, pane, nonce):
            return
        info = inspect_transcript(transcript)
        if info["ok"] and info["last_step"] > base_step:
            return
        ready, detail = pane_ready(tmux_bin, tmux_env, pane, agy_pid)
        if not ready and detail in ("pane_gone", "pane_dead", "agy_exited", "agy_not_in_pane"):
            return

    info = inspect_transcript(transcript)
    if not info["ok"] or info["last_step"] > base_step:
        return
    if info["ctx_tokens"] < cfg["min_idle_tokens"]:
        log_event(f"conv={conv_id} idle skipped: ctx_tokens {info['ctx_tokens']} < min_idle_tokens {cfg['min_idle_tokens']}")
        return
    now = time.time()
    if info["last_ts"] > 0 and (now - info["last_ts"]) < (idle_sec - 10):
        return
    with state_lock(f"conv_{conv_id}"):
        if not still_owns_watcher(conv_id, pane, nonce):
            return
        state = read_json(conv_state_path(conv_id))
        ok, reason = can_trigger(state, info, cfg["cooldown_seconds"], now)
        if not ok:
            log_event(f"conv={conv_id} idle skipped: {reason}")
            return
    if send_compact(tmux_bin, tmux_env, pane, transcript, base_step, agy_pid):
        record_compact_and_release(conv_id, info["last_step"], f"idle:{cfg['idle_minutes']}m", time.time(), nonce)
        log_event(f"conv={conv_id} sent /compact (reason=idle {cfg['idle_minutes']}m, tokens={info['ctx_tokens']}, pane={pane})")


def handle_stop_hook() -> None:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except Exception:
        print("{}")
        return

    try:
        if os.environ.get("AGY_AUTO_COMPACT_DISABLE", "").strip().lower() in ("1", "true", "yes"):
            print("{}")
            return

        # Never interfere from subagents or battle mode sessions.
        if payload.get("parentConversationId") or payload.get("isBattleMode"):
            print("{}")
            return

        conv_id = str(payload.get("conversationId") or "").strip()
        transcript = str(payload.get("transcriptPath") or "").strip()
        reason = str(payload.get("terminationReason") or "")
        last_user_hint = str(payload.get("lastUserInput") or "")
        allow_bg = os.environ.get("AGY_AUTO_COMPACT_ALLOW_BG_TASKS", "").strip().lower() in ("1", "true", "yes")
        fully_idle = bool(payload.get("fullyIdle"))
        if not conv_id or not transcript:
            print("{}")
            return

        with state_lock(f"conv_{conv_id}"):
            state = read_json(conv_state_path(conv_id))
            kill_old_watcher(state.get("watcher_pid"), conv_id, state.get("watcher_nonce"))
            state.pop("watcher_pid", None)
            state.pop("watcher_nonce", None)
            state.pop("watcher_mode", None)

            if reason != "NO_TOOL_CALL" or (not fully_idle and not allow_bg):
                write_json_atomic(conv_state_path(conv_id), state)
                print("{}")
                return

            tmux_bin = find_tmux()
            resolved = resolve_tmux_context(tmux_bin) if tmux_bin else None
            if not resolved:
                write_json_atomic(conv_state_path(conv_id), state)
                print("{}")
                return

            tmux_env, pane, agy_pid = resolved
            # Isolate per-pane active conversation so /new or /resume cancels any prior session's watcher.
            with state_lock(f"pane_{pane}"):
                pstate = read_json(pane_state_path(pane))
                old_conv = str(pstate.get("conv_id") or "")
                if old_conv and old_conv != conv_id:
                    kill_old_watcher(pstate.get("watcher_pid"), old_conv, pstate.get("watcher_nonce"))
                write_json_atomic(pane_state_path(pane), {"conv_id": conv_id, "updated_at": time.time()})

            cfg = load_config()
            info = inspect_transcript(transcript)
            now = time.time()
            ok, skip_reason = can_trigger(state, info, cfg["cooldown_seconds"], now, last_user_hint=last_user_hint)

            mode: str | None = None
            if ok and cfg["max_tokens"] > 0 and info["ctx_tokens"] >= cfg["max_tokens"]:
                mode = "immediate"
            else:
                if not ok and cfg["max_tokens"] > 0 and info["ctx_tokens"] >= cfg["max_tokens"]:
                    log_event(f"conv={conv_id} token trigger deferred: {skip_reason}")
                if (
                    cfg["idle_minutes"] > 0
                    and info["ok"]
                    and info["ctx_tokens"] >= cfg["min_idle_tokens"]
                    and not is_compact_command(info["last_user_input"])
                    and not is_compact_command(last_user_hint)
                    and not (info["last_checkpoint_step"] >= info["last_planner_step"] and info["last_checkpoint_step"] >= 0)
                ):
                    mode = "idle"

            if mode:
                nonce = secrets.token_hex(8)
                cmd = [
                    sys.executable,
                    "-B",
                    os.path.abspath(__file__),
                    "--watch",
                    mode,
                    "--conv-id",
                    conv_id,
                    "--transcript",
                    transcript,
                    "--pane",
                    pane,
                    "--tmux-env",
                    tmux_env,
                    "--base-step",
                    str(info["last_step"]),
                    "--agy-pid",
                    str(agy_pid),
                    "--nonce",
                    nonce,
                ]
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                    close_fds=True,
                )
                state["watcher_pid"] = proc.pid
                state["watcher_nonce"] = nonce
                state["watcher_mode"] = mode
                with state_lock(f"pane_{pane}"):
                    write_json_atomic(
                        pane_state_path(pane),
                        {
                            "conv_id": conv_id,
                            "watcher_pid": proc.pid,
                            "watcher_nonce": nonce,
                            "updated_at": time.time(),
                        },
                    )
            write_json_atomic(conv_state_path(conv_id), state)
    except Exception as e:
        log_event(f"handle_stop_hook error: {e}")

    print("{}")


def main() -> None:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--watch", dest="mode", choices=("immediate", "idle"))
    ap.add_argument("--conv-id", default="")
    ap.add_argument("--transcript", default="")
    ap.add_argument("--pane", default="")
    ap.add_argument("--tmux-env", default="")
    ap.add_argument("--base-step", type=int, default=-1)
    ap.add_argument("--agy-pid", type=int, default=0)
    ap.add_argument("--nonce", default="")
    args, _ = ap.parse_known_args()
    if args.mode:
        try:
            run_watcher(args)
        except Exception as e:
            log_event(f"run_watcher error: {e}")
    else:
        handle_stop_hook()


if __name__ == "__main__":
    main()
