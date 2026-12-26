"""Status of the server on request, in Telegram. Alerts are sent by the panel itself (Alerts > Configuration).

Commands and buttons (/menu) query Prometheus and Loki, and only answer users listed in
TELEGRAM_ALLOWED_USER_IDS. /start replies to everyone with the chat and user id.

Updates are fetched from Telegram (long polling), so nothing here has to be reachable from outside.

Standard library only: aiogram peaked at ~170 MB RSS, this runs in ~20 MB.
"""

import json
import logging
import os
import time
import urllib.parse
import urllib.request
from html import escape

log = logging.getLogger("telegram-bot")

MAX_LEN = 4096  # Telegram message limit
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
PROMETHEUS_URL = os.environ.get("PROMETHEUS_URL", "http://prometheus:9090")
LOKI_URL = os.environ.get("LOKI_URL", "http://loki:3100")
ERROR_LEVEL = '"(?i)error|critical|fatal"'  # same selector as the alert rule for error lines
FS_FILTER = 'job="node", fstype!~"tmpfs|overlay|squashfs"'
COMMANDS = {
    "menu": "Status buttons",
    "oracle": "Oracle connectivity per service",
    "targets": "Scrape targets up/down",
    "host": "Host CPU / RAM / disk",
    "errors": "Latest error logs: /errors [service]",
}


def parse_user_ids(raw: str) -> set[int]:
    return {int(x) for x in raw.replace(" ", "").split(",") if x}


def format_oracle(result: list) -> str:
    if not result:
        return "🗄️ <b>Oracle</b>\nNo oracle_up data (no service probes Oracle, or the apps are down)."
    lines = ["🗄️ <b>Oracle</b>"]
    for r in sorted(result, key=lambda r: r["metric"].get("service", "")):
        up = float(r["value"][1]) >= 1
        lines.append(f"{'✅ up' if up else '❌ DOWN'} · {escape(r['metric'].get('service', '?'))}")
    return "\n".join(lines)


def format_targets(result: list) -> str:
    down = [r["metric"] for r in result if float(r["value"][1]) < 1]
    lines = [f"🎯 <b>Targets</b>: {len(result) - len(down)}/{len(result)} up"]
    lines += [f"❌ {escape(m.get('job', '?'))}" for m in down]
    return "\n".join(lines)


def format_host(cpu: list, mem: list, disk: list) -> str:
    stats = [
        f"{name} {float(result[0]['value'][1]):.0f}%"
        for name, result in (("CPU", cpu), ("RAM", mem), ("Disk", disk))
        if result
    ]
    return "🖥️ <b>Host</b>\n" + (" · ".join(stats) or "No node metrics.")


def format_errors(service: str, streams: list, limit: int = 3) -> str:
    entries = sorted((v for st in streams for v in st["values"]), key=lambda v: int(v[0]), reverse=True)[:limit]
    if not entries:
        return f"✅ <b>{escape(service)}</b>: no error logs in the last 24h"
    lines = [f"📜 <b>{escape(service)}</b>: latest errors"]
    for ts, line in entries:
        when = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(int(ts) / 1e9))
        lines.append(f"<i>{when}</i>\n<pre>{escape(line[:1000])}</pre>")
    return "\n".join(lines)


def http_json(url: str, params: dict | None = None, body: dict | None = None, timeout: int = 15) -> dict:
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def tg(method: str, **params) -> dict:
    return http_json(f"https://api.telegram.org/bot{TOKEN}/{method}", body=params, timeout=15 + params.get("timeout", 0))


def send(chat_id, text: str, markup: dict | None = None) -> None:
    # shortcut: cuts at the limit and may split an HTML tag; fine for alert-sized messages.
    params = {"chat_id": chat_id, "text": text[:MAX_LEN], "parse_mode": "HTML", "disable_web_page_preview": True}
    if markup:
        params["reply_markup"] = markup
    tg("sendMessage", **params)


def prom(query: str) -> list:
    return http_json(f"{PROMETHEUS_URL}/api/v1/query", {"query": query})["data"]["result"]


def view_oracle() -> str:
    return format_oracle(prom("min by (service) (oracle_up)"))


def view_targets() -> str:
    return format_targets(prom("min by (job) (up)"))


def view_host() -> str:
    return format_host(
        prom('100 * (1 - avg(rate(node_cpu_seconds_total{job="node", mode="idle"}[5m])))'),
        prom('100 * (1 - node_memory_MemAvailable_bytes{job="node"} / node_memory_MemTotal_bytes{job="node"})'),
        prom(f"max(100 * (1 - node_filesystem_avail_bytes{{{FS_FILTER}}} / node_filesystem_size_bytes{{{FS_FILTER}}}))"),
    )


def log_services() -> list[str]:
    since = str(int((time.time() - 86400) * 1e9))
    return sorted(http_json(f"{LOKI_URL}/loki/api/v1/label/service/values", {"start": since}).get("data") or [])


def view_errors(service: str) -> str:
    # json.dumps quotes the value as a LogQL string; callback data is client-supplied.
    query = f"{{service={json.dumps(service)}, level=~{ERROR_LEVEL}}}"
    since = str(int((time.time() - 86400) * 1e9))
    params = {"query": query, "start": since, "limit": "3", "direction": "backward"}
    return format_errors(service, http_json(f"{LOKI_URL}/loki/api/v1/query_range", params)["data"]["result"])


VIEWS = {"oracle": ("🗄️ Oracle", view_oracle), "targets": ("🎯 Targets", view_targets), "host": ("🖥️ Host", view_host)}

MENU = {
    "inline_keyboard": [
        [{"text": label, "callback_data": f"v:{key}"} for key, (label, _) in VIEWS.items()],
        [{"text": "📜 Latest errors", "callback_data": "errors"}],
    ]
}


def services_keyboard(services: list[str]) -> dict:
    # callback_data is capped at 64 bytes; longer service names are skipped.
    buttons = [{"text": s, "callback_data": f"e:{s}"} for s in services if len(f"e:{s}".encode()) <= 64]
    return {"inline_keyboard": [buttons[i : i + 2] for i in range(0, len(buttons), 2)]}


def safe(view, *args) -> str:
    try:
        return view(*args)
    except Exception as e:
        log.exception("query failed")
        return f"⚠️ Query failed: {escape(str(e))}"


def reply_services(chat_id) -> None:
    try:
        services = log_services()
    except Exception as e:
        log.exception("loki labels failed")
        send(chat_id, f"⚠️ Query failed: {escape(str(e))}")
        return
    if not services:
        send(chat_id, "No services in Loki for the last 24h.")
    else:
        send(chat_id, "Latest errors of which service?", services_keyboard(services))


def handle_update(update: dict, allowed: set[int]) -> None:
    if cb := update.get("callback_query"):
        if cb["from"]["id"] not in allowed:
            # Buttons in a group chat are visible to every member; stop the spinner for the rest.
            tg("answerCallbackQuery", callback_query_id=cb["id"], text="⛔ Not allowed", show_alert=True)
            return
        tg("answerCallbackQuery", callback_query_id=cb["id"])
        chat_id, data = cb["message"]["chat"]["id"], cb.get("data", "")
        if data.startswith("v:") and data[2:] in VIEWS:
            send(chat_id, safe(VIEWS[data[2:]][1]), MENU)
        elif data == "errors":
            reply_services(chat_id)
        elif data.startswith("e:"):
            send(chat_id, safe(view_errors, data[2:]), MENU)
        return

    msg = update.get("message") or {}
    text, user = msg.get("text", ""), msg.get("from", {})
    if not text.startswith("/") or "id" not in user:
        return
    command, _, args = text.partition(" ")
    command = command[1:].split("@")[0]
    chat_id = msg["chat"]["id"]
    if command == "start":  # open to everyone: it is how you find the ids for the env vars
        send(
            chat_id,
            f"Chat id: <code>{chat_id}</code>\nYour user id: <code>{user['id']}</code>\n"
            + ("Send /menu for status buttons." if user["id"] in allowed else "You are not allowed to run commands."),
        )
    elif user["id"] not in allowed:
        return
    elif command in ("menu", "help"):
        send(chat_id, "What do you want to check?", MENU)
    elif command in VIEWS:
        send(chat_id, safe(VIEWS[command][1]), MENU)
    elif command == "errors":
        if args.strip():
            send(chat_id, safe(view_errors, args.strip()), MENU)
        else:
            reply_services(chat_id)


def poll_once(offset: int, allowed: set[int]) -> int:
    """Answer waiting updates; returns the offset that confirms them."""
    updates = tg("getUpdates", offset=offset, timeout=50, allowed_updates=["message", "callback_query"])
    for update in updates["result"]:
        offset = update["update_id"] + 1  # also after a failure: it would come back forever
        try:
            handle_update(update, allowed)
        except Exception:
            log.exception("update failed")
    return offset


def poll(allowed: set[int]) -> None:
    offset = 0
    while True:
        try:
            offset = poll_once(offset, allowed)
        except Exception as e:
            log.warning("cannot fetch updates: %s", e)
            time.sleep(5)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    if not TOKEN:
        raise SystemExit("TELEGRAM_BOT_TOKEN is required")
    allowed = parse_user_ids(os.environ.get("TELEGRAM_ALLOWED_USER_IDS", ""))  # empty = nobody

    tg("deleteWebhook")  # left by earlier versions; Telegram refuses polling while one is set
    tg("setMyCommands", commands=[{"command": c, "description": d} for c, d in COMMANDS.items()])
    log.info("started; %d allowed users", len(allowed))
    poll(allowed)


if __name__ == "__main__":
    main()
