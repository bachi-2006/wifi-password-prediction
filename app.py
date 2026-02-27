"""
app.py — Flask-SocketIO web backend.

Run:   python app.py
Opens: http://127.0.0.1:5000
"""
from __future__ import annotations

import json
import os
import threading

from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit as sock_emit

from attacker import AttackSession
from profile import PersonProfile
from wifi_scanner import scan

# ─────────────────────────────────────────────────────────────────────────────

app = Flask(__name__)
app.config["SECRET_KEY"] = "wifipredictor_secret_2026"
socketio = SocketIO(app, async_mode="threading", cors_allowed_origins="*")

# Global session (one attack at a time)
_session: dict[str, AttackSession] = {}    # key = socket sid

# ─────────────────────────────────────────────────────────────────────────────
# HTTP Routes
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/scan", methods=["POST"])
def api_scan():
    try:
        nets = scan()
        return jsonify({"ok": True, "networks": [n.to_dict() for n in nets]})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/save_profile", methods=["POST"])
def api_save_profile():
    try:
        data = request.json or {}
        p = _dict_to_profile(data)
        path = "profile.json"
        p.save(path)
        return jsonify({"ok": True, "path": os.path.abspath(path)})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/load_profile", methods=["GET"])
def api_load_profile():
    try:
        p = PersonProfile.load("profile.json")
        return jsonify({"ok": True, "profile": p.__dict__})
    except FileNotFoundError:
        return jsonify({"ok": False, "error": "No saved profile found."}), 404
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────────────────
# Socket Events
# ─────────────────────────────────────────────────────────────────────────────

@socketio.on("connect")
def on_connect():
    sock_emit("server_ready", {"message": "Connected to WiFi Predictor server."})


@socketio.on("disconnect")
def on_disconnect():
    sid = request.sid
    if sid in _session:
        _session[sid].stop()
        del _session[sid]


@socketio.on("start_attack")
def on_start_attack(data: dict):
    sid  = request.sid
    ssid = (data.get("ssid") or "").strip()

    if not ssid:
        sock_emit("error", {"message": "No SSID selected."})
        return

    # Stop any existing session for this client
    if sid in _session:
        _session[sid].stop()

    previous = [p.strip() for p in (data.get("previous_passwords") or "").splitlines()
                if p.strip()]

    profile_data = data.get("profile") or {}
    profile = _dict_to_profile(profile_data) if profile_data else None

    min_len = int(data.get("min_len") or 6)
    max_len = int(data.get("max_len") or 20)
    timeout = int(data.get("timeout") or 12)

    session = AttackSession(
        ssid=ssid,
        previous_passwords=previous,
        profile=profile,
        min_len=min_len,
        max_len=max_len,
        connect_timeout=timeout,
    )
    _session[sid] = session

    def emit_fn(event: str, payload: dict):
        socketio.emit(event, payload, room=sid)

    session.start(emit_fn)
    sock_emit("attack_started", {"ssid": ssid, "previous": len(previous)})


@socketio.on("stop_attack")
def on_stop_attack():
    sid = request.sid
    if sid in _session:
        _session[sid].stop()
        sock_emit("log", {"text": "Stop requested — halting after current attempt.", "level": "warn"})


@socketio.on("ping_status")
def on_ping_status():
    sid = request.sid
    alive = _session[sid].is_alive() if sid in _session else False
    sock_emit("status", {"running": alive})


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _dict_to_profile(d: dict) -> PersonProfile:
    p = PersonProfile()
    for k, v in d.items():
        if hasattr(p, k):
            setattr(p, k, v)
    return p


# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import webbrowser, time
    print("\n  WiFi Password Predictor — Web Edition")
    print("  ──────────────────────────────────────")
    print("  Opening http://127.0.0.1:5000 …\n")
    threading.Timer(1.2, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    socketio.run(app, host="127.0.0.1", port=5000, debug=False, use_reloader=False)
