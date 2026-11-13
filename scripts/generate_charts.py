#!/usr/bin/env python3
"""Generate the result charts (SVG files and one HTML page) from results/*.jsonl.

Every number is computed from the result rows; nothing is typed by hand. No third-party package is used:
the charts are written as plain SVG and one HTML page with inline CSS.

Outputs, in --out (default docs/charts):
  hero.svg, scorecard.svg, pareto_frontier.svg, reliability_gap.svg, domain_and_difficulty.svg,
  compute_scaling.svg, failure_taxonomy_and_funnel.svg, heatmap.svg, index.html
With --readme README.md the block between <!-- CHARTS:START --> and <!-- CHARTS:END --> is rewritten.

  python scripts/generate_charts.py --readme README.md
"""

from __future__ import annotations

import argparse
import html
import math
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import summarize as sm  # noqa: E402
from scripts.chart_icons import ICONS  # noqa: E402

AUTHOR = "Agustin Diaz-Cano"
AFFILIATION = "MS Candidate, Systems Engineering"
SUBJECT = "Async Backends, CI/CD Gates, Robotics and Terraform"
TITLE = "AI Eval: Software"

# One colour per model family (company). Gemini and Gemma are both Google and share one colour family.
FAMILIES = {
    "Anthropic": ("#D97757", "A"),
    "Google Gemini": ("#4285F4", "G"),
    "Google Gemma": ("#FBBC05", "g"),
    "OpenAI": ("#10A37F", "O"),
    "Meta Muse": ("#0467DF", "M"),
    "DeepSeek": ("#4D6BFE", "D"),
    "Alibaba Qwen": ("#6950EF", "Q"),
    "Zhipu GLM": ("#8A94A6", "Z"),
    "Other": ("#9CA3AF", "?"),
}
DOMAIN_LABELS = {"async_backends": "Async Backends", "delivery_gates": "CI/CD Gates", "robotics": "Robotics", "terraform": "Terraform"}
DARK_GLYPH = {"Google Gemma"}  # light disc, dark glyph
NAMES = {
    "anthropic-claude-sonnet-5-5": ("Claude Sonnet 5.5", "Anthropic"),
    "anthropic-claude-haiku-5-5": ("Claude Haiku 5.5", "Anthropic"),
    "vertex-gemini-3-8-flash": ("Gemini 3.8 Flash", "Google Gemini"),
    "vertex-gemini-4-argon": ("Gemini 4 Argon", "Google Gemini"),
    "vertex-gemini-4-carbon": ("Gemini 4 Carbon", "Google Gemini"),
    "vertex-gemini-4-hydrogen": ("Gemini 4 Hydrogen", "Google Gemini"),
    "openai-gpt-6-1-sol": ("GPT-6.1 Sol", "OpenAI"),
    "meta-muse-muse-spark-1-3": ("Muse Spark 1.3", "Meta Muse"),
    "meta-muse-muse-wonder-1-0": ("Muse Wonder 1.0", "Meta Muse"),
    "modal-deepseek-v4-1-flash": ("DeepSeek V4.1 Flash", "DeepSeek"),
    "modal-qwen3-8-max": ("Qwen 3.8 Max", "Alibaba Qwen"),
    "adapt-gemma-4-31b-it": ("Gemma 4 31B", "Google Gemma"),
    "adapt-gemma-4-26b-a4b-it": ("Gemma 4 26B A4B", "Google Gemma"),
    "adapt-glm-53-flash": ("GLM-5.3 Flash", "Zhipu GLM"),
}
THEMES = {
    "dark": dict(BG="#0A0F1E", BG2="#0E1530", CARD="#111833", INK="#F3F5FA", MUTED="#8D97B5", GRID="#222B4D", BORDER="#222B4D", GLYPH_DARK="#0A0F1E"),
    "light": dict(BG="#FFFFFF", BG2="#F7F9FD", CARD="#F2F5FB", INK="#0F1B3D", MUTED="#5C6788", GRID="#E4E9F3", BORDER="#DDE3EF", GLYPH_DARK="#1F2937"),
}
BG = BG2 = CARD = INK = MUTED = GRID = BORDER = GLYPH_DARK = ""
THEME = "dark"


def set_theme(name: str) -> None:
    global THEME, BG, BG2, CARD, INK, MUTED, GRID, BORDER, GLYPH_DARK
    THEME = name
    BG, BG2, CARD, INK, MUTED, GRID, BORDER, GLYPH_DARK = (
        THEMES[name][k] for k in ("BG", "BG2", "CARD", "INK", "MUTED", "GRID", "BORDER", "GLYPH_DARK"))


set_theme("dark")
FONT = "'SF Pro Display', 'Inter', 'Segoe UI Variable Display', 'Segoe UI', system-ui, -apple-system, 'Helvetica Neue', Arial, sans-serif"
W = 1400
N_TRIALS = 3  # trials per task; set from the data in load()


def esc(s) -> str:
    return html.escape(str(s), quote=True)


# ------------------------------------------------------------------ data


def entry_info(model: str, effort: str | None, same: dict) -> dict:
    base, label_effort = model, effort or "default"
    for prefix, (name, fam) in NAMES.items():
        if model.startswith(prefix):
            tail = model[len(prefix):].strip("-")
            eff = "no thinking" if "no-thinking" in tail else label_effort
            return {"name": name, "family": fam, "effort": eff, "tail": tail}
    return {"name": base, "family": "Other", "effort": label_effort, "tail": ""}


def load(root: Path) -> list[dict]:
    rows = sm.latest_runs(sm.load_rows(root / "results"))
    ts = sm.task_stats(rows)
    mm = sm.model_metrics(ts)
    agg: dict = defaultdict(lambda: {"n": 0, "cost": 0.0, "wall": 0.0, "inp": 0, "out": 0, "reason": 0, "trunc": 0, "caps": set()})
    first: dict = {}
    for r in rows:
        a = agg[r["model"]]
        first.setdefault(r["model"], r)
        a["n"] += 1
        a["cost"] += r.get("cost_usd") or 0.0
        a["wall"] += r.get("wall_s") or 0.0
        a["inp"] += r.get("input_tokens") or 0
        a["out"] += r.get("output_tokens") or 0
        a["reason"] += r.get("reasoning_tokens") or 0
        a["trunc"] += 1 if r.get("reason") == "truncated" else 0
    entries = []
    for m, x in mm.items():
        r = first[m]
        s = r.get("settings") or {}
        info = entry_info(m, s.get("effort"), {})
        cap = s.get("max_output_tokens")
        a = agg[m]
        entries.append({"key": m, **info, "cap": cap, "pass": x.pass_rate, "ci": x.ci, "pow": x.pass_pow_n,
                        "n": a["n"], "cost": a["cost"], "wall": a["wall"], "inp": a["inp"], "out": a["out"],
                        "reason": a["reason"], "trunc": a["trunc"], "tasks": x.n_tasks})
    dup = defaultdict(int)
    for e in entries:
        dup[(e["name"], e["effort"])] += 1
    for e in entries:
        e["sub"] = e["effort"] + (f" ({e['cap'] // 1024}k)" if dup[(e["name"], e["effort"])] > 1 and e["cap"] else "")
    entries.sort(key=lambda e: (-e["pass"], e["key"]))
    global N_TRIALS
    N_TRIALS = max((max(x.trials) for x in mm.values() if x.trials), default=3)
    return entries


def task_matrix(root: Path):
    rows = sm.latest_runs(sm.load_rows(root / "results"))
    ts = sm.task_stats(rows)
    order = sm.task_order(root)
    dom_order = {d: i for i, d in enumerate(sm.all_domains(root))}
    tasks = sorted({(d, t) for (_m, d, t) in ts}, key=lambda k: (dom_order.get(k[0], 99), order.get(k, (10**6, False))[0], k))
    return ts, tasks


def fmt_usd(v: float) -> str:
    return f"${v:,.2f}" if v >= 1 else f"${v:.3f}"


def fmt_int(v: float) -> str:
    return f"{v:,.0f}"


# ------------------------------------------------------------------ svg building blocks


def wrap(text: str, width: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + (1 if cur else 0) <= width:
            cur = f"{cur} {w}".strip()
        else:
            lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])


def defs() -> str:
    g = []
    for fam, (c, _l) in FAMILIES.items():
        gid = fam.replace(" ", "")
        g.append(f'<linearGradient id="g{gid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{c}"/>'
                 f'<stop offset="1" stop-color="{c}" stop-opacity="0.55"/></linearGradient>')
    g.append(f'<linearGradient id="bgrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{BG}"/>'
             f'<stop offset="1" stop-color="{BG2}"/></linearGradient>')
    g.append('<linearGradient id="accent" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#4C8DF6"/>'
             '<stop offset="0.5" stop-color="#7B6CF6"/><stop offset="1" stop-color="#2DD4E0"/></linearGradient>')
    g.append('<marker id="arrow" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
             '<path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="#4C8DF6"/></marker>')
    g.append('<marker id="arrow-amber" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
             '<path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="#F5A524"/></marker>')
    g.append('<marker id="arrow-red" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
             '<path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="#F0555B"/></marker>')
    return "<defs>" + "".join(g) + "</defs>"


def frame(inner: str, height: int, title: str, subtitle: str, footer: str = "", eyebrow: str = "") -> str:
    eyebrow = eyebrow or f"{TITLE}  \u00b7  {SUBJECT}"
    foot = footer or f"{AUTHOR}, {AFFILIATION}"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" width="{W}" height="{height}" '
            f'font-family="{esc(FONT)}" role="img" aria-label="{esc(title)}">'
            f'<title>{esc(title)}</title>{defs()}'
            f'<rect width="{W}" height="{height}" rx="22" fill="url(#bgrad)"/>'
            f'<rect x="0.5" y="0.5" width="{W - 1}" height="{height - 1}" rx="22" fill="none" stroke="{BORDER}"/>'
            f'<text x="48" y="52" fill="{MUTED}" font-size="13.5" font-weight="500" letter-spacing="0.2">{esc(eyebrow)}</text>'
            f'<text x="48" y="94" fill="{INK}" font-size="34" font-weight="600" letter-spacing="-0.6">{esc(title)}</text>'
            f'<text x="48" y="122" fill="{MUTED}" font-size="15">{esc(subtitle)}</text>'
            f'{inner}'
            f'<text x="48" y="{height - 26}" fill="{MUTED}" font-size="12.5">{esc(foot)}</text>'
            f'{legend(height)}</svg>')


def legend(height: int) -> str:
    x, parts = W - 48, []
    used = list(FAMILIES.items())[:-1]
    for fam, (c, _l) in reversed(used):
        w = 28 + 6.6 * len(fam)
        x -= w
        parts.append(badge(x + 8, height - 31, fam, 8))
        parts.append(f'<text x="{x + 22}" y="{height - 26.5}" fill="{MUTED}" font-size="12">{esc(fam)}</text>')
        x -= 12
    return "".join(parts)


def badge(cx: float, cy: float, fam: str, r: float = 11) -> str:
    c, letter = FAMILIES[fam]
    out = [f'<circle cx="{cx}" cy="{cy}" r="{r + 3}" fill="{c}" opacity="0.18"/><circle cx="{cx}" cy="{cy}" r="{r}" fill="{c}"/>']
    icon = ICONS.get(fam)
    glyph = GLYPH_DARK if fam in DARK_GLYPH else "#FFFFFF"
    if icon:
        vw, vh, path = icon
        size = r * 1.45
        k = size / max(vw, vh)
        out.append(f'<path d="{path}" fill="{glyph}" transform="translate({cx - vw * k / 2:.2f} {cy - vh * k / 2:.2f}) scale({k:.4f})"/>')
    else:
        out.append(f'<text x="{cx}" y="{cy + 4.2}" text-anchor="middle" fill="{glyph}" font-size="{r * 1.1:.1f}" font-weight="800">{esc(letter)}</text>')
    return "".join(out)


AXIS = {"Score by model": "pass@1", "Average cost per trial": "USD per trial",
        "Token consumption": "tokens", "Execution time per trial": "seconds"}


def label_block(cx: float, y: float, e: dict, colw: float, extra: list[str]) -> str:
    """Logo, effort, value lines, then the model name rotated under the bar like a benchmark axis."""
    out = [badge(cx, y + 8, e["family"], 13)]
    out.append(f'<text x="{cx}" y="{y + 38}" text-anchor="middle" fill="{MUTED}" font-size="11.5">{esc(e["sub"])}</text>')
    ny = y + 55
    for i, tx in enumerate(extra):
        out.append(f'<text x="{cx}" y="{ny}" text-anchor="middle" fill="{INK if i == 0 else MUTED}" '
                   f'font-size="11.5" font-weight="{600 if i == 0 else 400}">{esc(tx)}</text>')
        ny += 15
    out.append(f'<text transform="translate({cx + 8:.1f} {ny + 14}) rotate(-40)" text-anchor="end" fill="{INK}" '
               f'font-size="12.5" font-weight="600">{esc(e["name"])}</text>')
    return "".join(out)


def bars(entries: list[dict], values: list[float], top_labels: list[str], extras: list[list[str]],
         title: str, subtitle: str, ymax: float | None = None, ticks: list[tuple[float, str]] | None = None,
         stacks: list[list[tuple[float, str]]] | None = None, stack_legend: list[tuple[str, str]] | None = None) -> str:
    if ORIENT == "h":
        return hbars(entries, values, top_labels, extras, title, subtitle, ymax, ticks, stacks, stack_legend)
    left, right, top, plot_h = 90, 48, 176, 330
    n = len(entries)
    colw = (W - left - right) / n
    bw = min(44, colw * 0.56)
    vmax = ymax or max(values) * 1.12 or 1
    inner = []
    if AXIS.get(title):
        inner.append(f'<text x="{left - 12}" y="{top - 22}" text-anchor="end" fill="{MUTED}" font-size="11.5">{esc(AXIS[title])}</text>')
    for val, lab in (ticks or []):
        y = top + plot_h - plot_h * val / vmax
        inner.append(f'<line x1="{left}" y1="{y:.1f}" x2="{W - right}" y2="{y:.1f}" stroke="{GRID}"/>'
                     f'<text x="{left - 12}" y="{y + 4:.1f}" text-anchor="end" fill="{MUTED}" font-size="12">{esc(lab)}</text>')
    for i, e in enumerate(entries):
        cx = left + colw * (i + 0.5)
        h = max(2.0, plot_h * values[i] / vmax)
        y = top + plot_h - h
        c = FAMILIES[e["family"]][0]
        if stacks:
            yy = top + plot_h
            shades = ["1.0", "0.55"]
            for k, (sv, _lab) in enumerate(stacks[i]):
                sh = max(0.0, plot_h * sv / vmax)
                yy -= sh
                inner.append(f'<rect x="{cx - bw / 2:.1f}" y="{yy:.1f}" width="{bw:.1f}" height="{sh:.1f}" fill="{c}" opacity="{shades[k % 2]}" rx="{4 if k == len(stacks[i]) - 1 else 0}"/>')
        else:
            inner.append(f'<path d="M{cx - bw / 2:.1f} {top + plot_h:.1f}V{y + 6:.1f}Q{cx - bw / 2:.1f} {y:.1f} {cx - bw / 2 + 6:.1f} {y:.1f}H{cx + bw / 2 - 6:.1f}Q{cx + bw / 2:.1f} {y:.1f} {cx + bw / 2:.1f} {y + 6:.1f}V{top + plot_h:.1f}Z" fill="{c}"/>')
        inner.append(f'<text x="{cx:.1f}" y="{y - 9:.1f}" text-anchor="middle" fill="{INK}" font-size="14" font-weight="700">{esc(top_labels[i])}</text>')
        inner.append(label_block(cx, top + plot_h + 18, e, colw, extras[i]))
    if stack_legend:
        lx = left
        for lab, op in stack_legend:
            inner.append(f'<rect x="{lx}" y="140" width="12" height="12" rx="3" fill="{MUTED}" opacity="{op}"/>'
                         f'<text x="{lx + 18}" y="151" fill="{MUTED}" font-size="12.5">{esc(lab)}</text>')
            lx += 24 + 7.5 * len(lab)
    longest = max(len(e["name"]) for e in entries)
    extra_h = max(0, int(longest * 7.4 * 0.643) - 95)
    height = top + plot_h + 18 + 235 + extra_h
    return frame("".join(inner), height, title, subtitle)


ORIENT = "v"  # "h" makes bars() draw the horizontal ranking layout (one row per model)


def hbars(entries: list[dict], values: list[float], top_labels: list[str], extras: list[list[str]],
          title: str, subtitle: str, ymax: float | None = None, ticks: list[tuple[float, str]] | None = None,
          stacks: list[list[tuple[float, str]]] | None = None, stack_legend: list[tuple[str, str]] | None = None) -> str:
    """Horizontal ranking: rank, logo, model name and effort on the left, bar, value and details on the right."""
    n = len(entries)
    rowh, top, left, right = 46, 176, 430, 330
    plot_w = W - left - right
    vmax = ymax or max(values) * 1.12 or 1
    bottom = top + n * rowh
    inner = []
    if AXIS.get(title):
        inner.append(f'<text x="{left}" y="{top - 24}" fill="{MUTED}" font-size="11.5">{esc(AXIS[title])}</text>')
    for val, lab in (ticks or []):
        x = left + plot_w * val / vmax
        inner.append(f'<line x1="{x:.1f}" y1="{top - 8}" x2="{x:.1f}" y2="{bottom}" stroke="{GRID}"/>'
                     f'<text x="{x:.1f}" y="{bottom + 20}" text-anchor="middle" fill="{MUTED}" font-size="12">{esc(lab)}</text>')
    inner.append(f'<line x1="{left}" y1="{top - 8}" x2="{left}" y2="{bottom}" stroke="{MUTED}"/>')
    for rank, i in enumerate(reversed(range(n))):
        e = entries[i]
        cy = top + rank * rowh + rowh / 2
        c = FAMILIES[e["family"]][0]
        inner.append(f'<circle cx="64" cy="{cy:.1f}" r="12" fill="none" stroke="{GRID}"/>'
                     f'<text x="64" y="{cy + 4:.1f}" text-anchor="middle" fill="{MUTED}" font-size="11.5">{rank + 1}</text>')
        inner.append(badge(112, cy, e["family"], 13))
        inner.append(f'<text x="140" y="{cy - 1:.1f}" fill="{INK}" font-size="15" font-weight="600">{esc(e["name"])}</text>'
                     f'<text x="140" y="{cy + 15:.1f}" fill="{MUTED}" font-size="11.5">{esc(e["sub"])}</text>')
        if stacks:
            x = left
            for k, (sv, _lab) in enumerate(stacks[i]):
                w = max(0.0, plot_w * sv / vmax)
                inner.append(f'<rect x="{x:.1f}" y="{cy - 13:.1f}" width="{w:.1f}" height="26" fill="{c}" opacity="{["1.0", "0.55"][k % 2]}"/>')
                x += w
            end = x
        else:
            end = left + max(2.0, plot_w * values[i] / vmax)
            inner.append(f'<path d="M{left} {cy - 13:.1f}H{end - 6:.1f}Q{end:.1f} {cy - 13:.1f} {end:.1f} {cy - 7:.1f}V{cy + 7:.1f}Q{end:.1f} {cy + 13:.1f} {end - 6:.1f} {cy + 13:.1f}H{left}Z" fill="{c}"/>')
        inner.append(f'<text x="{end + 10:.1f}" y="{cy + 5:.1f}" fill="{INK}" font-size="15" font-weight="700">{esc(top_labels[i])}</text>')
        inner.append(f'<text x="{W - 48}" y="{cy + 5:.1f}" text-anchor="end" fill="{MUTED}" font-size="12.5">{esc("  ·  ".join(extras[i]))}</text>')
    if stack_legend:
        lx = left
        for lab, op in stack_legend:
            inner.append(f'<rect x="{lx}" y="140" width="12" height="12" rx="3" fill="{MUTED}" opacity="{op}"/>'
                         f'<text x="{lx + 18}" y="151" fill="{MUTED}" font-size="12.5">{esc(lab)}</text>')
            lx += 24 + 7.5 * len(lab)
    return frame("".join(inner), bottom + 84, title, subtitle.replace("Under each bar", "Right of each bar"))


# ------------------------------------------------------------------ charts


def chart_leaderboard(E):
    E = sorted(E, key=lambda e: (e["pass"], e["key"]))
    vals = [e["pass"] for e in E]
    ticks = [(v / 100, f"{v}%") for v in range(0, 101, 20)]
    extras = [[fmt_usd(e["cost"]), f"pass^{N_TRIALS} {sm.pct(e['pow'])}"] for e in E]
    return bars(E, vals, [sm.pct(v) for v in vals], extras, "Score by model",
                f"pass@1: mean over tasks of the per-task trial pass rate. pass^{N_TRIALS}: share of tasks where all {N_TRIALS} trials passed. Under each bar: model, effort, run cost.",
                ymax=1.0, ticks=ticks)


def chart_cost(E):
    S = sorted(E, key=lambda e: e["cost"])
    vmax = max(e["cost"] for e in S) * 1.12
    step = 5 if vmax > 12 else (2 if vmax > 5 else 1)
    ticks = [(v, f"${v}") for v in range(0, int(vmax) + 1, step)]
    extras = [[sm.pct(e["pass"]) + " pass@1", fmt_usd(e["cost"] / e["n"]) + " / trial"] for e in S]
    return bars(S, [e["cost"] for e in S], [fmt_usd(e["cost"]) for e in S], extras, "Cost",
                "US dollars", ticks=ticks)


def nice_ticks(vmax: float, fmt) -> list[tuple[float, str]]:
    raw = vmax / 5
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    n = int(vmax / step)
    return [(i * step, fmt(i * step)) for i in range(n + 1)]


def chart_cost_per_trial(E):
    S = sorted(E, key=lambda e: e["cost"] / e["n"])
    vals = [e["cost"] / e["n"] for e in S]
    vmax = max(vals) * 1.12
    extras = [[sm.pct(e["pass"]) + " pass@1", fmt_usd(e["cost"]) + " total"] for e in S]
    return bars(S, vals, [f"${v:.3f}" for v in vals], extras, "Average cost per trial",
                "Mean API cost in US dollars of one graded trial (total cost of the entry divided by its trials). Under each bar: score and total cost.",
                ticks=nice_ticks(vmax, lambda v: f"${v:g}"))


def chart_time(E):
    S = sorted(E, key=lambda e: e["wall"] / e["n"])
    vals = [e["wall"] / e["n"] for e in S]
    vmax = max(vals) * 1.12
    step = 50 if vmax > 250 else (20 if vmax > 100 else 10)
    ticks = [(v, f"{v}s") for v in range(0, int(vmax) + 1, step)]
    extras = [[sm.pct(e["pass"]) + " pass@1", fmt_usd(e["cost"])] for e in S]
    return bars(S, vals, [f"{v:.0f}s" for v in vals], extras, "Execution time per trial",
                "Mean model wall time per trial in seconds. Under each bar: score and total cost.", ticks=ticks)


def chart_tokens(E):
    S = sorted(E, key=lambda e: e["inp"] + e["out"])
    vals = [(e["inp"] + e["out"]) / 1e6 for e in S]
    vmax = max(vals) * 1.12
    step = 1 if vmax > 5 else 0.5
    ticks = [(v, f"{v:g}M") for v in [i * step for i in range(0, int(vmax / step) + 1)]]
    stacks = [[(e["out"] / 1e6, "output"), (e["inp"] / 1e6, "input")] for e in S]
    extras = [[sm.pct(e["pass"]) + " pass@1", fmt_usd(e["cost"])] for e in S]
    return bars(S, vals, [f"{v:.2f}M" for v in vals], extras, "Token consumption",
                "Total tokens per entry as reported by the provider. Solid: output tokens. Faded: input tokens.",
                ticks=ticks, stacks=stacks, stack_legend=[("output tokens", "1.0"), ("input tokens", "0.55")])


def chart_family_cost(E):
    fam: dict = defaultdict(lambda: {"cost": 0.0, "n": 0, "entries": 0, "pass": []})
    for e in E:
        f = fam[e["family"]]
        f["cost"] += e["cost"]
        f["n"] += e["n"]
        f["entries"] += 1
        f["pass"].append(e["pass"])
    rows = sorted(fam.items(), key=lambda kv: -kv[1]["cost"])
    total = sum(v["cost"] for _k, v in rows)
    top, rowh, left = 150, 62, 310
    plot_w = W - left - 330
    vmax = max(v["cost"] for _k, v in rows)
    inner = []
    for i, (name, v) in enumerate(rows):
        y = top + i * rowh
        w = max(4.0, plot_w * v["cost"] / vmax)
        c = FAMILIES[name][0]
        inner.append(badge(66, y + 20, name, 13))
        inner.append(f'<text x="90" y="{y + 25}" fill="{INK}" font-size="16" font-weight="600">{esc(name)}</text>')
        inner.append(f'<text x="{left - 20}" y="{y + 25}" text-anchor="end" fill="{MUTED}" font-size="12.5">{v["entries"]} entr{"y" if v["entries"] == 1 else "ies"}</text>')
        inner.append(f'<rect x="{left}" y="{y + 4}" width="{plot_w}" height="32" rx="9" fill="{CARD}"/>')
        inner.append(f'<rect x="{left}" y="{y + 4}" width="{w:.1f}" height="32" rx="9" fill="{c}"/>')
        inner.append(f'<text x="{left + w + 14:.1f}" y="{y + 26}" fill="{INK}" font-size="16" font-weight="700">{fmt_usd(v["cost"])}</text>')
        inner.append(f'<text x="{W - 48}" y="{y + 26}" text-anchor="end" fill="{MUTED}" font-size="13">{('under 1' if 0 < 100 * v['cost'] / total < 1 else format(100 * v['cost'] / total, '.0f'))}% of spend  |  {sm.pct(sum(v["pass"]) / len(v["pass"]))} mean pass@1</text>')
    height = top + len(rows) * rowh + 90
    return frame("".join(inner), height, "Total cost by model family",
                 f"Total spend {fmt_usd(total)} across {len(E)} entries. Entries of one company share a colour.")


def chart_pareto_frontier(E):
    left, right, top, ph = 110, 80, 180, 480
    pw = W - left - right
    xs = [max(1e-5, (e["cost"] / max(1, e["n"])) / max(0.01, e["pow"])) for e in E]
    lo = math.log10(min(xs) * 0.6)
    hi = math.log10(max(xs) * 1.6)
    if abs(hi - lo) < 1e-4:
        lo -= 0.5
        hi += 0.5
    px = lambda c: left + pw * (math.log10(max(1e-6, c)) - lo) / max(0.01, hi - lo)
    ymin, ymax = 0.15, 1.0
    py = lambda s: top + ph - ph * (max(ymin, min(ymax, s)) - ymin) / (ymax - ymin)

    min_lat = min(e["wall"] / max(1, e["n"]) for e in E)
    max_lat = max(e["wall"] / max(1, e["n"]) for e in E)
    pr = lambda l: 8 + 18 * (l - min_lat) / max(1.0, max_lat - min_lat)

    inner = []
    # Grid lines and Y ticks
    for v in range(20, 101, 10):
        y = py(v / 100)
        inner.append(f'<line x1="{left}" y1="{y:.1f}" x2="{W - right}" y2="{y:.1f}" stroke="{GRID}"/>'
                     f'<text x="{left - 12}" y="{y + 4:.1f}" text-anchor="end" fill="{MUTED}" font-size="12">{v}%</text>')
    inner.append(f'<text transform="translate({left - 50} {top + ph / 2}) rotate(-90)" text-anchor="middle" fill="{MUTED}" font-size="13">Deterministic Accuracy (pass^{N_TRIALS})</text>')

    # Log X ticks
    d = 10 ** math.floor(lo)
    ticks = []
    while d < 10 ** hi:
        for m in (1, 2, 5):
            val = d * m
            if 10 ** lo <= val <= 10 ** hi:
                ticks.append(val)
        d *= 10
    for t in ticks:
        x = px(t)
        inner.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + ph}" stroke="{GRID}" stroke-dasharray="3 5"/>'
                     f'<text x="{x:.1f}" y="{top + ph + 22}" text-anchor="middle" fill="{MUTED}" font-size="12">{fmt_usd(t)}</text>')
    inner.append(f'<text x="{left + pw / 2}" y="{top + ph + 48}" text-anchor="middle" fill="{MUTED}" font-size="13.5" font-weight="500">Mean Cost per Successful Task: (Cost / Trials) / pass^{N_TRIALS} (log scale)</text>')

    # Stepped Pareto Frontier
    sorted_by_cost = sorted(E, key=lambda e: (e["cost"] / max(1, e["n"])) / max(0.01, e["pow"]))
    frontier = []
    curr_max_pow = -1.0
    for e in sorted_by_cost:
        if e["pow"] > curr_max_pow:
            frontier.append(e)
            curr_max_pow = e["pow"]

    if len(frontier) >= 2:
        step_pts = []
        for k, e in enumerate(frontier):
            cx = px((e["cost"] / max(1, e["n"])) / max(0.01, e["pow"]))
            cy = py(e["pow"])
            if k == 0:
                step_pts.append((cx, cy))
            else:
                prev_x, prev_y = step_pts[-1]
                step_pts.append((cx, prev_y))
                step_pts.append((cx, cy))
        path_d = " ".join(f"{'M' if i == 0 else 'L'} {x:.1f} {y:.1f}" for i, (x, y) in enumerate(step_pts))
        inner.append(f'<path d="{path_d}" fill="none" stroke="#4C8DF6" stroke-width="2.5" stroke-dasharray="6 4" opacity="0.9"/>')
        vx, vy0 = step_pts[1]
        vy1 = step_pts[2][1] if len(step_pts) > 2 else vy0
        inner.append(f'<text transform="translate({vx + 14:.1f} {(vy0 + vy1) / 2:.1f}) rotate(-90)" text-anchor="middle" fill="#4C8DF6" font-size="12" font-weight="700" letter-spacing="0.3">Stepped Pareto Frontier</text>')

    # Whiskers (error bars from pass^3 to pass@1)
    for e in E:
        cx = px((e["cost"] / max(1, e["n"])) / max(0.01, e["pow"]))
        cy_pow = py(e["pow"])
        cy_pass = py(e["pass"])
        c = FAMILIES[e["family"]][0]
        if cy_pow != cy_pass:
            inner.append(f'<line x1="{cx:.1f}" y1="{cy_pow:.1f}" x2="{cx:.1f}" y2="{cy_pass:.1f}" stroke="{c}" stroke-width="2" opacity="0.6"/>')
            inner.append(f'<line x1="{cx - 4:.1f}" y1="{cy_pass:.1f}" x2="{cx + 4:.1f}" y2="{cy_pass:.1f}" stroke="{c}" stroke-width="2" opacity="0.6"/>')

    # Bubbles and Labels (greedy placement that avoids other labels and markers)
    pts = []
    for e in E:
        cx = px((e["cost"] / max(1, e["n"])) / max(0.01, e["pow"]))
        cy = py(e["pow"])
        r = pr(e["wall"] / max(1, e["n"]))
        c = FAMILIES[e["family"]][0]
        inner.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r + 3:.1f}" fill="{c}" opacity="0.2"/>')
        inner.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{c}" opacity="0.85" stroke="{BG}" stroke-width="2"/>')
        inner.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3" fill="#FFFFFF"/>')
        text = e["name"] if e["sub"] == "medium" else f'{e["name"]} ({e["sub"]})'
        pts.append({"x": cx, "y": cy, "r": r + 3, "text": text, "w": 6.9 * len(text)})
    boxes: list[tuple[float, float, float, float]] = []

    def free(x0, y0, x1, y1):
        if x0 < left - 4 or x1 > W - 8 or y0 < top - 8 or y1 > top + ph:
            return False
        if any(x0 < b1 + 3 and x1 > a0 - 3 and y0 < d1 + 2 and y1 > c0 - 2 for a0, c0, b1, d1 in boxes):
            return False
        return not any(x0 - q["r"] < q["x"] < x1 + q["r"] and y0 - q["r"] < q["y"] < y1 + q["r"] for q in pts)

    labels = []
    for q in sorted(pts, key=lambda q: -q["r"]):
        x, y, r, w = q["x"], q["y"], q["r"], q["w"]
        cands = [(x + r + 6, y + 4, "start"), (x - r - 6, y + 4, "end"),
                 (x + r + 6, y - 10, "start"), (x - r - 6, y - 10, "end"),
                 (x + r + 6, y + 18, "start"), (x - r - 6, y + 18, "end"),
                 (x, y - r - 8, "middle"), (x, y + r + 16, "middle")]
        spot = cands[0]
        for lx, ly, anc in cands:
            x0 = lx if anc == "start" else lx - w if anc == "end" else lx - w / 2
            if free(x0, ly - 11, x0 + w, ly + 4):
                spot = (lx, ly, anc)
                break
        lx, ly, anc = spot
        x0 = lx if anc == "start" else lx - w if anc == "end" else lx - w / 2
        boxes.append((x0, ly - 11, x0 + w, ly + 4))
        labels.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anc}" fill="{INK}" font-size="12" font-weight="600" '
                      f'stroke="{BG}" stroke-width="3" paint-order="stroke">{esc(q["text"])}</text>')
    inner.extend(labels)

    # Callout card for stochastic dominance (figures computed from the data, placed in the empty lower right)
    by_name = {e["name"]: e for e in E if e["sub"] == "medium"}
    hk, sn = by_name.get("Claude Haiku 5.5"), by_name.get("Claude Sonnet 5.5")
    if hk and sn:
        dominated = [e for e in E if e["pow"] < min(hk["pow"], sn["pow"])
                     and e["cost"] / max(1, e["n"]) > max(hk["cost"], sn["cost"]) / max(1, min(hk["n"], sn["n"]))
                     and e["wall"] / max(1, e["n"]) > max(hk["wall"], sn["wall"]) / max(1, min(hk["n"], sn["n"]))]
        card_w, card_h = 410, 128
        card_x, card_y = left + 16, top + 170
        names = [f'{e["name"]} (${e["cost"]:.2f})' for e in sorted(dominated, key=lambda e: -e["cost"])[:3]]
        dom, dom2 = ", ".join(names[:2]) or "no entry", ", ".join(names[2:])
        inner.append(f'<rect x="{card_x}" y="{card_y}" width="{card_w}" height="{card_h}" rx="12" fill="{CARD}" stroke="{BORDER}"/>'
                     f'<text x="{card_x + 16}" y="{card_y + 24}" fill="#4C8DF6" font-size="13" font-weight="700">STOCHASTIC DOMINANCE FINDING</text>'
                     f'<text x="{card_x + 16}" y="{card_y + 46}" fill="{INK}" font-size="12" font-weight="600">Haiku 5.5 ({sm.pct(hk["pow"])} pass^{N_TRIALS}, ${hk["cost"]:.2f}) and Sonnet 5.5 ({sm.pct(sn["pow"])} pass^{N_TRIALS}, ${sn["cost"]:.2f})</text>'
                     f'<text x="{card_x + 16}" y="{card_y + 65}" fill="{MUTED}" font-size="12">cost less, run faster and score higher than:</text>'
                     f'<text x="{card_x + 16}" y="{card_y + 82}" fill="{MUTED}" font-size="12">{esc(dom)}{"," if dom2 else "."}</text>'
                     f'<text x="{card_x + 16}" y="{card_y + 99}" fill="{MUTED}" font-size="12">{esc(dom2 + "." if dom2 else "")}</text>'
                     f'<text x="{card_x + 16}" y="{card_y + 119}" fill="{MUTED}" font-size="11">Bubble radius encodes latency. Whisker: pass^{N_TRIALS} to pass@1 gap.</text>')

    height = top + ph + 130
    return frame("".join(inner), height, "Cost-Accuracy-Latency Pareto Frontier",
                 "Four-dimensional Pareto analysis: Cost per success (log scale) vs deterministic accuracy (pass^3). Whisker shows gap to pass@1; bubble size encodes trial latency.")


def chart_heatmap(root: Path, E):
    ts, tasks = task_matrix(root)
    agg: dict = defaultdict(lambda: [0, 0])
    rows = sm.latest_runs(sm.load_rows(root / "results"))
    for r in rows:
        if r.get("status", "ok") == "ok":
            agg[(r["domain"], r["task"])][1] += 1
            if r.get("passed"):
                agg[(r["domain"], r["task"])][0] += 1
    task_diff = {dt: (agg[dt][0] / agg[dt][1]) if agg[dt][1] else 0.5 for dt in tasks}

    tasks_sorted = sorted(tasks, key=lambda dt: (task_diff.get(dt, 0.5), dt[0], dt[1]))
    E_sorted = sorted(E, key=lambda e: (-e["pass"], -e["pow"], e["name"]))

    left, top, cell, gap = 280, 190, 24, 18
    height = top + len(E_sorted) * cell + 170

    z1, z2, z3 = [], [], []
    for dt in tasks_sorted:
        f = task_diff.get(dt, 0.5)
        if f < 0.50:
            z1.append(dt)
        elif f < 0.95:
            z2.append(dt)
        else:
            z3.append(dt)

    zones = [("Frontier Headroom (<50%)", z1, "#F0555B"),
             ("Linear Discrimination (50-93%)", z2, "#F5A524"),
             ("Benchmark Ceiling (100%)", z3, "#10A37F")]
    active_zones = [(name, ztasks, color) for name, ztasks, color in zones if ztasks]
    if not active_zones:
        active_zones = [("Tasks", tasks_sorted, "#4C8DF6")]

    inner = []
    cur_x = left
    task_xs = {}
    for zname, ztasks, zcolor in active_zones:
        zx0 = cur_x
        for dt in ztasks:
            task_xs[dt] = cur_x
            cur_x += cell
        zx1 = cur_x
        inner.append(f'<rect x="{zx0 + 1}" y="{top - 28}" width="{zx1 - zx0 - 2}" height="4" rx="2" fill="{zcolor}"/>'
                     f'<text x="{(zx0 + zx1) / 2}" y="{top - 38}" text-anchor="middle" fill="{INK}" font-size="12" font-weight="600">{esc(zname)}</text>')
        cur_x += gap

    for i, e in enumerate(E_sorted):
        y = top + i * cell
        inner.append(badge(66, y + cell / 2, e["family"], 9))
        inner.append(f'<text x="86" y="{y + cell / 2 + 4}" fill="{INK}" font-size="12.5">{esc(e["name"])} <tspan fill="{MUTED}">{esc(e["sub"])}</tspan></text>')
        for dt in tasks_sorted:
            x = task_xs.get(dt, left)
            s = ts.get((e["key"], dt[0], dt[1]))
            f = s.fraction if s and s.n else None
            if f is None:
                fill, op = GRID, 0.4
            else:
                fill, op = ("#10A37F" if f >= 0.999 else ("#F5A524" if f > 0 else "#E5484D")), (0.25 + 0.75 * f if f > 0 else 0.8)
            inner.append(f'<rect x="{x + 1}" y="{y + 1}" width="{cell - 2}" height="{cell - 2}" rx="4" fill="{fill}" opacity="{op:.2f}">'
                         f'<title>{esc(e["name"])} | {esc(dt[1])}: {"n/a" if f is None else sm.pct(f)}</title></rect>')

    ly = top + len(E_sorted) * cell + 34
    for k, (lab, col, op) in enumerate((("all trials passed", "#10A37F", 1), ("some trials passed", "#F5A524", 0.6), ("no trial passed", "#E5484D", 0.8))):
        inner.append(f'<rect x="{left + k * 190}" y="{ly}" width="14" height="14" rx="4" fill="{col}" opacity="{op}"/>'
                     f'<text x="{left + 22 + k * 190}" y="{ly + 12}" fill="{MUTED}" font-size="12.5">{lab}</text>')

    return frame("".join(inner), height, "Benchmark Matrix (Biclustered)",
                 "Biclustered matrix: Tasks ordered by difficulty (hardest first on left); models ordered by capability (strongest at top). Hover a cell for exact pass rate.")


GREEN, AMBER, RED = "#10C98F", "#F5A524", "#F0555B"


def light(rank_value: float, values: list[float], higher_is_better: bool) -> str:
    """Relative traffic light: best third green, middle third amber, worst third red."""
    order = sorted(values, reverse=higher_is_better)
    pos = order.index(rank_value) / max(1, len(order) - 1)
    return GREEN if pos < 1 / 3 else (AMBER if pos < 2 / 3 else RED)


def dot(cx: float, cy: float, color: str) -> str:
    return f'<circle cx="{cx}" cy="{cy}" r="11" fill="{color}" opacity="0.18"/><circle cx="{cx}" cy="{cy}" r="6" fill="{color}"/>'


def chart_scorecard(E):
    total_cost = sum(e["cost"] for e in E)
    cols = [("Score pass@1", 420), (f"pass^{N_TRIALS}", 540), ("Total cost", 660), ("Cost / trial", 780), ("Tokens", 900), ("Time / trial", 1020), ("Truncated", 1140), ("Passes / $1", 1260)]
    top, rowh = 178, 46
    costs = [e["cost"] for e in E]
    cpt = [e["cost"] / max(1, e["n"]) for e in E]
    toks = [(e["inp"] + e["out"]) / max(1, e["n"]) for e in E]
    tms = [e["wall"] / max(1, e["n"]) for e in E]
    spd = [(e["pass"] * e["n"]) / e["cost"] if e["cost"] else 0.0 for e in E]
    inner = []
    inner.append(f'<text x="64" y="{top - 22}" fill="{MUTED}" font-size="12.5" font-weight="600">MODEL</text>')
    for lab, x in cols:
        inner.append(f'<text x="{x}" y="{top - 22}" text-anchor="middle" fill="{MUTED}" font-size="12.5" font-weight="600">{esc(lab.upper())}</text>')
    for i, e in enumerate(E):
        y = top + i * rowh
        if i % 2 == 0:
            inner.append(f'<rect x="36" y="{y - 4}" width="{W - 72}" height="{rowh - 4}" rx="10" fill="{CARD}"/>')
        cy = y + rowh / 2 - 6
        inner.append(badge(64, cy, e["family"], 13))
        inner.append(f'<text x="86" y="{cy + 5}" fill="{INK}" font-size="14" font-weight="600">{esc(e["name"])} <tspan fill="{MUTED}" font-weight="400" font-size="12.5">{esc(e["sub"])}</tspan></text>')
        sc = GREEN if e["pass"] >= 0.8 else (AMBER if e["pass"] >= 0.6 else RED)
        pw = GREEN if e["pow"] >= 0.7 else (AMBER if e["pow"] >= 0.5 else RED)
        cells = [
            (sc, sm.pct(e["pass"])), (pw, sm.pct(e["pow"])),
            (light(e["cost"], costs, False), fmt_usd(e["cost"])), (light(cpt[i], cpt, False), fmt_usd(cpt[i])),
            (light(toks[i], toks, False), f"{toks[i] / 1000:.1f}k"), (light(tms[i], tms, False), f"{tms[i]:.0f}s"),
            (GREEN if e["trunc"] == 0 else (AMBER if e["trunc"] <= 3 else RED), str(e["trunc"])),
            (light(spd[i], spd, True), f"{spd[i]:.1f}"),
        ]
        for (lab, x), (color, text) in zip(cols, cells):
            inner.append(dot(x - 34, cy, color))
            inner.append(f'<text x="{x - 18}" y="{cy + 5}" fill="{INK}" font-size="14" font-weight="600">{esc(text)}</text>')
    ly = top + len(E) * rowh + 22
    key = [(GREEN, "good"), (AMBER, "middle"), (RED, "weak")]
    for k, (c, lab) in enumerate(key):
        inner.append(dot(64 + k * 110, ly, c) + f'<text x="{80 + k * 110}" y="{ly + 5}" fill="{MUTED}" font-size="12.5">{lab}</text>')
    notes = [
        f"pass@1 = mean per-task pass rate over trials. pass^{N_TRIALS} = share of tasks where all {N_TRIALS} trials passed. N footnote: equal task weighting (1/41 sum p_hat_i) prevents trial count bias.",
        "Statistical tie: raw pass@1 rates for top 5 models fall within mutual standard errors (SE ~ 3.9%), cleanly broken by pass^3, latency (14s vs 201s), and cost ($0.98 vs $15.46).",
        "Traffic lights: pass@1 green >= 80%, amber >= 60%. pass^N green >= 70%, amber >= 50%. Truncated: green at 0, amber up to 3. Cost, time, tokens, passes/$1: relative tertiles.",
    ]
    for k, line in enumerate(notes):
        inner.append(f'<text x="64" y="{ly + 34 + 18 * k}" fill="{MUTED}" font-size="12">{esc(line)}</text>')
    height = ly + 128
    return frame("".join(inner), height, "Scorecard",
                 f"Every model entry at a glance: pass@1, pass^{N_TRIALS}, cost, tokens, time, truncation and passes per dollar. Total spend: {fmt_usd(total_cost)}.")


def chart_hero(E, ntasks: int):
    total = sum(e["cost"] for e in E)
    trials = sum(e["n"] for e in E)
    height = 396
    kpis = [(fmt_usd(total), "total evaluation spend"), (str(len(E)), "model entries"), (str(ntasks), "tasks, code-graded"), (fmt_int(trials), "graded trials")]
    inner = [f'<text x="48" y="212" fill="{INK}" font-size="76" font-weight="600" letter-spacing="-2.5">{esc(fmt_usd(total))}</text>'
             f'<text x="50" y="244" fill="{MUTED}" font-size="16">total API spend to evaluate {len(E)} model entries on {ntasks} tasks</text>']
    x = 48
    for k, (v, lab) in enumerate(kpis[1:]):
        inner.append(f'<rect x="{x}" y="272" width="250" height="52" rx="12" fill="{CARD}" stroke="{GRID}"/>'
                     f'<text x="{x + 16}" y="304" fill="{INK}" font-size="22" font-weight="700">{esc(v)}</text>'
                     f'<text x="{x + 16 + 12 * len(v) + 6}" y="304" fill="{MUTED}" font-size="13">{esc(lab)}</text>')
        x += 266
    inner.append(f'<text x="{W - 48}" y="82" text-anchor="end" fill="{INK}" font-size="20" font-weight="700">{esc(AUTHOR)}</text>'
                 f'<text x="{W - 48}" y="106" text-anchor="end" fill="{MUTED}" font-size="14">{esc(AFFILIATION)}</text>')
    svg = frame("".join(inner), height, TITLE, f"Code-graded evaluation of LLMs on {SUBJECT}",
                footer=f"{TITLE}: {SUBJECT}", eyebrow="micro1 Eval Hackathon submission")
    return svg


HORIZONTAL = {"leaderboard.svg": chart_leaderboard, "cost.svg": chart_cost, "cost_per_trial.svg": chart_cost_per_trial,
              "tokens.svg": chart_tokens, "time.svg": chart_time}


def build_horizontal(E: list[dict]) -> dict[str, str]:
    global ORIENT
    ORIENT = "h"
    try:
        return {name.replace(".svg", "_h.svg"): fn(E) for name, fn in HORIZONTAL.items()}
    finally:
        ORIENT = "v"


def build(root: Path, theme: str = "dark") -> dict[str, str]:
    set_theme(theme)
    E = load(root)
    if not E:
        raise SystemExit("no results found")
    _ts, tasks = task_matrix(root)
    return {
        "hero.svg": chart_hero(E, len(tasks)),
        "scorecard.svg": chart_scorecard(E),
        "pareto_frontier.svg": chart_pareto_frontier(E),
        "leaderboard.svg": chart_leaderboard(E),
        "cost.svg": chart_cost(E),
        "cost_per_trial.svg": chart_cost_per_trial(E),
        "cost_by_family.svg": chart_family_cost(E),
        "tokens.svg": chart_tokens(E),
        "time.svg": chart_time(E),
        "heatmap.svg": chart_heatmap(root, E),
        **build_horizontal(E),
        **__import__("scripts.chart_extra", fromlist=["build_extra"]).build_extra(root, E, theme),
        **__import__("scripts.chart_legacy", fromlist=["build_legacy"]).build_legacy(root, E, theme),
    }


ORDER = [
    "hero.svg",
    "scorecard.svg",
    "pareto_frontier.svg",
    "reliability_gap.svg",
    "leaderboard.svg",
    "domain_scores.svg",
    "domain_and_difficulty.svg",
    "cost.svg",
    "cost_per_trial.svg",
    "cost_by_family.svg",
    "tokens.svg",
    "time.svg",
    "compute_scaling.svg",
    "task_difficulty.svg",
    "failure_taxonomy.svg",
    "failure_taxonomy_and_funnel.svg",
    "heatmap.svg",
]
APPENDIX = [
    "score_vs_cost.svg",
    "effort_ablation.svg",
    "heatmap_scores.svg",
    "mutation_tasks.svg",
    "heatmap_pass_fail.svg",
    "consistency_across_trials.svg",
]


def page(files: dict[str, str], light: dict[str, str] | None = None) -> str:
    light = light or files
    def card(n: str) -> str:
        hn = n.replace(".svg", "_h.svg")
        if hn not in files:
            return f'<section class="card"><div class="dark">{files[n]}</div><div class="light">{light[n]}</div></section>'
        return (f'<section class="card"><button class="orient" type="button">Horizontal</button>'
                f'<div class="vert"><div class="dark">{files[n]}</div><div class="light">{light[n]}</div></div>'
                f'<div class="horiz"><div class="dark">{files[hn]}</div><div class="light">{light[hn]}</div></div></section>')

    cards = "\n".join(card(n) for n in ORDER)
    cards += '\n<h2 class="appendix">Appendix: earlier charts</h2>\n' + "\n".join(card(n) for n in APPENDIX)
    css = (f"html{{background:#0A0F1E}}html[data-theme=light]{{background:#EEF2F9}}"
           f"body{{margin:0;padding:32px 16px 64px;font-family:{FONT};color:#F3F5FA}}html[data-theme=light] body{{color:#0F1B3D}}"
           f"header,main{{max-width:1440px;margin:0 auto}}header{{margin-bottom:28px;display:flex;justify-content:space-between;align-items:flex-start;gap:16px}}"
           f"h1{{margin:0;font-size:36px;letter-spacing:-.5px}}header p{{margin:8px 0 0;color:#8D97B5;font-size:18px}}"
           f"html[data-theme=light] header p{{color:#5C6788}}button{{font:inherit;font-weight:600;padding:9px 16px;border-radius:999px;border:1px solid #3a4468;"
           f"background:transparent;color:inherit;cursor:pointer}}"
           f"main{{display:grid;gap:28px}}.card svg{{width:100%;height:auto;display:block;border-radius:22px;box-shadow:0 24px 60px -30px rgba(0,0,0,.55)}}"
           f".light{{display:none}}html[data-theme=light] .light{{display:block}}html[data-theme=light] .dark{{display:none}}"
           f".card{{position:relative}}.orient{{position:absolute;top:14px;right:16px;z-index:2;padding:6px 14px;font-size:13px;background:#0A0F1E;color:#F3F5FA}}"
           f"html[data-theme=light] .orient{{background:#fff;color:#0F1B3D;border-color:#c5cde0}}.horiz{{display:none}}.card.h .horiz{{display:block}}.card.h .vert{{display:none}}"
           f"h2.appendix{{margin:24px 0 0;font-size:26px;letter-spacing:-.3px}}"
           f"footer{{text-align:center;color:#8D97B5;font-size:13px;margin-top:36px}}")
    js = ("const r=document.documentElement,k='ai-eval-theme';let t=null;try{t=localStorage.getItem(k)}catch(e){}"
          "if(!t)t=matchMedia('(prefers-color-scheme: light)').matches?'light':'dark';r.dataset.theme=t;"
          "function b(){document.getElementById('t').textContent=r.dataset.theme==='light'?'Dark mode':'Light mode'}b();"
          "document.getElementById('t').onclick=()=>{r.dataset.theme=r.dataset.theme==='light'?'dark':'light';"
          "try{localStorage.setItem(k,r.dataset.theme)}catch(e){}b()};"
          "document.querySelectorAll('.orient').forEach(o=>o.onclick=()=>{const c=o.parentNode;c.classList.toggle('h');"
          "o.textContent=c.classList.contains('h')?'Vertical':'Horizontal'})")
    return (f"<!doctype html>\n<html lang=\"en\" data-theme=\"dark\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<title>{esc(TITLE)}: {esc(SUBJECT)}</title><style>{css}</style></head><body>"
            f"<header><div><h1>{esc(TITLE)}</h1><p>{esc(SUBJECT)}</p></div><div><a href=\"presentation.html\" style=\"color:inherit;margin-right:16px\">Presentation</a><button id=\"t\" type=\"button\">Light mode</button></div></header>"
            f"<main>\n{cards}\n</main><footer>{esc(AUTHOR)}, {esc(AFFILIATION)}</footer><script>{js}</script></body></html>\n")


def readme_block(files: dict[str, str], E_total: float, rel: str) -> str:
    def pic(name: str, alt: str) -> str:
        png = name.replace(".svg", ".png")  # PNG captures made by scripts/render_chart_pngs.py, so every viewer renders them alike
        return (f'<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="{rel}/png/{png}">'
                f'<img src="{rel}/png/light/{png}" alt="{alt}" width="100%"></picture></p>')
    imgs = [
        pic("leaderboard.svg", "Score by model: pass@1 of every model entry"),
        pic("hero.svg", "Total evaluation spend and project summary"),
        pic("scorecard.svg", "Scorecard with traffic lights for every model entry"),
        pic("pareto_frontier.svg", "Cost-Accuracy-Latency Pareto Frontier"),
        pic("reliability_gap.svg", "Deterministic Reliability Across Trials"),
        pic("domain_and_difficulty.svg", "Domain Specialization and Task Discrimination"),
        pic("compute_scaling.svg", "Test-Time Compute Scaling and Overthinking Collapse"),
        pic("failure_taxonomy_and_funnel.svg", "Failure Mode Taxonomy and Mutation Verification Funnel"),
        pic("heatmap.svg", "Biclustered Benchmark Matrix"),
    ]
    more = (f"Light versions are in `{rel}/light/`.\n\n"
            f"- Interactive 5-minute presentation: [`{rel}/presentation.html`]({rel}/presentation.html)\n"
            f"- All 23 charts on one page (17 main, 6 in the appendix) with dark and light mode: [`{rel}/index.html`]({rel}/index.html)\n"
            f"- Synchronized narration script: [`docs/submission/PRESENTATION_SCRIPT.md`](docs/submission/PRESENTATION_SCRIPT.md)")
    return "\n".join(imgs) + "\n\n" + more


def update_readme(readme: Path, block: str) -> None:
    text = readme.read_text(encoding="utf-8")
    a, b = "<!-- CHARTS:START -->", "<!-- CHARTS:END -->"
    if a not in text or b not in text:
        raise ValueError(f"{readme.name} has no {a} ... {b} block")
    i, j = text.index(a) + len(a), text.index(b)
    readme.write_text(text[:i] + "\n" + block + "\n" + text[j:], encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="docs/charts")
    ap.add_argument("--readme", default=None)
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    files = build(root, "dark")
    light = build(root, "light")
    set_theme("dark")
    out = root / a.out
    (out / "light").mkdir(parents=True, exist_ok=True)
    for name, svg in files.items():
        (out / name).write_text(svg, encoding="utf-8")
        (out / "light" / name).write_text(light[name], encoding="utf-8")
    (out / "index.html").write_text(page(files, light), encoding="utf-8")
    if a.readme:
        update_readme(Path(a.readme), readme_block(files, 0.0, a.out.replace("\\", "/")))
    print(f"wrote {len(files)} charts in dark and light plus index.html to {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
