#!/usr/bin/env python3
# ==============================================================================
# ONVIFRec Manager — Panel web para gestionar cámaras de Frigate fácilmente
# ==============================================================================
# Un botón por cámara: Agregar, Editar, Probar (RTSP), Borrar.
# Escribe config/config.yml preservando el resto de la config y reinicia Frigate.
#
# Endpoints:
#   GET  /                      -> UI
#   GET  /api/cameras           -> lista de cámaras
#   POST /api/cameras           -> agregar/editar cámara
#   POST /api/cameras/delete    -> borrar cámara
#   POST /api/test              -> probar una URL RTSP (ffprobe)
#   POST /api/discover          -> descubrir cámaras en la red
#   POST /api/apply             -> reiniciar Frigate para aplicar cambios
# ==============================================================================

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from flask import Flask, jsonify, request, Response
from ruamel.yaml import YAML

CONFIG_PATH = Path(os.environ.get("FRIGATE_CONFIG", "/config/config.yml"))
FRIGATE_CONTAINER = os.environ.get("FRIGATE_CONTAINER", "onvifrec-frigate")
RTSP_PASSWORD = os.environ.get("RTSP_PASSWORD", "")

yaml = YAML()
yaml.preserve_quotes = True
yaml.indent(mapping=2, sequence=4, offset=2)

app = Flask(__name__)

# Plantillas de URL RTSP por tipo de cámara -------------------------------------
RTSP_TEMPLATES = {
    "xmeye":     "rtsp://{u}:{p}@{ip}:{port}/user={u}&password={p}&channel={ch}&stream={s}.sdp",
    "dahua":     "rtsp://{u}:{p}@{ip}:{port}/cam/realmonitor?channel={ch}&subtype={s}",
    "hikvision": "rtsp://{u}:{p}@{ip}:{port}/Streaming/Channels/{ch}0{s1}",
    "generic":   "rtsp://{u}:{p}@{ip}:{port}/stream{s1}",
    "custom":    "",  # el usuario pega la URL completa
}


def build_url(brand, ip, user, password, port, channel, stream):
    """stream: 0=principal, 1=sub."""
    tpl = RTSP_TEMPLATES.get(brand, "")
    if not tpl:
        return ""
    return tpl.format(u=user, p=password, ip=ip, port=port, ch=channel,
                      s=stream, s1=stream + 1)


def load_config():
    if not CONFIG_PATH.exists():
        return {}
    with CONFIG_PATH.open("r", encoding="utf-8") as f:
        return yaml.load(f) or {}


def save_config(cfg):
    # backup antes de escribir
    if CONFIG_PATH.exists():
        bak = CONFIG_PATH.with_suffix(".yml.bak")
        bak.write_text(CONFIG_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    with CONFIG_PATH.open("w", encoding="utf-8") as f:
        yaml.dump(cfg, f)


def cameras_from_config(cfg):
    """Extrae info legible de cada cámara desde go2rtc + cameras."""
    out = []
    streams = (cfg.get("go2rtc") or {}).get("streams") or {}
    cams = cfg.get("cameras") or {}
    for name in cams:
        main = streams.get(f"{name}_main", [None])
        sub = streams.get(f"{name}_sub", [None])
        main_url = main[0] if main else None
        sub_url = sub[0] if sub else None
        ip = None
        if main_url:
            m = re.search(r"@([\d.]+):", str(main_url))
            ip = m.group(1) if m else None
        out.append({
            "name": name,
            "ip": ip,
            "main_url": main_url,
            "sub_url": sub_url,
        })
    return out


def upsert_camera(cfg, name, main_url, sub_url):
    cfg.setdefault("go2rtc", {}).setdefault("streams", {})
    cfg.setdefault("cameras", {})
    streams = cfg["go2rtc"]["streams"]
    streams[f"{name}_main"] = [main_url]
    if sub_url:
        streams[f"{name}_sub"] = [sub_url]
    else:
        streams.pop(f"{name}_sub", None)

    detect_stream = f"{name}_sub" if sub_url else f"{name}_main"
    cfg["cameras"][name] = {
        "ffmpeg": {
            "inputs": [
                {"path": f"rtsp://127.0.0.1:8554/{name}_main",
                 "input_args": "preset-rtsp-restream",
                 "roles": ["record", "audio"]},
                {"path": f"rtsp://127.0.0.1:8554/{detect_stream}",
                 "input_args": "preset-rtsp-restream",
                 "roles": ["detect"]},
            ]
        },
        "detect": {"width": 640, "height": 480, "fps": 5},
    }


def delete_camera(cfg, name):
    (cfg.get("cameras") or {}).pop(name, None)
    streams = (cfg.get("go2rtc") or {}).get("streams") or {}
    streams.pop(f"{name}_main", None)
    streams.pop(f"{name}_sub", None)


def ffprobe_ok(url, timeout=8):
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-rtsp_transport", "tcp",
             "-select_streams", "v:0", "-show_entries", "stream=codec_name,width,height",
             "-of", "json", url],
            capture_output=True, text=True, timeout=timeout,
        )
        if r.returncode == 0 and r.stdout.strip():
            data = json.loads(r.stdout)
            streams = data.get("streams", [])
            if streams:
                s = streams[0]
                return True, f"{s.get('codec_name','?')} {s.get('width','?')}x{s.get('height','?')}"
        return False, (r.stderr.strip().split("\n")[-1] if r.stderr else "sin video")
    except subprocess.TimeoutExpired:
        return False, "timeout (¿IP/puerto/credenciales?)"
    except FileNotFoundError:
        return False, "ffprobe no instalado"
    except Exception as e:
        return False, str(e)


# ─── API ──────────────────────────────────────────────────────────────────────
@app.get("/api/cameras")
def api_list():
    return jsonify(cameras_from_config(load_config()))


@app.post("/api/build_url")
def api_build_url():
    d = request.json or {}
    main = build_url(d.get("brand", "xmeye"), d.get("ip", ""), d.get("user", "admin"),
                     d.get("password", ""), d.get("port", 554), d.get("channel", 1), 0)
    sub = build_url(d.get("brand", "xmeye"), d.get("ip", ""), d.get("user", "admin"),
                    d.get("password", ""), d.get("port", 554), d.get("channel", 1), 1)
    return jsonify({"main_url": main, "sub_url": sub})


@app.post("/api/test")
def api_test():
    url = (request.json or {}).get("url", "")
    if not url:
        return jsonify({"ok": False, "info": "URL vacía"})
    ok, info = ffprobe_ok(url)
    return jsonify({"ok": ok, "info": info})


@app.post("/api/cameras")
def api_upsert():
    d = request.json or {}
    name = (d.get("name") or "").strip()
    if not re.fullmatch(r"[a-zA-Z0-9_]+", name or ""):
        return jsonify({"ok": False, "error": "Nombre inválido (solo letras, números, _)"}), 400
    main_url = (d.get("main_url") or "").strip()
    sub_url = (d.get("sub_url") or "").strip() or None
    if not main_url:
        return jsonify({"ok": False, "error": "Falta la URL principal"}), 400
    cfg = load_config()
    upsert_camera(cfg, name, main_url, sub_url)
    save_config(cfg)
    return jsonify({"ok": True})


@app.post("/api/cameras/delete")
def api_delete():
    name = (request.json or {}).get("name", "")
    cfg = load_config()
    delete_camera(cfg, name)
    save_config(cfg)
    return jsonify({"ok": True})


@app.post("/api/discover")
def api_discover():
    d = request.json or {}
    cidr = d.get("cidr", "")
    args = [sys.executable, "/tools/discover-cams.py"]
    if cidr:
        args += ["--scan", cidr]
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=90)
        return jsonify({"ok": True, "output": r.stdout + r.stderr})
    except subprocess.TimeoutExpired:
        return jsonify({"ok": False, "output": "Timeout del escaneo (90s)"})


@app.post("/api/apply")
def api_apply():
    """Reinicia Frigate para aplicar cambios (via docker socket)."""
    try:
        r = subprocess.run(["docker", "restart", FRIGATE_CONTAINER],
                           capture_output=True, text=True, timeout=60)
        ok = r.returncode == 0
        return jsonify({"ok": ok, "output": r.stdout + r.stderr})
    except Exception as e:
        return jsonify({"ok": False, "output": str(e)})


@app.get("/")
def index():
    html = (Path(__file__).parent / "index.html").read_text(encoding="utf-8")
    return Response(html, mimetype="text/html")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001)
