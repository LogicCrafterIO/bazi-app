"""
Flask web app for BaZi (八字) analysis.

Routes:
  GET  /                 -> index page
  POST /api/bazi         -> compute the four pillars from DOB + time + location
  POST /api/analyze      -> LLM analysis of a chart for a free-form question
  POST /api/geocode      -> resolve a city name to lat/long + timezone offline
"""
from __future__ import annotations

import os
import json
from datetime import datetime
from zoneinfo import ZoneInfoNotFoundError

import requests
from flask import Flask, jsonify, render_template, request

from . import bazi as bazi_mod
from . import llm
from .bazi import ELEMENT_EN
from .geocode import lookup_city
from .solar import utc_offset_from_timezone_name

app = Flask(__name__)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def build_chart_text(chart: dict) -> str:
    """Render a structured, LLM-friendly description of the chart."""
    lines = []
    dm = chart["day_master"]
    lines.append(f"Day Master: {dm['stem']} ({dm['element_en']}, {dm['yin_yang_en']})")
    lines.append("Four Pillars:")
    for p in chart["pillars"]:
        if not p.get("known", True):
            lines.append(f"  {p['name_en']} Pillar: Unknown (birth hour not provided)")
            continue
        lines.append(
            f"  {p['name_en']} Pillar: {p['stem']}{p['branch']}  "
            f"({p['stem_element_en']}{p['branch']}, Na Yin {p['nayin']}, "
            f"Ten God: {p['ten_god_en']})"
        )
    if not chart["shichen"].get("known", True):
        lines.append("Birth Shi Chen (2-hour period): Unknown (hour not provided)")
    else:
        lines.append(f"Birth Shi Chen (2-hour period): {chart['shichen']['name']} ({chart['shichen']['range']})")
    lines.append(f"True Solar Time: {chart['true_solar_time']}")
    tally = chart["element_tally"]
    lines.append("Five Element Distribution: " + ", ".join(f"{ELEMENT_EN[k]}: {v}" for k, v in tally.items()))
    luck = chart.get("luck_periods")
    if luck:
        lines.append(f"Luck Period Direction: {luck['direction_en']}")
        lines.append(
            f"Start of Luck Period at age: {luck['start_age']['years']} years "
            f"{luck['start_age']['months']} months "
            f"{luck['start_age']['days']} days"
        )
        lines.append("Luck Periods (Da Yun):")
        for p in luck["periods"]:
            lines.append(
                f"  {p['index']}: {p['stem']}{p['branch']} "
                f"(ages {p['start_age']}-{p['end_age']}, {p['nayin']}, "
                f"Ten God: {p['ten_god_en']})"
            )
    return "\n".join(lines)


def build_compatibility_text(chart_a: dict, chart_b: dict, compat: dict) -> str:
    """Render a structured prompt for the LLM romantic compatibility analysis."""
    a_dm = chart_a["day_master"]
    b_dm = chart_b["day_master"]
    lines = []
    lines.append("TWO BIRTH CHARTS FOR ROMANTIC COMPATIBILITY ANALYSIS")
    lines.append(f"Person A Day Master: {a_dm['stem']} ({a_dm['element_en']}, {a_dm['yin_yang_en']})")
    lines.append("Person A Pillars:")
    for p in chart_a["pillars"]:
        if not p.get("known", True):
            lines.append(f"  {p['name_en']}: Unknown (hour not provided)")
            continue
        lines.append(f"  {p['name_en']} Pillar: {p['stem']}{p['branch']} "
                     f"({p['stem_element_en']} {p['branch_element_en']}, Ten God: {p['ten_god_en']})")
    lines.append(f"Person B Day Master: {b_dm['stem']} ({b_dm['element_en']}, {b_dm['yin_yang_en']})")
    lines.append("Person B Pillars:")
    for p in chart_b["pillars"]:
        if not p.get("known", True):
            lines.append(f"  {p['name_en']}: Unknown (hour not provided)")
            continue
        lines.append(f"  {p['name_en']} Pillar: {p['stem']}{p['branch']} "
                     f"({p['stem_element_en']} {p['branch_element_en']}, Ten God: {p['ten_god_en']})")

    dm = compat.get("day_master", {})
    lines.append("")
    lines.append("COMPUTED COMPATIBILITY FACTORS:")
    lines.append(f"Day Master relationship: {dm.get('relation', 'n/a')}")
    if compat.get("harmonies"):
        lines.append("Six Harmonies (六合, harmonious): " +
                     ", ".join(f"{h['a']}-{h['b']}" for h in compat["harmonies"]))
    if compat.get("three_harmonies"):
        lines.append("Three Harmonies (三合, harmonious): " +
                     ", ".join(f"{t['a']}-{t['b']}" for t in compat["three_harmonies"]))
    if compat.get("clashes"):
        lines.append("Clashes (相冲, challenging): " +
                     ", ".join(f"{c['a']}-{c['b']}" for c in compat["clashes"]))
    lines.append(f"Rule-based compatibility score: {compat['score']}/100 ({compat['verdict']})")
    lines.append("")
    lines.append("Please provide a detailed romantic compatibility analysis covering: overall "
                 "chemistry and long-term potential, strengths of the pairing, challenges and conflict "
                 "areas (especially any clashes), communication style match, and practical advice for a "
                 "healthy relationship. Be balanced and realistic — BaZi shows tendencies, not destiny.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/bazi", methods=["POST"])
def api_bazi():
    data = request.get_json(force=True)
    chart, err = _build_chart(data)
    if err:
        return jsonify({"error": err}), 400
    return jsonify(chart)


def _build_chart(data: dict) -> tuple:
    """Parse birth data and compute a chart. Returns (chart, error_msg)."""
    try:
        year = int(data["year"])
        month = int(data["month"])
        day = int(data["day"])
        longitude = float(data["longitude"])
        timezone = data.get("timezone")
        gender = data.get("gender", "male")
        utc_offset = None if timezone else float(data["utc_offset"])
    except (KeyError, TypeError, ValueError) as e:
        return None, f"Invalid input parameters: {e}"

    # Hour is optional. If absent/null, default to noon and mark unknown.
    try:
        hour_known = data.get("hour") is not None
        hour = int(data["hour"]) if hour_known else 12
        minute = int(data["minute"]) if hour_known else 0
    except (KeyError, TypeError, ValueError) as e:
        return None, f"Invalid time: {e}"

    try:
        local_dt = datetime(year, month, day, hour, minute)
    except ValueError as e:
        return None, f"Invalid date/time: {e}"

    if timezone:
        try:
            utc_offset = utc_offset_from_timezone_name(timezone, local_dt)
        except (ZoneInfoNotFoundError, ValueError, TypeError, OverflowError):
            return None, "Invalid timezone; enter the UTC offset manually."

    chart = bazi_mod.compute_bazi(local_dt, longitude, utc_offset, hour_known=hour_known)

    # Compute luck periods (needs gender) — skip if hour unknown
    if hour_known:
        import sxtwl
        tst = datetime.fromisoformat(chart["true_solar_time"])
        day = sxtwl.fromSolar(tst.year, tst.month, tst.day)
        mgz = day.getMonthGZ()
        day_tg = bazi_mod.STEMS.index(chart["day_master"]["stem"])
        chart["luck_periods"] = bazi_mod.compute_luck_periods_full(
            day, tst, day_tg, mgz, gender
        )
    else:
        chart["luck_periods"] = None

    return chart, None


@app.route("/api/compatibility", methods=["POST"])
def api_compatibility():
    data = request.get_json(force=True)
    person_a = data.get("a") or {}
    person_b = data.get("b") or {}

    chart_a, err_a = _build_chart(person_a)
    chart_b, err_b = _build_chart(person_b)
    if err_a:
        return jsonify({"error": f"Person A: {err_a}"}), 400
    if err_b:
        return jsonify({"error": f"Person B: {err_b}"}), 400

    compat = bazi_mod.branch_compatibility(chart_a, chart_b)
    return jsonify({
        "a": chart_a,
        "b": chart_b,
        "compatibility": compat,
    })


@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    data = request.get_json(force=True)
    chart = data.get("chart")
    question = data.get("question", "").strip()
    if not chart or not question:
        return jsonify({"error": "Missing chart or question"}), 400

    chart_text = build_chart_text(chart)
    messages = llm.build_messages(chart_text, question)

    def generate():
        try:
            for delta in llm.chat_stream(messages):
                # JSON-encode each delta so newlines inside the content do not
                # break SSE framing (a raw newline would terminate the event).
                yield f"data: {json.dumps(delta)}\n\n"
        except requests.RequestException as e:
            yield f"data: [ERROR] {e}\n\n"
        yield "data: [DONE]\n\n"

    return app.response_class(generate(), mimetype="text/event-stream")


@app.route("/api/analyze_compatibility", methods=["POST"])
def api_analyze_compatibility():
    data = request.get_json(force=True)
    chart_a = data.get("a")
    chart_b = data.get("b")
    compat = data.get("compatibility")
    if not chart_a or not chart_b or not compat:
        return jsonify({"error": "Missing chart or compatibility data"}), 400

    prompt = build_compatibility_text(chart_a, chart_b, compat)
    question = data.get("question") or "Please analyze this romantic compatibility."
    messages = llm.build_messages(prompt, question)

    def generate():
        try:
            for delta in llm.chat_stream(messages):
                # JSON-encode each delta so newlines inside the content do not
                # break SSE framing (a raw newline would terminate the event).
                yield f"data: {json.dumps(delta)}\n\n"
        except requests.RequestException as e:
            yield f"data: [ERROR] {e}\n\n"
        yield "data: [DONE]\n\n"

    return app.response_class(generate(), mimetype="text/event-stream")


@app.route("/api/geocode", methods=["POST"])
def api_geocode():
    data = request.get_json(silent=True)
    city = data.get("city") if isinstance(data, dict) else None
    if not isinstance(city, str) or not city.strip() or len(city) > 200:
        return jsonify({"error": "Enter a city name (up to 200 characters)."}), 400
    try:
        local_dt = datetime.fromisoformat(data["local_datetime"]) if data.get("local_datetime") else None
        if local_dt is not None and local_dt.tzinfo is not None:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({"error": "Enter a valid birth date and time first."}), 400
    try:
        place = lookup_city(city)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    if place is None:
        return jsonify({"error": "City not found. Try City, Country or enter longitude and UTC offset manually."}), 404
    try:
        place["utc_offset"] = utc_offset_from_timezone_name(place["timezone"], local_dt)
    except (ZoneInfoNotFoundError, ValueError, OverflowError):
        return jsonify({"error": "Could not resolve the timezone. Enter longitude and UTC offset manually."}), 422
    return jsonify(place)



if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
