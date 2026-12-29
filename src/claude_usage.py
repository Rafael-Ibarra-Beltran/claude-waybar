"""Lecturas de uso de Claude, compartidas por el módulo de Waybar y el panel.

Dos fuentes locales, sin red ni credenciales:
- Límites del plan (toda la cuenta): ~/.cache/claude-usage/usage.json, que escribe la
  statusline de Claude Code (ver extras/claude-usage-writer.sh).
- Tokens (solo Claude Code en este equipo): los registros JSONL de ~/.claude/projects.
"""

import glob
import json
import os
import re
import time
from collections import defaultdict
from datetime import datetime, timedelta

HOME = os.path.expanduser("~")
LIMITS_FILE = os.path.join(HOME, ".cache/claude-usage/usage.json")
PROJECTS = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(HOME, ".claude"),
                        "projects")
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(HOME, ".cache"),
                     "claude-waybar", "tokens.json")
CACHE_VERSION = 1

WARNING, CRITICAL = 70, 90  # % de un límite
STALE = 15 * 60             # segundos hasta considerar viejo el dato de los límites
DAYS = 30                   # Claude Code borra los registros más viejos (cleanupPeriodDays)
WINDOWS = {"five_hour": ("5 horas", 5 * 3600), "seven_day": ("7 días", 7 * 86400)}

# USD por millón de tokens: entrada, salida, caché leída, caché escrita 5 min y 1 h.
# https://platform.claude.com/docs/en/about-claude/pricing (consultado el 2026-12-23)
PRICES = {
    "claude-fable-5-2": (8, 40, 0.20, 10, 16),
    "claude-opus-5-6": (4, 20, 0.20, 5, 8),
    "claude-opus-5-5": (4, 20, 0.20, 5, 8),
    "claude-sonnet-5-6": (2, 10, 0.10, 2.5, 4),
    "claude-sonnet-5-5": (2, 10, 0.10, 2.5, 4),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125, 0.20),
}
# Haiku 5.5 cuesta más si el prompt completo, con la caché, pasa de 100 000 tokens.
LONG_PROMPT = 100_000
LONG_PRICES = {"claude-haiku-5-5": (0.50, 2.50, 0.05, 0.625, 1)}
FAST = 2  # el modo rápido cuesta el doble


# --- Límites del plan ---------------------------------------------------------------

def level(percent):
    if percent is None or percent < WARNING:
        return ""
    return "critical" if percent >= CRITICAL else "warning"


def limits(now=None):
    """{"age": segundos, "windows": [...]}, o None si todavía no hay datos.

    percent es None si la ventana ya se reinició: el dato guardado dejó de valer.
    projected es el % al que se llegaría al final de la ventana con el ritmo actual.
    """
    now = now or time.time()
    try:
        with open(LIMITS_FILE) as f:
            saved = json.load(f)
        found, at = saved["rate_limits"], float(saved["at"])
        windows = []
        for key, (name, length) in WINDOWS.items():
            w = found.get(key)
            if not w or w.get("used_percentage") is None:
                continue
            percent, reset = float(w["used_percentage"]), w.get("resets_at")
            projected = None
            if reset and now >= reset:
                percent = reset = None
            elif reset:
                # Ritmo medido cuando se guardó el dato. Con menos del 10 % de la ventana
                # transcurrido, la proyección no dice nada útil.
                elapsed = length - (reset - at)
                if elapsed >= length / 10:
                    projected = percent * length / elapsed
            windows.append({"key": key, "name": name, "percent": percent, "reset": reset,
                            "projected": projected})
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return {"age": max(0, now - at), "windows": windows} if windows else None


# --- Tokens -------------------------------------------------------------------------

def project_name(folder, cwds):
    """Nombre del proyecto de una carpeta de registros.

    Claude Code la nombra con la ruta donde empezó la sesión y cambia por guiones todo lo
    que no es letra o número, así que se busca la ruta original entre las del registro.
    """
    for cwd in cwds:
        if re.sub(r"[^A-Za-z0-9]", "-", cwd) == folder:
            return "Carpeta personal" if cwd == HOME else os.path.basename(cwd) or cwd
    return None


def read_file(path, folder):
    """Peticiones de un registro: {"project": nombre, "rows": {clave: fila}}.

    Una respuesta ocupa varias líneas con el mismo uso, por eso la clave es única por
    respuesta. Se cuenta por iteración: las consultas al advisor llevan su propio modelo y
    no están en el uso general del mensaje.
    """
    rows, cwds = {}, {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"usage"' not in line:
                continue
            try:
                d = json.loads(line)
                if d.get("type") != "assistant":
                    continue
                message = d["message"]
                usage, model = message["usage"], message["model"]
                if model == "<synthetic>":  # mensajes locales, sin tokens
                    continue
                when = datetime.fromisoformat(d["timestamp"]).timestamp()
                fast = usage.get("speed") == "fast"
                for i, part in enumerate(usage.get("iterations") or [usage]):
                    written = part.get("cache_creation_input_tokens") or 0
                    hour = (part.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
                    rows[f"{message['id']}:{d.get('requestId')}:{i}"] = [
                        when, part.get("model") or model, d.get("sessionId"), fast,
                        part.get("input_tokens") or 0, part.get("output_tokens") or 0,
                        part.get("cache_read_input_tokens") or 0, written - hour, hour]
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            if d.get("cwd"):
                cwds[d["cwd"]] = None
    return {"project": project_name(folder, cwds), "rows": rows}


def load_rows():
    """Todas las peticiones recientes, {clave: (proyecto, fila)}. Solo relee lo que cambió."""
    try:
        with open(CACHE) as f:
            saved = json.load(f)
        old = saved["files"] if saved["version"] == CACHE_VERSION else {}
    except (OSError, ValueError, KeyError, TypeError):
        old = {}
    files, oldest = {}, time.time() - (DAYS + 1) * 86400
    for path in glob.glob(os.path.join(glob.escape(PROJECTS), "**", "*.jsonl"), recursive=True):
        try:
            st = os.stat(path)
            if st.st_mtime < oldest:
                continue
            entry, stamp = old.get(path), [st.st_mtime_ns, st.st_size]
            if not entry or entry["stamp"] != stamp:
                folder = os.path.relpath(path, PROJECTS).split(os.sep)[0]
                entry = read_file(path, folder) | {"stamp": stamp, "folder": folder}
            files[path] = entry
        except OSError:
            continue
    if files != old:
        save_cache(files)

    # Los registros de subagentes pueden no incluir la ruta inicial: vale la de su carpeta.
    names = {e["folder"]: e["project"] for e in files.values() if e["project"]}
    rows = {}
    for entry in files.values():
        name = names.get(entry["folder"]) or entry["folder"].strip("-")
        for key, row in entry["rows"].items():
            rows[key] = (name, row)
    return rows


def save_cache(files):
    tmp = f"{CACHE}.{os.getpid()}.tmp"
    try:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        with open(tmp, "w") as f:
            json.dump({"version": CACHE_VERSION, "files": files}, f)
        os.replace(tmp, CACHE)
    except OSError:
        pass  # sin caché solo tarda más


def cost(row):
    """Precio de una petición en la API, en USD. None si el modelo no está en la tabla."""
    _, model, _, fast, new, out, read, short, hour = row
    model = re.sub(r"-\d{8}$", "", model)  # algunos IDs terminan en fecha
    prices = PRICES.get(model)
    if new + read + short + hour > LONG_PROMPT:
        prices = LONG_PRICES.get(model, prices)
    if prices is None:
        return None
    total = sum(n * p for n, p in zip((new, out, read, short, hour), prices)) / 1e6
    return total * (FAST if fast else 1)


def model_name(model):
    """claude-opus-5-6 → Opus 5.6"""
    m = re.match(r"claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?:-|$)", model)
    if not m:
        return model
    return f"{m[1].capitalize()} {m[2]}" + (f".{m[3]}" if m[3] else "")


def summary(rows, days, now=None):
    """Totales de hoy (days=1) o de los últimos días, contando hoy, en hora local.

    "tokens" es entrada + salida + caché escrita. La caché leída va aparte: es el mismo
    contexto releído en cada petición y taparía todo lo demás.
    """
    now = datetime.fromtimestamp(now or time.time())
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start = today - timedelta(days=days - 1)
    if days == 1:
        slots = [f"{h:02}:00" for h in range(24)]
    else:
        slots = [(start + timedelta(days=i)).date() for i in range(days)]
    chart = dict.fromkeys(slots, 0)
    s = {"input": 0, "output": 0, "read": 0, "written": 0, "cost": 0.0, "unpriced": False}
    models, projects, sessions = defaultdict(int), defaultdict(int), set()
    for project, row in rows.values():
        when = datetime.fromtimestamp(row[0])
        slot = f"{when.hour:02}:00" if days == 1 else when.date()
        if when < start or slot not in chart:
            continue
        _, model, session, _, new, out, read, short, hour = row
        tokens = new + out + short + hour
        chart[slot] += tokens
        models[model_name(model)] += tokens
        projects[project] += tokens
        sessions.add(session)
        s["input"] += new
        s["output"] += out
        s["read"] += read
        s["written"] += short + hour
        price = cost(row)
        if price is None:
            s["unpriced"] = True
        else:
            s["cost"] += price

    def top(counts):
        return sorted(((k, v) for k, v in counts.items() if v), key=lambda kv: -kv[1])

    return s | {"tokens": s["input"] + s["output"] + s["written"], "sessions": len(sessions),
                "chart": list(chart.items()), "models": top(models), "projects": top(projects)}


# --- Texto --------------------------------------------------------------------------

def compact(n):
    """1234567 → 1.2 M"""
    for size, unit in ((1e9, "B"), (1e6, "M"), (1e3, "k")):
        # El margen evita "1000 k" justo antes de cambiar de unidad.
        if n >= size * 0.9995:
            value = n / size
            return f"{value:.0f} {unit}" if value >= 99.95 or unit == "k" else f"{value:.1f} {unit}"
    return str(n)


def duration(seconds):
    minutes = max(0, int(seconds // 60))
    days, hours, minutes = minutes // 1440, minutes // 60 % 24, minutes % 60
    if days:
        return f"{days} d {hours} h"
    return f"{hours} h {minutes} min" if hours else f"{minutes} min"


def ago(seconds):
    return "ahora" if seconds < 60 else f"hace {duration(seconds)}"


def reset_text(reset, now=None):
    now = now or time.time()
    when = datetime.fromtimestamp(reset)
    day = "" if when.date() == datetime.fromtimestamp(now).date() else \
        ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")[when.weekday()] + " "
    return f"Se reinicia en {duration(reset - now)} ({day}{when:%H:%M})"
