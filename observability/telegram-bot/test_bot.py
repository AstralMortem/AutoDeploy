from bot import format_errors, format_host, format_oracle, format_targets, parse_user_ids

assert parse_user_ids(" 1, 22 ,") == {1, 22}
assert parse_user_ids("") == set()

oracle = format_oracle([
    {"metric": {"service": "b"}, "value": [0, "0"]},
    {"metric": {"service": "a<x>"}, "value": [0, "1"]},
])
assert oracle.index("✅ up · a&lt;x&gt;") < oracle.index("❌ DOWN · b")
assert "No oracle_up data" in format_oracle([])

targets = format_targets([{"metric": {"job": "api"}, "value": [0, "0"]}, {"metric": {"job": "x"}, "value": [0, "1"]}])
assert "1/2 up" in targets and "❌ api" in targets

host = format_host([{"metric": {}, "value": [0, "12.3"]}], [], [{"metric": {}, "value": [0, "80"]}])
assert "CPU 12% · Disk 80%" in host

errors = format_errors("api", [
    {"values": [["1000000000000000000", "old"], ["3000000000000000000", '{"event": "boom <1>"}']]},
    {"values": [["2000000000000000000", "mid"]]},
], limit=2)
assert errors.index("boom &lt;1&gt;") < errors.index("mid") and "old" not in errors
assert "no error logs" in format_errors("api", [])
print("ok")

import bot

sent = []
bot.tg = lambda method, **p: sent.append((method, p)) or {}
bot.VIEWS["oracle"] = ("o", lambda: "oracle-view")


def msg(uid, text):
    return {"message": {"text": text, "from": {"id": uid}, "chat": {"id": 5}}}


bot.handle_update(msg(7, "/oracle"), {42})
assert sent == []  # not allowed: ignored
bot.handle_update(msg(42, "/oracle@my_bot"), {42})
assert sent[-1][1]["text"] == "oracle-view" and sent[-1][1]["reply_markup"] == bot.MENU
bot.handle_update(msg(7, "/start"), {42})
assert "not allowed" in sent[-1][1]["text"] and "<code>7</code>" in sent[-1][1]["text"]
bot.handle_update({"callback_query": {"id": "c", "from": {"id": 7}, "data": "v:oracle", "message": {"chat": {"id": 5}}}}, {42})
assert sent[-1] == ("answerCallbackQuery", {"callback_query_id": "c", "text": "⛔ Not allowed", "show_alert": True})
bot.handle_update({"callback_query": {"id": "c", "from": {"id": 42}, "data": "v:oracle", "message": {"chat": {"id": 5}}}}, {42})
assert sent[-1][1]["text"] == "oracle-view"
print("ok")

updates = {"result": [{"update_id": 8, "message": None, "callback_query": {}}, {"update_id": 9, **msg(42, "/oracle")}]}
bot.tg = lambda method, **p: updates if method == "getUpdates" else sent.append((method, p)) or {}
assert bot.poll_once(0, {42}) == 10  # a broken update is skipped, and the next one still answered
assert sent[-1][1]["text"] == "oracle-view"
print("ok")
