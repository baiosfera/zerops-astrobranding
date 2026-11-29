#!/usr/bin/env python3
"""
kinetic_engine.py — Sovereign PB19 60fps GPU-Only Motion & Live Preview Engine (v3.0).
PB19 v2.1.0 + Oráculo-First + Astro-Web Compliant:
- Reads real semantic parts from symbol_manifest.json (#symbol-part-1..N), optional chroma_manifest.json, and optional Oráculo astrobranding_*.md (§5 cadence).
- 6 genuinely distinct 60fps GPU-only motion presets with visible continuous living loops (2.6s–3.6s) and immediate Loop ON/OFF replay.
- Preview HTML eliminates duplicate SVG IDs (id="symbol-mark" -> class="k-mark", id="symbol-part-N" -> class="k-part k-part-N") and avoids clip-path on inner SVG <g>.
- Emits 0KB-JS kinetic_motion.css + Astro View Transitions lifecycle snippet + W3C DTCG 2025.10 motion tokens.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import html as html_lib
import json
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


ENGINE_VERSION = "3.0"
BANNED_LAYOUT_PROPS = ("width:", "height:", "margin:", "margin-top:", "margin-left:", "top:", "left:", "transition: all")

PRESET_CHOICES = [
    "editorial_reveal",
    "staggered_precision",
    "orbital_float",
    "magnetic_pulse",
    "counter_assemble",
    "jewel_shimmer",
]


def _prepare_card_svg(svg_text: str, card_id: str) -> str:
    """Gives <svg> a unique id and converts inner symbol-mark/symbol-part-N IDs into classes so preview cards never have duplicate IDs."""
    def _rew(match: re.Match[str]) -> str:
        tag = re.sub(r'\s+(?:id|width|height|preserveAspectRatio)="[^"]*"', "", match.group(0), flags=re.IGNORECASE)
        return tag[:-1] + f' id="svg-{card_id}" width="112" height="112" preserveAspectRatio="xMidYMid meet">'

    out = re.sub(r"<svg\b[^>]*>", _rew, svg_text, count=1, flags=re.IGNORECASE)
    out = re.sub(r'\bid="symbol-mark"', 'class="k-mark"', out)
    out = re.sub(r'\bid="(symbol-part-\d+)"', lambda m: f'class="k-part k-{m.group(1).replace("symbol-", "")}"', out)
    return out


def _extract_oraculo_cadence(brief_path: Optional[Path]) -> Dict[str, Any]:
    """Extracts human-readable §5 kinetic cadence from astrobranding_*.md if present."""
    cadence = {"entrance_ms": 1250, "stagger_entrance_ms": 950, "stagger_delay_ms": 240, "loop_base_ms": 3000, "source": "pb19_deliberate_default"}
    if not brief_path or not brief_path.is_file():
        return cadence
    try:
        txt = brief_path.read_text(encoding="utf-8", errors="replace")
        m_hero = re.search(r"Secuencia hero completa\s*\|\s*\*\*([\d.]+)s\*\*", txt)
        if m_hero:
            ms = int(round(float(m_hero.group(1)) * 1000))
            cadence["entrance_ms"] = max(950, min(1800, ms))
            cadence["source"] = f"oraculo:{brief_path.name}"
        m_rev = re.search(r"Reveal de sección\s*\|\s*\*\*([\d.]+)s\*\*", txt)
        if m_rev:
            ms_r = int(round(float(m_rev.group(1)) * 1000))
            cadence["stagger_entrance_ms"] = max(800, min(1400, int(round(ms_r * 1.4))))
    except (OSError, ValueError) as exc:
        print(f"[kinetic] warning reading {brief_path}: {exc}", file=sys.stderr)
    return cadence


def generate_kinetic(
    symbol_manifest_path: Path,
    output_dir: Path,
    chroma_manifest_path: Optional[Path] = None,
    brief_path: Optional[Path] = None,
    brand: str = "BRAND",
    selected_preset: str = "staggered_precision",
) -> Dict[str, Any]:
    s_data = json.loads(symbol_manifest_path.read_text(encoding="utf-8"))
    brand_upper = (brand or s_data.get("brand") or "BRAND").upper()
    parts = s_data.get("parts") or [{"id": "symbol-part-1", "index": 1}]
    part_ids = [p["id"] for p in parts]
    svg_mono = s_data.get("svg_mono") or ""
    if not svg_mono and s_data.get("assets", {}).get("symbol_mono_svg"):
        svg_mono = Path(s_data["assets"]["symbol_mono_svg"]).read_text(encoding="utf-8")

    cadence = _extract_oraculo_cadence(brief_path)
    ent_ms = cadence["entrance_ms"]
    stag_ent_ms = cadence["stagger_entrance_ms"]
    stag_step_ms = cadence["stagger_delay_ms"]
    loop_ms = cadence["loop_base_ms"]

    dark_bg, dark_prim, dark_acc = "#12100d", "#c97b18", "#e7c89a"
    light_bg, light_prim, light_acc = "#faf7f0", "#8a4f06", "#1e2a38"
    if chroma_manifest_path and chroma_manifest_path.is_file():
        c_data = json.loads(chroma_manifest_path.read_text(encoding="utf-8"))
        dk = c_data.get("themes", {}).get("dark", {})
        lt = c_data.get("themes", {}).get("light", {})
        dark_bg = dk.get("background", {}).get("hex", dark_bg)
        dark_prim = dk.get("primary", {}).get("hex", dark_prim)
        dark_acc = dk.get("accent", {}).get("hex", dark_acc)
        light_bg = lt.get("background", {}).get("hex", light_bg)
        light_prim = lt.get("primary", {}).get("hex", light_prim)
        light_acc = lt.get("accent", {}).get("hex", light_acc)

    def _part_sel(prefix: str, pid: str) -> str:
        kcls = "k-" + pid.replace("symbol-", "")
        return f".{prefix}.is-playing #{pid}, .{prefix}.is-playing .{kcls}"

    def _no_loop_part_sel(prefix: str, pid: str) -> str:
        kcls = "k-" + pid.replace("symbol-", "")
        return f"body.no-loop .{prefix}.is-playing #{pid}, body.no-loop .{prefix}.is-playing .{kcls}"

    def _base_part_sel(prefix: str) -> str:
        items = [f".{prefix} #{pid}, .{prefix} .k-{pid.replace('symbol-', '')}" for pid in part_ids]
        return ", ".join(items)

    stagger_rules = []
    counter_rules = []
    for idx, pid in enumerate(part_ids):
        ent_delay = idx * stag_step_ms
        loop_delay = stag_ent_ms + idx * 450
        sel_stag = _part_sel("kinetic-staggered", pid)
        nl_stag = _no_loop_part_sel("kinetic-staggered", pid)
        stagger_rules.append(
            f"{sel_stag} {{\n"
            f"  animation:\n"
            f"    kineticPartRise {stag_ent_ms}ms cubic-bezier(0.22, 1, 0.36, 1) {ent_delay}ms both,\n"
            f"    kineticPartAlive 2800ms ease-in-out {loop_delay}ms infinite;\n"
            "}\n"
            f"{nl_stag} {{\n"
            f"  animation: kineticPartRise {stag_ent_ms}ms cubic-bezier(0.22, 1, 0.36, 1) {ent_delay}ms both;\n"
            "}"
        )
        sel_ctr = _part_sel("kinetic-counter", pid)
        nl_ctr = _no_loop_part_sel("kinetic-counter", pid)
        ent_kf = "kineticCounterInLeft" if idx % 2 == 0 else "kineticCounterInRight"
        loop_kf = "kineticCounterLoopA" if idx % 2 == 0 else "kineticCounterLoopB"
        counter_rules.append(
            f"{sel_ctr} {{\n"
            f"  animation:\n"
            f"    {ent_kf} 1050ms cubic-bezier(0.22, 1, 0.36, 1) {idx * 140}ms both,\n"
            f"    {loop_kf} 3200ms ease-in-out 1150ms infinite;\n"
            "}\n"
            f"{nl_ctr} {{\n"
            f"  animation: {ent_kf} 1050ms cubic-bezier(0.22, 1, 0.36, 1) {idx * 140}ms both;\n"
            "}"
        )

    motion_css = f"""/* PB19 60fps GPU-Only Motion System — {brand_upper} (v3.0: 6 Presets, Visible Living Loops) */
@keyframes kineticMaskReveal {{
  0% {{ opacity: 0; clip-path: inset(100% 0 0 0); transform: translateY(16px); }}
  100% {{ opacity: 1; clip-path: inset(0 0 0 0); transform: translateY(0); }}
}}
@keyframes kineticBreathLoop {{
  0%, 100% {{ opacity: 1; transform: scale(1); }}
  50% {{ opacity: 0.86; transform: scale(1.06); }}
}}

@keyframes kineticPartRise {{
  0% {{ opacity: 0; transform: translateY(16px) scale(0.92); }}
  100% {{ opacity: 1; transform: translateY(0) scale(1); }}
}}
@keyframes kineticPartAlive {{
  0%, 100% {{ opacity: 1; transform: translateY(0) scale(1); }}
  50% {{ opacity: 0.72; transform: translateY(-4px) scale(1.03); }}
}}

@keyframes kineticOrbitalIn {{
  0% {{ opacity: 0; transform: translateY(14px) scale(0.92); }}
  100% {{ opacity: 1; transform: translateY(0) scale(1); }}
}}
@keyframes kineticOrbitalFloat {{
  0%, 100% {{ transform: translateY(0) rotate(0deg); }}
  25% {{ transform: translateY(-5px) rotate(-2.8deg); }}
  50% {{ transform: translateY(-7px) rotate(0deg); }}
  75% {{ transform: translateY(-4px) rotate(2.8deg); }}
}}

@keyframes kineticMagneticIn {{
  0% {{ opacity: 0; transform: scale(0.84); }}
  100% {{ opacity: 1; transform: scale(1); }}
}}
@keyframes kineticMagneticBeat {{
  0%, 100% {{ transform: scale(1); opacity: 1; }}
  28% {{ transform: scale(1.075); opacity: 0.94; }}
  52% {{ transform: scale(0.985); opacity: 1; }}
  72% {{ transform: scale(1.045); opacity: 0.95; }}
}}
@keyframes kineticHaloPulse {{
  0%, 100% {{ opacity: 0.25; transform: scale(0.85); }}
  50% {{ opacity: 0.75; transform: scale(1.22); }}
}}

@keyframes kineticCounterInLeft {{
  0% {{ opacity: 0; transform: translateX(-14px); }}
  100% {{ opacity: 1; transform: translateX(0); }}
}}
@keyframes kineticCounterInRight {{
  0% {{ opacity: 0; transform: translateX(14px); }}
  100% {{ opacity: 1; transform: translateX(0); }}
}}
@keyframes kineticCounterLoopA {{
  0%, 100% {{ transform: translateX(0); }}
  50% {{ transform: translateX(-3px); }}
}}
@keyframes kineticCounterLoopB {{
  0%, 100% {{ transform: translateX(0); }}
  50% {{ transform: translateX(3px); }}
}}

@keyframes kineticSheenSweep {{
  0% {{ transform: translateX(-130%) skewX(-22deg); opacity: 0; }}
  18% {{ opacity: 0.65; }}
  52% {{ transform: translateX(170%) skewX(-22deg); opacity: 0; }}
  100% {{ transform: translateX(170%) skewX(-22deg); opacity: 0; }}
}}

.mark-wrap {{ position: relative; overflow: hidden; display: inline-flex; align-items: center; justify-content: center; border-radius: 14px; padding: 10px; }}

/* 1. Editorial Reveal + Respiración Viva */
.kinetic-editorial {{ transform-origin: center; }}
.kinetic-editorial.is-playing {{
  animation:
    kineticMaskReveal {ent_ms}ms cubic-bezier(0.22, 1, 0.36, 1) both,
    kineticBreathLoop 3200ms ease-in-out {ent_ms + 80}ms infinite;
}}
body.no-loop .kinetic-editorial.is-playing {{
  animation: kineticMaskReveal {ent_ms}ms cubic-bezier(0.22, 1, 0.36, 1) both;
}}

/* 2. Precisión Escalonada + Pulso Alterno ({', '.join(part_ids)}) */
{_base_part_sel('kinetic-staggered')} {{ transform-box: fill-box; transform-origin: center; }}
{chr(10).join(stagger_rules)}

/* 3. Flotación Orbital + Péndulo Sutil */
.kinetic-orbital.is-playing {{
  animation:
    kineticOrbitalIn 1050ms cubic-bezier(0.22, 1, 0.36, 1) both,
    kineticOrbitalFloat 3600ms ease-in-out 1050ms infinite;
}}
body.no-loop .kinetic-orbital.is-playing {{
  animation: kineticOrbitalIn 1050ms cubic-bezier(0.22, 1, 0.36, 1) both;
}}

/* 4. Pulso Magnético + Halo Radial */
.kinetic-magnetic.is-playing {{
  animation:
    kineticMagneticIn 950ms cubic-bezier(0.22, 1, 0.36, 1) both,
    kineticMagneticBeat 2600ms ease-in-out 950ms infinite;
}}
body.no-loop .kinetic-magnetic.is-playing {{
  animation: kineticMagneticIn 950ms cubic-bezier(0.22, 1, 0.36, 1) both;
}}
.kinetic-magnetic .k-halo {{
  position: absolute; inset: 10px; border-radius: 999px; pointer-events: none;
  border: 2px solid currentColor; opacity: 0;
}}
.kinetic-magnetic.is-playing .k-halo {{
  animation: kineticHaloPulse 2600ms ease-in-out 950ms infinite;
}}
body.no-loop .kinetic-magnetic.is-playing .k-halo {{ animation: none; opacity: 0; }}

/* 5. Ensamble Contrapuesto ({', '.join(part_ids)}) */
{_base_part_sel('kinetic-counter')} {{ transform-box: fill-box; transform-origin: center; }}
{chr(10).join(counter_rules)}

/* 6. Destello Metálico / Joyería */
.kinetic-shimmer.is-playing {{
  animation: kineticMagneticIn 1000ms cubic-bezier(0.22, 1, 0.36, 1) both;
}}
.kinetic-shimmer .k-sheen {{
  position: absolute; inset: 0; pointer-events: none;
  background: linear-gradient(90deg, transparent, rgba(255,255,255,0.42), transparent);
  transform: translateX(-130%) skewX(-22deg); opacity: 0;
}}
.kinetic-shimmer.is-playing .k-sheen {{
  animation: kineticSheenSweep 3000ms ease-in-out 900ms infinite;
}}
body.no-loop .kinetic-shimmer.is-playing .k-sheen {{
  animation: kineticSheenSweep 1500ms ease-in-out 400ms 1;
}}

@media (prefers-reduced-motion: reduce) {{
  .mark-wrap, .mark-wrap *, .mark-wrap::after {{
    animation: none !important;
    transition: none !important;
    opacity: 1 !important;
    clip-path: none !important;
    transform: none !important;
  }}
  .k-halo, .k-sheen {{ display: none !important; }}
}}
"""

    astro_lifecycle_ts = """// Lazy View-Transitions Lifecycle Hook for astro-web (BaseLayout.astro)
let motionObserver: IntersectionObserver | null = null;
const cleanupMotion = () => {
  motionObserver?.disconnect();
  motionObserver = null;
};
const initMotion = () => {
  cleanupMotion();
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const run = window.requestIdleCallback ?? ((cb: () => void) => setTimeout(cb, 80));
  run(() => {
    const targets = document.querySelectorAll('[data-kinetic-preset]');
    if (!targets.length) return;
    motionObserver = new IntersectionObserver((entries) => {
      for (const e of entries) {
        if (e.isIntersecting) {
          e.target.classList.add('is-playing');
          motionObserver?.unobserve(e.target);
        }
      }
    }, { threshold: 0.15 });
    targets.forEach((el) => motionObserver!.observe(el));
  });
};
document.addEventListener('astro:before-swap', cleanupMotion);
document.addEventListener('astro:page-load', initMotion);
"""

    presets = [
        {
            "id": "editorial_reveal",
            "name": "1. Revelado Editorial + Respiración",
            "css_class": "kinetic-editorial",
            "duration_ms": ent_ms,
            "loop_duration_ms": 3200,
            "continuous_loop": True,
            "easing": "cubic-bezier(0.22, 1, 0.36, 1)",
            "targets": ["#symbol-mark"],
            "gpu_properties": ["opacity", "clip-path", "transform"],
            "use_case": "Entrada editorial limpia con respiración viva visible (6% escala).",
        },
        {
            "id": "staggered_precision",
            "name": "2. Trazos Escalonados + Pulso Alterno",
            "css_class": "kinetic-staggered",
            "duration_ms": stag_ent_ms + max(0, len(part_ids) - 1) * stag_step_ms,
            "stagger_ms": stag_step_ms,
            "loop_duration_ms": 2800,
            "continuous_loop": True,
            "easing": "cubic-bezier(0.22, 1, 0.36, 1)",
            "targets": [f"#{pid}" for pid in part_ids],
            "gpu_properties": ["opacity", "transform"],
            "use_case": "Cada trazo entra en secuencia y late en desfase (-4px) sin deformarse.",
        },
        {
            "id": "orbital_float",
            "name": "3. Flotación Orbital + Péndulo Sutil",
            "css_class": "kinetic-orbital",
            "duration_ms": 1050,
            "loop_duration_ms": 3600,
            "continuous_loop": True,
            "easing": "cubic-bezier(0.22, 1, 0.36, 1)",
            "targets": ["#symbol-mark"],
            "gpu_properties": ["opacity", "transform"],
            "use_case": "Levitación continua con oscilación pendular de ±2.8°.",
        },
        {
            "id": "magnetic_pulse",
            "name": "4. Pulso Magnético + Halo Radial",
            "css_class": "kinetic-magnetic",
            "duration_ms": 950,
            "loop_duration_ms": 2600,
            "continuous_loop": True,
            "easing": "cubic-bezier(0.22, 1, 0.36, 1)",
            "targets": ["#symbol-mark"],
            "gpu_properties": ["opacity", "transform"],
            "use_case": "Latido doble focal con anillo radial expansivo para CTAs o insignias.",
        },
        {
            "id": "counter_assemble",
            "name": "5. Ensamble Contrapuesto",
            "css_class": "kinetic-counter",
            "duration_ms": 1050,
            "loop_duration_ms": 3200,
            "continuous_loop": True,
            "easing": "cubic-bezier(0.22, 1, 0.36, 1)",
            "targets": [f"#{pid}" for pid in part_ids],
            "gpu_properties": ["opacity", "transform"],
            "use_case": "Los trazos convergen desde lados opuestos y mantienen tensión arquitectónica.",
        },
        {
            "id": "jewel_shimmer",
            "name": "6. Destello Metálico / Joyería",
            "css_class": "kinetic-shimmer",
            "duration_ms": 1000,
            "loop_duration_ms": 3000,
            "continuous_loop": True,
            "easing": "cubic-bezier(0.22, 1, 0.36, 1)",
            "targets": ["#symbol-mark"],
            "gpu_properties": ["opacity", "transform"],
            "use_case": "Barrido diagonal de brillo especular sobre el monograma.",
        },
    ]

    manifest: Dict[str, Any] = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "engine": f"kinetic_engine.py v{ENGINE_VERSION}",
        "brand": brand_upper,
        "cadence_source": cadence["source"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "selected_animation_id": selected_preset,
        "bound_symbol_parts": part_ids,
        "pb19_compliance": {
            "gpu_composited_only": True,
            "zero_layout_thrashing": True,
            "prefers_reduced_motion_enforced": True,
            "zero_bounce_elastic": True,
            "continuous_subtle_loop": True,
        },
        "dtcg_tokens": {
            "$schema": "https://www.designtokens.org/tr/2025.10/format/",
            "motion": {
                "duration": {
                    "part_stagger": {"$type": "duration", "$value": {"value": stag_step_ms, "unit": "ms"}},
                    "entrance": {"$type": "duration", "$value": {"value": ent_ms, "unit": "ms"}},
                    "living_loop": {"$type": "duration", "$value": {"value": loop_ms, "unit": "ms"}},
                },
                "easing": {
                    "editorial_out": {"$type": "cubicBezier", "$value": [0.22, 1, 0.36, 1]},
                },
            },
        },
        "presets": presets,
        "astro_lifecycle_ts": astro_lifecycle_ts,
        "assets": {
            "kinetic_motion_css": str(output_dir / "kinetic_motion.css"),
            "kinetic_preview_html": str(output_dir / "kinetic_preview.html"),
        },
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "kinetic_motion.css").write_text(motion_css, encoding="utf-8")
    (output_dir / "kinetic_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    preview_html = _render_kinetic_preview_html(
        brand=brand_upper,
        svg_mono=svg_mono,
        motion_css=motion_css,
        presets=presets,
        part_ids=part_ids,
        palette={"dark_bg": dark_bg, "dark_prim": dark_prim, "dark_acc": dark_acc, "light_bg": light_bg, "light_prim": light_prim, "light_acc": light_acc},
    )
    (output_dir / "kinetic_preview.html").write_text(preview_html, encoding="utf-8")
    return manifest


def _render_kinetic_preview_html(
    brand: str,
    svg_mono: str,
    motion_css: str,
    presets: List[Dict[str, Any]],
    part_ids: List[str],
    palette: Dict[str, str],
) -> str:
    brand_esc = html_lib.escape(brand)
    cards = []
    for p in presets:
        svg_inst = _prepare_card_svg(svg_mono, p["id"])
        extra_layer = ""
        if p["id"] == "magnetic_pulse":
            extra_layer = '<span class="k-halo" aria-hidden="true"></span>'
        elif p["id"] == "jewel_shimmer":
            extra_layer = '<span class="k-sheen" aria-hidden="true"></span>'
        cards.append(
            f'<article class="card">'
            f'  <div class="card-head"><h2>{html_lib.escape(p["name"])}</h2><span class="badge">{p["duration_ms"]}ms · Loop {p["loop_duration_ms"]}ms</span></div>'
            f'  <p class="desc">{html_lib.escape(p["use_case"])}</p>'
            f'  <div class="stage">'
            f'    <div class="mark-wrap {p["css_class"]} is-playing" data-kinetic-preset="{p["id"]}">{extra_layer}{svg_inst}</div>'
            f'  </div>'
            f'  <button type="button" class="btn replay-one" data-target="{p["id"]}">Repetir</button>'
            f'</article>'
        )
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>Kinetic v{ENGINE_VERSION} — {brand_esc}</title>
<style>
  :root {{ --stage-bg: {palette['dark_bg']}; --stage-fg: {palette['dark_prim']}; }}
  body.light-mode {{ --stage-bg: {palette['light_bg']}; --stage-fg: {palette['light_prim']}; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: system-ui, -apple-system, sans-serif; background:#0d0f13; color:#f1f5f9; padding:22px; }}
  .wrap {{ max-width:1320px; margin:0 auto; display:flex; flex-direction:column; gap:16px; }}
  .topbar {{ display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; padding-bottom:12px; border-bottom:1px solid #242833; }}
  h1 {{ font-size:20px; }}
  .sub {{ color:#94a3b8; font-size:12px; margin-top:3px; }}
  .controls {{ display:flex; flex-wrap:wrap; gap:8px; }}
  .btn {{ background:#1b1f28; color:#e2e8f0; border:1px solid #323846; border-radius:8px; padding:7px 12px; font-size:12px; font-weight:600; cursor:pointer; }}
  .btn.active {{ background:#e2e8f0; color:#0f172a; border-color:#e2e8f0; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(320px, 1fr)); gap:14px; }}
  .card {{ background:#14171e; border:1px solid #252a36; border-radius:12px; padding:14px; display:flex; flex-direction:column; gap:10px; }}
  .card-head {{ display:flex; justify-content:space-between; align-items:center; gap:8px; }}
  .card-head h2 {{ font-size:14px; }}
  .badge {{ font-size:10px; font-family:ui-monospace, monospace; background:#1e2430; padding:3px 8px; border-radius:999px; color:#cbd5e1; white-space:nowrap; }}
  .desc {{ font-size:12px; color:#94a3b8; line-height:1.4; }}
  .stage {{ background:var(--stage-bg); color:var(--stage-fg); border:1px solid rgba(148,163,184,0.2); border-radius:10px; min-height:165px; display:flex; align-items:center; justify-content:center; }}
  .mark-wrap svg {{ width:112px; height:112px; display:block; }}
  body.reduced-sim .mark-wrap, body.reduced-sim .mark-wrap * {{ animation: none !important; transition: none !important; opacity: 1 !important; transform: none !important; clip-path: none !important; }}
  {motion_css}
</style>
</head>
<body>
<div class="wrap">
  <header class="topbar">
    <div>
      <h1>Kinetic v{ENGINE_VERSION} — {brand_esc}</h1>
      <p class="sub">6 presets 60fps GPU-only sobre trazos reales (<code>{html_lib.escape(', '.join(part_ids))}</code>) · Loop continuo y reduced-motion.</p>
    </div>
    <div class="controls">
      <button type="button" class="btn" id="replayAllBtn">Repetir todos</button>
      <button type="button" class="btn active" id="loopToggleBtn">Loop: ON</button>
      <button type="button" class="btn" id="themeBtn">Claro / Oscuro</button>
      <button type="button" class="btn" id="reduceBtn">Sin movimiento</button>
    </div>
  </header>
  <main class="grid">{"".join(cards)}</main>
</div>
<script>
const replay = (el) => {{
  el.classList.remove('is-playing');
  void el.offsetWidth;
  el.classList.add('is-playing');
}};
const replayAll = () => document.querySelectorAll('[data-kinetic-preset]').forEach(replay);
document.getElementById('replayAllBtn')?.addEventListener('click', replayAll);
const loopBtn = document.getElementById('loopToggleBtn');
loopBtn?.addEventListener('click', () => {{
  const noLoop = document.body.classList.toggle('no-loop');
  loopBtn.classList.toggle('active', !noLoop);
  loopBtn.textContent = noLoop ? 'Loop: OFF' : 'Loop: ON';
  replayAll();
}});
document.querySelectorAll('.replay-one').forEach(btn => btn.addEventListener('click', () => {{
  const el = document.querySelector('[data-kinetic-preset="' + btn.getAttribute('data-target') + '"]');
  if (el) replay(el);
}}));
const tBtn = document.getElementById('themeBtn');
tBtn?.addEventListener('click', () => tBtn.classList.toggle('active', document.body.classList.toggle('light-mode')));
const rBtn = document.getElementById('reduceBtn');
rBtn?.addEventListener('click', () => rBtn.classList.toggle('active', document.body.classList.toggle('reduced-sim')));
</script>
</body>
</html>"""


def run_unit_tests() -> int:
    print(f"Running kinetic_engine v{ENGINE_VERSION} unit + headless Chrome tests...")
    with tempfile.TemporaryDirectory(prefix="kinetic_v3_test_") as tmp:
        tp = Path(tmp)
        sym_p = tp / "symbol_manifest.json"
        sym_p.write_text(json.dumps({
            "brand": "TEST",
            "parts": [{"id": "symbol-part-1", "index": 1}, {"id": "symbol-part-2", "index": 2}],
            "svg_mono": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" fill="currentColor"><g id="symbol-mark"><path id="symbol-part-1" d="M10 10 L40 90 Z"/><path id="symbol-part-2" d="M60 10 L90 90 Z"/></g></svg>',
        }), encoding="utf-8")
        out_dir = tp / "kinetic_out"
        man = generate_kinetic(sym_p, out_dir, brand="TEST")
        assert len(man["presets"]) == 6
        assert man["bound_symbol_parts"] == ["symbol-part-1", "symbol-part-2"]
        assert all(p["duration_ms"] >= 900 and p["continuous_loop"] is True for p in man["presets"])
        css_txt = (out_dir / "kinetic_motion.css").read_text(encoding="utf-8")
        assert "#symbol-part-1" in css_txt and ".k-part-1" in css_txt
        assert "infinite" in css_txt and "prefers-reduced-motion: reduce" in css_txt
        for bad in BANNED_LAYOUT_PROPS:
            assert bad not in css_txt.lower(), f"Layout-thrashing CSS found: {bad}"
        html_txt = (out_dir / "kinetic_preview.html").read_text(encoding="utf-8")
        assert 'id="symbol-mark"' not in html_txt and 'id="symbol-part-1"' not in html_txt, "Preview must have zero duplicate SVG IDs!"
        assert "loopToggleBtn" in html_txt
        if shutil.which("node"):
            for i, sb in enumerate(re.findall(r"<script[^>]*>(.*?)</script>", html_txt, re.S)):
                js_f = tp / f"kin_{i}.js"
                js_f.write_text(sb, encoding="utf-8")
                res = subprocess.run(["node", "--check", str(js_f)], capture_output=True, text=True)
                assert res.returncode == 0, res.stderr

        chrome_bin = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
        if chrome_bin:
            probe_js = """
<script>
window.addEventListener('error', e => { window.__K_ERRS = (window.__K_ERRS || []).concat([String(e.message)]); });
window.addEventListener('DOMContentLoaded', () => {
  setTimeout(() => {
    const errs = window.__K_ERRS || [];
    const cards = Array.from(document.querySelectorAll('[data-kinetic-preset]'));
    const animCounts = cards.map(c => c.getAnimations({ subtree: true }).length);
    const infiniteBefore = cards.map(c => c.getAnimations({ subtree: true }).filter(a => a.effect && a.effect.getComputedTiming().iterations === Infinity).length);
    document.getElementById('loopToggleBtn').click();
    const afterOff = document.body.classList.contains('no-loop');
    const infiniteAfterOff = cards.map(c => c.getAnimations({ subtree: true }).filter(a => a.effect && a.effect.getComputedTiming().iterations === Infinity).length);
    const pre = document.createElement('pre');
    pre.id = '__K_E2E__';
    pre.textContent = JSON.stringify({ errs, cards: cards.length, animCounts, infiniteBefore, afterOff, infiniteAfterOff });
    document.body.appendChild(pre);
  }, 100);
});
</script>
"""
            e2e_f = tp / "e2e_kinetic.html"
            e2e_f.write_text(html_txt.replace("</body>", probe_js + "</body>"), encoding="utf-8")
            dom = subprocess.check_output(
                [chrome_bin, "--headless=new", "--no-sandbox", "--disable-gpu", "--virtual-time-budget=2000", "--dump-dom", f"file://{e2e_f}"],
                stderr=subprocess.PIPE, text=True, timeout=30,
            )
            m_res = re.search(r'<pre id="__K_E2E__">(.*?)</pre>', dom, re.S)
            assert m_res, "Headless Chrome probe missing output"
            e2e = json.loads(html_lib.unescape(m_res.group(1)))
            assert e2e["errs"] == [], f"JS errors in kinetic preview: {e2e['errs']}"
            assert e2e["cards"] == 6 and all(n >= 1 for n in e2e["animCounts"]), f"Stalled animations: {e2e}"
            assert all(n >= 1 for n in e2e["infiniteBefore"]), f"Missing infinite loops when Loop ON: {e2e}"
            assert e2e["afterOff"] is True
            assert all(n == 0 for n in e2e["infiniteAfterOff"]), f"Infinite animations persisted after Loop OFF: {e2e}"
    print(f"✅ KINETIC ENGINE v{ENGINE_VERSION} UNIT + HEADLESS CHROME TESTS PASSED (6 presets, 0 duplicate SVG IDs, live animations + Loop ON/OFF)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Kinetic Engine v{ENGINE_VERSION} — PB19 60fps GPU-Only Motion System")
    parser.add_argument("--symbol", type=Path, default=None, help="Path to symbol_manifest.json")
    parser.add_argument("--chroma", type=Path, default=None, help="Optional chroma_manifest.json")
    parser.add_argument("--brief", type=Path, default=None, help="Optional astrobranding_*.md for Oráculo kinetic cadence")
    parser.add_argument("--brand", default="BRAND")
    parser.add_argument("--preset", default="staggered_precision", choices=PRESET_CHOICES)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()

    if args.test:
        return run_unit_tests()
    if not args.symbol or not args.symbol.is_file():
        print("Error: --symbol symbol_manifest.json is required", file=sys.stderr)
        return 1
    out_dir = (args.output_dir or args.symbol.parent.parent / "kinetic").resolve()
    man = generate_kinetic(args.symbol, out_dir, chroma_manifest_path=args.chroma, brief_path=args.brief, brand=args.brand, selected_preset=args.preset)
    print(f"✅ KINETIC ENGINE v{ENGINE_VERSION} COMPLETED FOR: {man['brand']} (6 presets, parts={man['bound_symbol_parts']}, cadence={man['cadence_source']} -> {out_dir})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
