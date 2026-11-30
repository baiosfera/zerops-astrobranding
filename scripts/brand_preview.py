#!/usr/bin/env python3
"""
brand_preview.py — Unified PB19 Brand Studio & Live Landing Preview Builder (v1.0).
Combines Chroma OKLCH ecosystems, Fontgen variable WOFF2 pairs, Envato vector SVGs,
and Oráculo 8-domain morphology DNA (corner-shape, light/shadow vectors, OKLCH
gradients, layout archetypes, spacing, and kinetics) into a single interactive `preview.html`.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import html as html_lib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

LIB_DIR = Path(__file__).resolve().parent / "lib"
if str(LIB_DIR) not in sys.path:
    sys.path.insert(0, str(LIB_DIR))

from oraculo_morphology import (  # noqa: E402
    compile_design_dna,
    extract_metaphysical_signature,
)


ENGINE_VERSION = "1.0"

SERIF_FAMILIES = {
    "source serif 4", "literata", "eb garamond", "bodoni moda",
    "spectral", "bitter", "brygada 1918", "crimson pro", "lora",
}


def _fallback_on_hex(hex_str: str) -> str:
    h = str(hex_str or "").strip().lstrip("#")
    if len(h) != 6:
        return "#ffffff"
    try:
        r, g, b = int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0
    except ValueError:
        return "#ffffff"
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "#0a0a0a" if lum > 0.42 else "#ffffff"


def _sanitize_svg(svg_content: str, prefix: str, default_fill: str = "", label: str = "") -> str:
    if not svg_content or "<svg" not in svg_content.lower():
        return svg_content
    ids = re.findall(r'\bid="([^"]+)"', svg_content)
    out = svg_content
    for old_id in set(ids):
        new_id = f"{prefix}_{old_id}"
        out = out.replace(f'id="{old_id}"', f'id="{new_id}"')
        out = out.replace(f"url(#{old_id})", f"url(#{new_id})")
        out = out.replace(f'href="#{old_id}"', f'href="#{new_id}"')
    out = re.sub(r'(\bstyle="[^"]*?)\bfill\s*:[^;"]+;?', r"\1", out, flags=re.IGNORECASE)
    out = re.sub(r'\s+fill="(?:#0+|black|currentColor)"', "", out, flags=re.IGNORECASE)

    vb_m = re.search(r'viewBox="([^"]+)"', out, flags=re.IGNORECASE)
    w_attr, h_attr = 320, 72
    if vb_m:
        nums = re.findall(r"[-+]?\d*\.?\d+", vb_m.group(1))
        if len(nums) == 4:
            vb_w, vb_h = float(nums[2]), float(nums[3])
            if vb_w > 0 and vb_h > 0:
                w_attr = max(1, int(round(vb_w)))
                h_attr = max(1, int(round(vb_h)))

    def _rw(m: re.Match[str]) -> str:
        tag = m.group(0)
        tag = re.sub(r'\s+(?:width|height|preserveAspectRatio|fill|aria-hidden)="[^"]*"', "", tag, flags=re.IGNORECASE)
        extra = f' width="{w_attr}" height="{h_attr}" preserveAspectRatio="xMidYMid meet"'
        if default_fill:
            extra += f' fill="{html_lib.escape(default_fill)}"'
        if label:
            extra += f' role="img" aria-label="{html_lib.escape(label)}"'
        return tag[:-1] + extra + ">"

    return re.sub(r"<svg\b[^>]*>", _rw, out, count=1, flags=re.IGNORECASE)


def _extract_chroma_ecosystems(chroma_manifest: Optional[Dict[str, Any]], design_dna: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], str, str]:
    gr = design_dna.get("gradient_dna") or {}
    el = design_dna.get("elevation_and_light") or {}

    def _pack_mode(m: Dict[str, Any], is_dark: bool) -> Dict[str, str]:
        p_hex = (m.get("primary") or {}).get("hex", "#006e73")
        a_hex = (m.get("accent") or m.get("primary") or {}).get("hex", "#e7c89a")
        s_hex = (m.get("secondary") or m.get("text_muted") or {}).get("hex", "#64748b")
        bg_hex = (m.get("background") or {}).get("hex", "#0c1112" if is_dark else "#f5f7f8")
        surf_hex = (m.get("surface") or {}).get("hex", "#141a1c" if is_dark else "#e9eef0")
        elev_hex = (m.get("surface_elevated") or m.get("surface") or {}).get("hex", "#1d2528" if is_dark else "#ffffff")
        txt_hex = (m.get("text_primary") or {}).get("hex", "#edf2f4" if is_dark else "#0e1316")
        body_hex = (m.get("text_body") or m.get("text_primary") or {}).get("hex", txt_hex)
        mut_hex = (m.get("text_muted") or {}).get("hex", "#98a4ab" if is_dark else "#4d5860")
        brd_hex = (m.get("border_subtle") or {}).get("hex", f"{mut_hex}44")
        on_p = (m.get("on_primary") or {}).get("hex") or _fallback_on_hex(p_hex)
        on_a = (m.get("on_accent") or {}).get("hex") or _fallback_on_hex(a_hex)
        ok_h = (m.get("feedback_success") or {}).get("hex", "#45b97c" if is_dark else "#0c6b3b")
        wr_h = (m.get("feedback_warning") or {}).get("hex", "#e2a23b" if is_dark else "#8a5a00")
        er_h = (m.get("feedback_error") or {}).get("hex", "#f27873" if is_dark else "#a32228")
        ms = "dark" if is_dark else "light"
        return {
            "--brand-bg": bg_hex,
            "--brand-surface": surf_hex,
            "--brand-surface-elevated": elev_hex,
            "--brand-border": brd_hex,
            "--brand-text": txt_hex,
            "--brand-text-body": body_hex,
            "--brand-muted": mut_hex,
            "--brand-primary": p_hex,
            "--brand-on-primary": on_p,
            "--brand-accent": a_hex,
            "--brand-on-accent": on_a,
            "--brand-secondary": s_hex,
            "--feedback-success": ok_h,
            "--feedback-warning": wr_h,
            "--feedback-error": er_h,
            "--brand-gradient-hero": gr.get(f"hero_gradient_{ms}", "none"),
            "--brand-gradient-cta": gr.get(f"cta_gradient_{ms}", p_hex),
            "--brand-glow-radial": gr.get(f"glow_radial_{ms}", "none"),
            "--brand-surface-highlight": el.get(f"surface_highlight_{ms}", "none"),
            "--brand-shadow-card": el.get(f"shadow_card_{ms}", "none"),
            "--brand-shadow-cta": el.get(f"shadow_cta_{ms}", "none"),
        }

    if not chroma_manifest or not chroma_manifest.get("ecosystems"):
        fallback_eco = {
            "id": "eco_default",
            "name": "Editorial Mineral (Default)",
            "recommended_mode": "dark",
            "color_strategy": "Committed",
            "audit": {},
            "dark": _pack_mode({"primary": {"hex": "#0f766e"}, "accent": {"hex": "#d97706"}, "background": {"hex": "#0b1012"}, "surface": {"hex": "#131b1e"}, "surface_elevated": {"hex": "#1b2529"}, "text_primary": {"hex": "#eff4f5"}, "text_body": {"hex": "#e2eaec"}, "text_muted": {"hex": "#97a6ab"}}, True),
            "light": _pack_mode({"primary": {"hex": "#0f5b55"}, "accent": {"hex": "#9a4604"}, "background": {"hex": "#f5f8f8"}, "surface": {"hex": "#e8eff0"}, "surface_elevated": {"hex": "#ffffff"}, "text_primary": {"hex": "#0b1214"}, "text_body": {"hex": "#141e21"}, "text_muted": {"hex": "#4a575b"}}, False),
        }
        return [fallback_eco], "eco_default", "dark"

    ecos_out: List[Dict[str, Any]] = []
    for idx, eco in enumerate(chroma_manifest.get("ecosystems", [])):
        eid = eco.get("id") or f"eco_{idx + 1}"
        th = eco.get("themes") or {}
        ecos_out.append({
            "id": eid,
            "name": eco.get("name", eid),
            "recommended_mode": eco.get("recommended_mode", chroma_manifest.get("recommended_mode", "dark")),
            "color_strategy": eco.get("color_strategy", "Committed"),
            "audit": eco.get("audit") or {},
            "dark": _pack_mode(th.get("dark") or {}, True),
            "light": _pack_mode(th.get("light") or {}, False),
        })
    sel_id = chroma_manifest.get("selected_ecosystem_id") or ecos_out[0]["id"]
    sel_eco = next((e for e in ecos_out if e["id"] == sel_id), ecos_out[0])
    rec_mode = str(sel_eco.get("recommended_mode") or chroma_manifest.get("recommended_mode") or "dark").lower()
    if rec_mode not in ("dark", "light"):
        rec_mode = "dark"
    return ecos_out, sel_eco["id"], rec_mode


def _extract_font_ecosystems(font_manifest: Optional[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], str, List[str]]:
    if not font_manifest or not font_manifest.get("candidate_ecosystems"):
        default_fe = [{
            "id": "eco-1",
            "name": "Editorial Serif & Humanist",
            "archetype": "Craft Editorial",
            "rationale": "Sistema tipográfico equilibrado de alta legibilidad.",
            "display_family": "Source Serif 4",
            "body_family": "Hanken Grotesk",
            "accent_family": "Source Serif 4",
            "scale_ratio": 1.333,
            "tracking_em": -0.022,
            "display_weight": 700,
            "envato_display": "",
            "envato_accent": "",
        }]
        links = [
            '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Source+Serif+4:ital,opsz,wght@0,8..60,400..800;1,8..60,400..700&display=swap">',
            '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@400..700&display=swap">',
        ]
        return default_fe, "eco-1", links

    out: List[Dict[str, Any]] = []
    links: List[str] = []
    seen_urls: set[str] = set()

    def _add_link(u: str) -> None:
        if u and u not in seen_urls:
            seen_urls.add(u)
            links.append(f'<link rel="stylesheet" href="{html_lib.escape(u)}">')

    for idx, eco in enumerate(font_manifest.get("candidate_ecosystems", [])):
        eid = eco.get("id") or f"eco-{idx + 1}"
        tokens = eco.get("tokens") or {}
        wp = eco.get("web_pair") or {}
        ui = tokens.get("ui_secondary") or {}
        disp_fam = wp.get("display_family") or str((eco.get("layers") or {}).get("h1", "")).split("(")[0].strip() or ui.get("$value") or "Source Serif 4"
        body_fam = wp.get("body_family") or ui.get("$value") or "Hanken Grotesk"
        acc_fam = wp.get("italic_family") or (tokens.get("accent_brand") or {}).get("$value") or disp_fam
        _add_link(wp.get("display_v2_url", ""))
        _add_link(wp.get("body_v2_url", ""))
        _add_link(wp.get("italic_v2_url", ""))
        _add_link(ui.get("google_fonts_v2_url", ""))
        wb = eco.get("workbench_presets") or {}
        out.append({
            "id": eid,
            "name": eco.get("name", eid),
            "archetype": eco.get("archetype", ""),
            "rationale": eco.get("rationale", ""),
            "display_family": disp_fam,
            "body_family": body_fam,
            "accent_family": acc_fam if acc_fam in SERIF_FAMILIES or "serif" in acc_fam.lower() else disp_fam,
            "scale_ratio": float(eco.get("scale_ratio") or 1.333),
            "tracking_em": float(wb.get("letter_spacing_em") or -0.022),
            "display_weight": int(wb.get("font_weight") or 700),
            "envato_display": (tokens.get("display_primary") or {}).get("$value", ""),
            "envato_accent": (tokens.get("accent_brand") or {}).get("$value", ""),
        })
    sel_id = font_manifest.get("selected_ecosystem_id") or out[0]["id"]
    return out, sel_id, links


def _derive_landing_copy(
    brand: str,
    brandbook: Optional[Dict[str, Any]],
    vertical_data: Optional[Dict[str, Any]],
    design_dna: Dict[str, Any],
) -> Dict[str, Any]:
    bb = brandbook or {}
    vd = vertical_data or {}
    meta = bb.get("metadata") or {}
    arch = bb.get("brand_architecture") or {}
    public_name = str(vd.get("display_name") or meta.get("public_brand_name") or brand or "MARCA").split("—")[0].strip()
    essence = str(arch.get("brand_essence") or "").strip()
    purpose = str(arch.get("purpose") or "").strip()
    mission = str(arch.get("mission") or "").strip()
    um_name = str((vd.get("unique_mechanism") or {}).get("name") or "").strip()

    # Keep Hero Punch Budget crisp: 6-14 words H1, <= 26 words subtitle
    if purpose and len(purpose.split()) <= 24:
        subtitle = purpose
    elif mission and len(mission.split()) <= 24:
        subtitle = mission
    else:
        subtitle = f"Arquitectura visual, tipografía de precisión y sistemas digitales propios diseñados para {public_name} con estándar de producción."

    h1_lead = essence if (essence and 4 <= len(essence.split()) <= 10) else "Diseño con identidad propia,"
    h1_em = "arquitectura viva" if not um_name else um_name
    h1_tail = "y contraste verificado para convertir."

    raw_vals = arch.get("values") or []
    pillars: List[Dict[str, str]] = []
    for v in raw_vals[:3]:
        s = str(v)
        if ":" in s:
            t, d = s.split(":", 1)
            pillars.append({"title": t.strip(), "desc": d.strip()})
        else:
            pillars.append({"title": s[:42].strip(), "desc": s.strip()})
    while len(pillars) < 3:
        defaults = [
            {"title": "Jerarquía y Lectura Sostenida", "desc": "Proporción tipográfica calibrada y contraste AAA para sostener atención sin fatiga visual."},
            {"title": "Profundidad en OKLCH", "desc": "Superficies elevadas por luminancia real, gradientes limpios y sombras direccionales coherentes."},
            {"title": "Geometría de Superficie", "desc": "Radios, esquinas y cadencia espacial derivados de la dirección de arte del proyecto."},
        ]
        pillars.append(defaults[len(pillars)])

    return {
        "brand_display": public_name,
        "h1_lead": h1_lead,
        "h1_em": h1_em,
        "h1_tail": h1_tail,
        "subtitle": subtitle,
        "cta_primary": "Solicitar diagnóstico",
        "cta_secondary": "Explorar sistema",
        "pillars": pillars[:3],
        "quote": f"Cada superficie de {public_name} responde a un sistema verificable: contraste medido, tipografía real y geometría sin plantillas.",
    }


def render_unified_preview_html(
    chroma_manifest: Optional[Dict[str, Any]] = None,
    font_manifest: Optional[Dict[str, Any]] = None,
    envato_items: Optional[List[Dict[str, Any]]] = None,
    brandbook: Optional[Dict[str, Any]] = None,
    vertical_data: Optional[Dict[str, Any]] = None,
    output_dir: Optional[Path] = None,
    previews_dir: Optional[Path] = None,
    title: str = "",
) -> str:
    cm = chroma_manifest or {}
    fm = font_manifest or {}
    brand = str(cm.get("brand") or fm.get("brand") or "BRAND").upper()
    vslug = str(cm.get("vertical_slug") or fm.get("vertical_slug") or brand.lower())
    arch = str(cm.get("vertical_archetype") or fm.get("style_profile") or "editorial_brand")

    design_dna = cm.get("design_dna")
    if not isinstance(design_dna, dict) or not design_dna.get("corner_geometry"):
        sig = extract_metaphysical_signature()
        design_dna = compile_design_dna(sig, vertical_archetype=arch, surface_geometry_override=cm.get("surface_geometry"))

    ecos, sel_eco_id, default_mode = _extract_chroma_ecosystems(cm, design_dna)
    font_ecos, sel_font_id, google_links = _extract_font_ecosystems(fm)

    cg = design_dna.get("corner_geometry") or {}
    el = design_dna.get("elevation_and_light") or {}
    gr = design_dna.get("gradient_dna") or {}
    ly = design_dna.get("layout_and_spacing") or {}
    ki = design_dna.get("kinetic_dna") or {}
    provenance = design_dna.get("provenance") or []

    has_oraculo = bool(design_dna.get("has_oraculo") or cm.get("inputs_used", {}).get("has_oraculo") or fm.get("has_oraculo"))
    mode_badge = "ORÁCULO 8D" if has_oraculo else "ART DIRECTION"
    layout_arch = str(ly.get("layout_archetype") or "asymmetric_editorial_7_5")
    btn_style = str(cg.get("button_style") or "solid_bevel_glow")
    corner_shape = str(cg.get("corner_shape") or "squircle")
    r_card = str(cg.get("radius_card") or "12px")
    r_ctrl = str(cg.get("radius_control") or "8px")
    r_badge = str(cg.get("radius_badge") or "999px")
    hero_cols = str(ly.get("hero_columns") or "7fr 5fr")
    space_sec = str(ly.get("space_section") or "clamp(4rem, 7vw, 6.5rem)")
    card_pad = str(ly.get("card_padding") or "1.5rem")
    cont_max = str(ly.get("container_max") or "78rem")
    prose_meas = str(ly.get("prose_measure") or "66ch")
    mot_hover = str(ki.get("duration_hover") or "0.236s")
    mot_reveal = str(ki.get("duration_reveal") or "0.618s")
    ease_prim = str(ki.get("easing_reveal") or "cubic-bezier(0.16, 1, 0.3, 1)")

    sel_eco_obj = next((e for e in ecos if e["id"] == sel_eco_id), ecos[0])
    sel_font_obj = next((f for f in font_ecos if f["id"] == sel_font_id), font_ecos[0])
    init_vars = sel_eco_obj[default_mode]

    # Build initial CSS root string for active theme
    def _vars_css(vdict: Dict[str, str]) -> str:
        return "".join(f"{k}: {v}; " for k, v in vdict.items())

    disp_gen = "serif" if sel_font_obj["display_family"].strip().lower() in SERIF_FAMILIES else "system-ui, sans-serif"
    acc_gen = "serif" if sel_font_obj["accent_family"].strip().lower() in SERIF_FAMILIES else "system-ui, sans-serif"

    # Relative path prefix for SVG downloads when previews_dir != output_dir
    svg_rel_prefix = ""
    if output_dir and previews_dir:
        try:
            rel = os.path.relpath(previews_dir, output_dir).replace("\\", "/")
            if rel and rel != ".":
                svg_rel_prefix = rel.rstrip("/") + "/"
        except ValueError:
            svg_rel_prefix = ""

    # Prepare Envato SVG items & lockup SVG for Landing header
    env_cards_html: List[str] = []
    eco_filter_ids: List[str] = []
    header_svg_lockup = ""
    for idx, item in enumerate(envato_items or []):
        res_list = item.get("results") or []
        if not res_list:
            continue
        v = res_list[0]
        eid_i = str(item.get("eco_id") or "eco-1")
        if eid_i not in eco_filter_ids:
            eco_filter_ids.append(eid_i)
        svg_raw = v.get("svgContent") or ""
        svg_inline = _sanitize_svg(svg_raw, f"ev_{idx}", default_fill=init_vars["--brand-primary"], label=f"{item.get('title', 'Font')} — {item.get('text', brand)}")
        if not header_svg_lockup and item.get("role_label", "").startswith("Display"):
            header_svg_lockup = _sanitize_svg(svg_raw, "hdr_brand", default_fill=init_vars["--brand-text"], label=brand)
        rel_svg = html_lib.escape(svg_rel_prefix + str(v.get("filename") or ""))
        u_url = html_lib.escape(str(item.get("url") or "#"))
        f_title = html_lib.escape(str(item.get("title") or "Fuente Envato"))
        eco_lbl = html_lib.escape(str(item.get("ecosystem_label") or eid_i))
        role_lbl = html_lib.escape(str(item.get("role_label") or "Display"))
        body_fam = html_lib.escape(str(item.get("body_family") or sel_font_obj["body_family"]))
        uuid = html_lib.escape(str(item.get("itemUuid") or ""))
        var_id = html_lib.escape(str(v.get("variantId") or ""))
        env_cards_html.append(f"""
        <article class="font-card brand-card" data-eco-id="{html_lib.escape(eid_i)}">
          <div class="card-head">
            <div>
              <h3><a href="{u_url}" target="_blank" rel="noopener">{f_title} ↗</a></h3>
              <span class="meta">{eco_lbl} · {role_lbl}</span>
            </div>
            {f'<a href="{rel_svg}" download class="dl-link">SVG ↓</a>' if rel_svg else ''}
          </div>
          <div class="svg-container" data-uuid="{uuid}" data-variant="{var_id}">{svg_inline}</div>
          <p class="body-sample" style="font-family:'{body_fam}', system-ui, sans-serif">
            <strong>{body_fam}:</strong> Sistemas editoriales y comerciales con jerarquía nítida y lectura sostenida.
          </p>
        </article>""")

    eco_tabs_html = f'<button type="button" class="tab-pill active" data-eco-filter="all">Todas ({len(env_cards_html)})</button>'
    for eid_i in eco_filter_ids:
        cnt = sum(1 for it in (envato_items or []) if it.get("results") and str(it.get("eco_id") or "eco-1") == eid_i)
        eco_tabs_html += f'<button type="button" class="tab-pill" data-eco-filter="{html_lib.escape(eid_i)}">{html_lib.escape(eid_i.upper())} ({cnt})</button>'

    # Web Pairs cards (with PB19 depth + "Aplicar en Landing")
    wp_cards_html: List[str] = []
    for fe in font_ecos:
        df = html_lib.escape(fe["display_family"])
        bf = html_lib.escape(fe["body_family"])
        dg = "serif" if fe["display_family"].strip().lower() in SERIF_FAMILIES else "system-ui, sans-serif"
        fid = html_lib.escape(fe["id"])
        wp_cards_html.append(f"""
        <article class="wp-card brand-card" data-font-eco="{fid}">
          <div class="card-top">
            <span class="pill">{fid.upper()} · {html_lib.escape(fe['name'])}</span>
            <span class="metrics">Ratio {fe['scale_ratio']:.3f}</span>
          </div>
          <h3 class="wp-headline" data-orig-text="{html_lib.escape(brand)}" style="font-family:'{df}', {dg}; font-weight:{fe['display_weight']}; letter-spacing:{fe['tracking_em']:.3f}em">{html_lib.escape(brand)}</h3>
          <p class="wp-body" style="font-family:'{bf}', system-ui, sans-serif">Display: <strong>{df}</strong> · Body: <strong>{bf}</strong></p>
          <div class="cta-row">
            <button type="button" class="brand-btn btn-primary apply-font-btn" data-font-eco="{fid}">Aplicar en Landing</button>
          </div>
        </article>""")

    # Chroma Worlds cards (preserving chroma_preview rich depth + "Aplicar en Landing")
    chroma_cards_html: List[str] = []
    for eco in ecos:
        eid = html_lib.escape(eco["id"])
        ename = html_lib.escape(eco["name"])
        rec_m = html_lib.escape(str(eco.get("recommended_mode") or "dark").upper())
        strat = html_lib.escape(str(eco.get("color_strategy") or "Committed"))
        is_sel = eco["id"] == sel_eco_id
        panes = []
        for mk in ("dark", "light"):
            v = eco[mk]
            au = (eco.get("audit") or {}).get(mk) or {}
            wcag_b = au.get("body_to_bg_ratio", "—")
            btn_r = au.get("button_to_bg_ratio", "—")
            lc_b = au.get("body_lc", "—")
            sw_items = [
                ("bg", v["--brand-bg"]), ("surf", v["--brand-surface"]), ("elev", v["--brand-surface-elevated"]),
                ("prim", v["--brand-primary"]), ("acc", v["--brand-accent"]), ("txt", v["--brand-text"]), ("mut", v["--brand-muted"]),
            ]
            sw_html = "".join(
                f'<span class="sw-pill" style="border-color:{v["--brand-border"]}" title="{lbl}: {hx}"><i style="background:{hx}"></i><b>{lbl}</b> {hx}</span>'
                for lbl, hx in sw_items
            )
            panes.append(f"""
            <div class="mode-view" data-mode="{mk}" style="background:{v['--brand-glow-radial']}, {v['--brand-bg']}; color:{v['--brand-text']}; border:1px solid {v['--brand-border']}; border-radius:{r_card}">
              <div class="surface-card brand-card" style="background:{v['--brand-gradient-hero']}; border:1px solid {v['--brand-border']}; border-radius:{r_card}; box-shadow:{v['--brand-shadow-card']}, {v['--brand-surface-highlight']}">
                <div class="card-top">
                  <span class="pill" style="color:{v['--brand-accent']}; border-color:{v['--brand-border']}">{html_lib.escape(vslug)} · {mk.upper()}</span>
                  <span class="metrics" style="color:{v['--brand-muted']}">WCAG {wcag_b}:1 · Btn {btn_r}:1 · Lc {lc_b}</span>
                </div>
                <h4 style="color:{v['--brand-text']}">Dirección de arte con profundidad real</h4>
                <p style="color:{v['--brand-text-body']}">Contraste AAA verificado en OKLCH, jerarquía Z0-Z3 y lectura sostenida.</p>
                <div class="cta-row">
                  <span class="brand-btn btn-primary" style="background:{v['--brand-gradient-cta']}; color:{v['--brand-on-primary']}; border-radius:{r_ctrl}; box-shadow:{v['--brand-shadow-cta']}">Primario</span>
                  <span class="brand-btn btn-accent" style="background:{v['--brand-accent']}; color:{v['--brand-on-accent']}; border-radius:{r_ctrl}">Acento</span>
                  <span class="brand-btn btn-ghost" style="color:{v['--brand-text']}; border:1px solid {v['--brand-border']}; border-radius:{r_ctrl}">Secundario</span>
                </div>
                <div class="z2-strip" style="background:{v['--brand-surface-elevated']}; border:1px solid {v['--brand-border']}; border-radius:{r_ctrl}">
                  <span style="color:{v['--brand-muted']}">Z2 Elevado</span>
                  <span class="fb"><i style="color:{v['--feedback-success']}">●</i> OK <i style="color:{v['--feedback-warning']}">●</i> Aviso <i style="color:{v['--feedback-error']}">●</i> Error</span>
                </div>
              </div>
              <div class="sw-strip">{sw_html}</div>
            </div>""")
        chroma_cards_html.append(f"""
        <article class="eco-card{' selected' if is_sel else ''}" data-eco-id="{eid}">
          <div class="eco-head">
            <div>
              <h3>{ename}</h3>
              <span class="tag">{'ACTIVO · ' if is_sel else ''}Rec: {rec_m} · {strat}</span>
            </div>
            <button type="button" class="ctrl apply-eco-btn" data-eco-id="{eid}">Aplicar en Landing</button>
          </div>
          {''.join(panes)}
        </article>""")

    # Provenance cards for ADN Oráculo tab
    if provenance:
        prov_html = "".join(
            f"""<article class="dna-card brand-card">
              <span class="pill">{html_lib.escape(p['domain'])}</span>
              <h3>{html_lib.escape(p['axis'])}</h3>
              <p class="dna-sig">{html_lib.escape(p['signal'])}</p>
              <code class="dna-eff">{html_lib.escape(p['token_effect'])}</code>
            </article>"""
            for p in provenance
        )
    else:
        prov_html = f"""<article class="dna-card brand-card">
          <span class="pill">Art Direction Studio</span>
          <h3>Geometría de Arquetipo ({html_lib.escape(arch)})</h3>
          <p class="dna-sig">Ruta independiente sin Oráculo: derivada del posicionamiento y arquetipo visual.</p>
          <code class="dna-eff">corner-shape: {html_lib.escape(corner_shape)} · layout: {html_lib.escape(layout_arch)} · botón: {html_lib.escape(btn_style)}</code>
        </article>"""

    copy = _derive_landing_copy(brand, brandbook, vertical_data, design_dna)
    page_title = title or f"Brand Studio PB19 — {copy['brand_display']} ({brand})"
    eco_options = "".join(
        f'<option value="{html_lib.escape(e["id"])}"{" selected" if e["id"] == sel_eco_id else ""}>{html_lib.escape(e["name"])}</option>'
        for e in ecos
    )
    font_options = "".join(
        f'<option value="{html_lib.escape(f["id"])}"{" selected" if f["id"] == sel_font_id else ""}>{html_lib.escape(f["display_family"])} + {html_lib.escape(f["body_family"])}</option>'
        for f in font_ecos
    )

    payload_json = json.dumps({
        "ecos": {e["id"]: e for e in ecos},
        "fontEcos": {f["id"]: f for f in font_ecos},
        "selectedEco": sel_eco_id,
        "selectedFontEco": sel_font_id,
        "defaultMode": default_mode,
        "brand": brand,
        "brandDisplay": copy["brand_display"],
        "designDna": design_dna,
    }, ensure_ascii=False)

    full_html = f"""<!DOCTYPE html>
<html lang="es" data-theme="{html_lib.escape(default_mode)}" data-layout-archetype="{html_lib.escape(layout_arch)}" data-button-style="{html_lib.escape(btn_style)}">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{html_lib.escape(page_title)}</title>
{''.join(google_links)}
<style>
  :root {{
    {_vars_css(init_vars)}
    --brand-radius-card: {r_card};
    --brand-radius-control: {r_ctrl};
    --brand-radius-badge: {r_badge};
    --brand-space-section: {space_sec};
    --brand-card-padding: {card_pad};
    --brand-container-max: {cont_max};
    --brand-prose-measure: {prose_meas};
    --brand-motion-hover: {mot_hover};
    --brand-motion-reveal: {mot_reveal};
    --brand-ease-primary: {ease_prim};
    --font-display: '{html_lib.escape(sel_font_obj["display_family"])}', {disp_gen};
    --font-body: '{html_lib.escape(sel_font_obj["body_family"])}', system-ui, sans-serif;
    --font-accent: '{html_lib.escape(sel_font_obj["accent_family"])}', {acc_gen};
    --display-weight: {sel_font_obj["display_weight"]};
    --display-tracking: {sel_font_obj["tracking_em"]:.3f}em;
    --hero-cols: {hero_cols};
    --preview-h: 64px;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: var(--brand-bg);
    color: var(--brand-text-body);
    font-family: var(--font-body);
    line-height: 1.6;
    -webkit-font-smoothing: antialiased;
  }}
  body.achromatic-sim {{ filter: grayscale(1); }}
  h1, h2, h3, h4 {{ color: var(--brand-text); font-family: var(--font-display); font-weight: var(--display-weight); letter-spacing: var(--display-tracking); line-height: 1.12; text-wrap: balance; }}
  p {{ max-inline-size: var(--brand-prose-measure); }}
  a {{ color: var(--brand-primary); text-underline-offset: 0.22em; }}

  /* Sticky Studio Command Bar */
  .studio-bar {{
    position: sticky; top: 0; z-index: 50;
    background: color-mix(in oklch, var(--brand-bg) 88%, transparent);
    backdrop-filter: blur(12px);
    border-bottom: 1px solid var(--brand-border);
    padding: 10px 20px;
  }}
  .studio-inner {{
    max-width: 1440px; margin: 0 auto;
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px;
  }}
  .studio-id {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
  .studio-title {{ font-family: var(--font-display); font-size: 15px; font-weight: 700; color: var(--brand-text); }}
  .mode-badge {{
    font-size: 10px; font-weight: 700; padding: 3px 8px; border-radius: var(--brand-radius-badge);
    background: color-mix(in oklch, var(--brand-primary) 18%, var(--brand-surface));
    color: var(--brand-text); border: 1px solid var(--brand-border);
  }}
  .studio-controls {{ display: flex; flex-wrap: wrap; gap: 7px; align-items: center; max-width: 100%; }}
  .ctrl, .tab-pill {{
    background: var(--brand-surface); color: var(--brand-text); border: 1px solid var(--brand-border);
    border-radius: var(--brand-radius-control); padding: 6px 11px; font-size: 12px; font-weight: 600;
    cursor: pointer; font-family: var(--font-body); max-width: 100%;
    transition: background-color var(--brand-motion-hover) var(--brand-ease-primary), border-color var(--brand-motion-hover) var(--brand-ease-primary);
  }}
  select.ctrl {{ max-width: min(100%, 340px); text-overflow: ellipsis; }}
  .ctrl:focus-visible, .tab-pill:focus-visible, .brand-btn:focus-visible {{ outline: 2px solid var(--brand-accent); outline-offset: 2px; }}
  .ctrl-input {{ min-width: 165px; cursor: text; }}
  .ctrl.active, .tab-pill.active {{ background: var(--brand-primary); color: var(--brand-on-primary); border-color: var(--brand-primary); }}

  /* View Navigation Tabs */
  .view-nav {{
    max-width: 1440px; margin: 14px auto 0; padding: 0 20px;
    display: flex; flex-wrap: wrap; gap: 8px; align-items: center; justify-content: space-between;
  }}
  .view-tabs {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .view-panel {{ display: none; max-width: 1440px; margin: 0 auto; padding: 18px 20px 44px; }}
  .view-panel.is-active {{ display: block; }}
  html[data-active-view="all"] .view-panel {{ display: block; }}

  /* Shared Button Grammar (6 Oráculo Button Styles) */
  .brand-btn {{
    display: inline-flex; align-items: center; justify-content: center; gap: 8px;
    min-height: 44px; padding: 10px 22px; font-size: 14px; font-weight: 700;
    font-family: var(--font-body); text-decoration: none; cursor: pointer;
    border-radius: var(--brand-radius-control); border: 1px solid transparent;
    transition: transform var(--brand-motion-hover) var(--brand-ease-primary), background-color var(--brand-motion-hover) var(--brand-ease-primary), box-shadow var(--brand-motion-hover) var(--brand-ease-primary);
  }}
  .brand-btn:hover {{ transform: translateY(-1px); }}
  .btn-primary {{ background: var(--brand-gradient-cta); color: var(--brand-on-primary); box-shadow: var(--brand-shadow-cta); }}
  .btn-accent {{ background: var(--brand-accent); color: var(--brand-on-accent); }}
  .btn-ghost {{ background: transparent; color: var(--brand-text); border-color: var(--brand-border); }}
  html[data-button-style="outlined_magnetic"] .btn-primary {{
    background: transparent; color: var(--brand-primary); border: 2px solid var(--brand-primary); box-shadow: none;
  }}
  html[data-button-style="split_frame"] .btn-primary {{
    background: var(--brand-surface-elevated); color: var(--brand-text); border: 1px solid var(--brand-primary);
    box-shadow: 4px 4px 0 var(--brand-primary);
  }}
  html[data-button-style="monolith_slab"] .btn-primary {{
    background: var(--brand-primary); color: var(--brand-on-primary); box-shadow: none; letter-spacing: 0.02em;
  }}

  /* Live Landing Stage & Mobile Frame */
  .landing-stage {{
    background: var(--brand-glow-radial), var(--brand-bg);
    border: 1px solid var(--brand-border);
    border-radius: var(--brand-radius-card);
    overflow: hidden;
    box-shadow: var(--brand-shadow-card);
    margin: 0 auto;
    transition: max-width var(--brand-motion-reveal) var(--brand-ease-primary);
  }}
  .landing-stage.is-mobile {{ max-width: 390px; }}
  .lp-wrap {{ max-width: var(--brand-container-max); margin: 0 auto; padding: 0 24px; }}
  .lp-header {{
    display: flex; justify-content: space-between; align-items: center; gap: 16px;
    padding: 18px 24px; border-bottom: 1px solid var(--brand-border);
    background: color-mix(in oklch, var(--brand-surface) 70%, transparent);
  }}
  .lp-brand {{ display: flex; align-items: center; gap: 10px; font-family: var(--font-display); font-weight: 700; font-size: 18px; color: var(--brand-text); }}
  .lp-brand-svg svg {{ height: 24px; width: auto; max-width: 170px; display: block; }}
  .lp-brand-svg svg, .lp-brand-svg svg * {{ fill: var(--brand-text) !important; }}
  .lp-nav {{ display: flex; gap: 20px; align-items: center; flex-wrap: wrap; }}
  .lp-nav a {{ color: var(--brand-muted); text-decoration: none; font-size: 13px; font-weight: 600; }}
  .lp-nav a:hover {{ color: var(--brand-text); }}
  .landing-stage.is-mobile .lp-nav {{ display: none; }}

  /* Hero Section — Adapts to 6 Oráculo Layout Archetypes */
  .lp-hero {{ padding: var(--brand-space-section) 0; }}
  .lp-hero-grid {{ display: grid; grid-template-columns: var(--hero-cols); gap: 28px; align-items: center; }}
  .lp-hero-grid > *, .asym-grid > *, .method-box > * {{ min-width: 0; }}
  html[data-layout-archetype="monolith_centered_pillar"] .lp-hero-grid {{ grid-template-columns: 1fr; text-align: center; justify-items: center; }}
  html[data-layout-archetype="monolith_centered_pillar"] .lp-hero-copy {{ display: flex; flex-direction: column; align-items: center; }}
  html[data-layout-archetype="gallery_horizontal_flow"] .lp-hero-copy {{ order: 2; }}
  html[data-layout-archetype="gallery_horizontal_flow"] .lp-proof-card {{ order: 1; }}
  .landing-stage.is-mobile .lp-hero-grid {{ grid-template-columns: 1fr; text-align: left; }}
  @media (max-width: 768px) {{
    .lp-nav {{ display: none; }}
    .lp-hero-grid, .asym-grid, .method-box {{ grid-template-columns: 1fr !important; text-align: left; }}
    .lp-wrap {{ padding: 0 16px; }}
    .lp-header {{ padding: 14px 16px; }}
    .kpi-row {{ grid-template-columns: 1fr; }}
    .chroma-grid, .fonts-grid {{ grid-template-columns: 1fr; }}
  }}
  .lp-hero h1 {{ font-size: clamp(2.15rem, 1.5rem + 2.5vw, 3.65rem); margin-bottom: 16px; }}
  .lp-hero h1 em {{ font-family: var(--font-accent); font-style: italic; color: var(--brand-accent); font-weight: 500; }}
  .lp-subtitle {{ font-size: 17px; color: var(--brand-text-body); margin-bottom: 24px; }}
  .cta-row {{ display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }}

  .brand-card {{
    background: var(--brand-gradient-hero);
    border: 1px solid var(--brand-border);
    border-radius: var(--brand-radius-card);
    padding: var(--brand-card-padding);
    box-shadow: var(--brand-shadow-card), var(--brand-surface-highlight);
  }}
  .lp-proof-card {{ display: flex; flex-direction: column; gap: 14px; }}
  .kpi-row {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }}
  .kpi-box {{
    background: var(--brand-surface-elevated); border: 1px solid var(--brand-border);
    border-radius: var(--brand-radius-control); padding: 12px;
  }}
  .kpi-val {{ font-family: var(--font-display); font-size: 20px; font-weight: 700; color: var(--brand-text); font-variant-numeric: tabular-nums; }}
  .kpi-lbl {{ font-size: 11px; color: var(--brand-muted); }}

  /* Anti-Convergence Asymmetric Value Grid */
  .lp-pillars {{ padding: calc(var(--brand-space-section) * 0.7) 0; border-top: 1px solid var(--brand-border); }}
  .lp-pillars h2 {{ font-size: clamp(1.5rem, 1.2rem + 1.2vw, 2.25rem); margin-bottom: 22px; }}
  .asym-grid {{ display: grid; grid-template-columns: 1.35fr 1fr; gap: 18px; }}
  .asym-stack {{ display: flex; flex-direction: column; gap: 18px; }}
  .landing-stage.is-mobile .asym-grid {{ grid-template-columns: 1fr; }}
  .pillar-card h3 {{ font-size: 19px; margin-bottom: 8px; }}
  .pillar-card p {{ font-size: 14px; color: var(--brand-text-body); }}

  /* Method & Interactive UI State Showcase */
  .lp-method {{ padding: calc(var(--brand-space-section) * 0.7) 0; border-top: 1px solid var(--brand-border); }}
  .method-box {{
    background: var(--brand-surface-elevated); border: 1px solid var(--brand-border);
    border-radius: var(--brand-radius-card); padding: var(--brand-card-padding);
    display: grid; grid-template-columns: 1.2fr 1fr; gap: 22px; align-items: center;
  }}
  .landing-stage.is-mobile .method-box {{ grid-template-columns: 1fr; }}
  .pull-quote {{ font-family: var(--font-accent); font-style: italic; font-size: 20px; line-height: 1.4; color: var(--brand-text); }}
  .state-demo {{ display: flex; flex-direction: column; gap: 10px; }}
  .demo-input {{
    width: 100%; min-height: 44px; padding: 10px 14px; border-radius: var(--brand-radius-control);
    border: 1px solid var(--brand-border); background: var(--brand-bg); color: var(--brand-text); font-family: var(--font-body);
  }}

  /* Closing Callout & Footer */
  .lp-cta-band {{
    margin: calc(var(--brand-space-section) * 0.5) 0;
    background: var(--brand-glow-radial), var(--brand-gradient-hero);
    border: 1px solid var(--brand-border); border-radius: var(--brand-radius-card);
    padding: calc(var(--brand-card-padding) * 1.4);
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 18px;
  }}
  .lp-footer {{
    border-top: 1px solid var(--brand-border); padding: 24px;
    background: var(--brand-surface); display: flex; flex-wrap: wrap; justify-content: space-between; gap: 16px; font-size: 13px; color: var(--brand-muted);
  }}

  /* Chroma & Fontgen Grids */
  .chroma-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(380px, 1fr)); gap: 16px; }}
  .eco-card {{ background: var(--brand-surface); border: 1px solid var(--brand-border); border-radius: var(--brand-radius-card); padding: 14px; display: flex; flex-direction: column; gap: 10px; }}
  .eco-card.selected {{ border-color: var(--brand-primary); }}
  .eco-head, .card-head, .card-top {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }}
  .tag, .pill {{ font-size: 10px; font-weight: 700; padding: 3px 9px; border-radius: var(--brand-radius-badge); border: 1px solid var(--brand-border); color: var(--brand-muted); }}
  .metrics {{ font-family: ui-monospace, monospace; font-size: 10px; color: var(--brand-muted); }}
  .mode-view {{ display: none; padding: 14px; flex-direction: column; gap: 12px; }}
  html[data-theme="dark"] .mode-view[data-mode="dark"],
  html[data-theme="light"] .mode-view[data-mode="light"] {{ display: flex; }}
  .surface-card {{ padding: 16px; display: flex; flex-direction: column; gap: 10px; }}
  .z2-strip {{ padding: 8px 12px; display: flex; justify-content: space-between; align-items: center; font-size: 11px; gap: 8px; flex-wrap: wrap; }}
  .fb i {{ font-style: normal; margin-left: 6px; }}
  .sw-strip {{ display: flex; flex-wrap: wrap; gap: 5px; }}
  .sw-pill {{ display: inline-flex; align-items: center; gap: 4px; font-size: 10px; font-family: ui-monospace, monospace; padding: 3px 6px; border-radius: 6px; border: 1px solid; }}
  .sw-pill i {{ width: 10px; height: 10px; border-radius: 3px; display: inline-block; }}

  .wp-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px; margin-bottom: 18px; }}
  .wp-card {{ display: flex; flex-direction: column; gap: 10px; }}
  .wp-headline {{ font-size: 24px; line-height: 1.15; }}
  .fonts-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(390px, 1fr)); gap: 14px; }}
  .font-card {{ display: flex; flex-direction: column; gap: 10px; }}
  .font-card.is-hidden {{ display: none; }}
  .meta {{ font-size: 11px; color: var(--brand-muted); display: block; margin-top: 2px; }}
  .dl-link {{ font-size: 11px; color: var(--brand-muted); border: 1px solid var(--brand-border); border-radius: 6px; padding: 3px 8px; text-decoration: none; }}
  .svg-container {{
    background: var(--brand-glow-radial), var(--brand-bg);
    border: 1px solid var(--brand-border); border-radius: var(--brand-radius-control);
    min-height: 84px; padding: 12px; display: flex; align-items: center; justify-content: center; overflow: hidden;
  }}
  .svg-container svg {{ width: 100%; height: var(--preview-h); max-width: 100%; max-height: var(--preview-h); display: block; }}
  .svg-container svg, .svg-container svg * {{ fill: var(--brand-primary) !important; stroke: none; }}
  .live-img {{ max-width: 100%; max-height: var(--preview-h); width: auto; height: auto; display: block; object-fit: contain; }}

  .dna-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px; margin-bottom: 18px; }}
  .dna-card {{ display: flex; flex-direction: column; gap: 8px; }}
  .dna-sig {{ font-size: 13px; color: var(--brand-text-body); }}
  .dna-eff {{ font-family: ui-monospace, monospace; font-size: 11px; color: var(--brand-accent); background: var(--brand-bg); padding: 8px 10px; border-radius: 6px; border: 1px solid var(--brand-border); }}
  .css-dump {{
    background: var(--brand-surface); border: 1px solid var(--brand-border); border-radius: var(--brand-radius-card);
    padding: 14px; font-family: ui-monospace, monospace; font-size: 12px; overflow-x: auto; white-space: pre-wrap; color: var(--brand-text-body);
  }}

  @supports (corner-shape: round) {{
    .brand-card, .surface-card, .eco-card, .landing-stage {{ corner-shape: {html_lib.escape(corner_shape)}; }}
    .brand-btn, .ctrl, .tab-pill, .demo-input {{ corner-shape: {html_lib.escape(corner_shape)}; }}
  }}
  @media (prefers-reduced-motion: reduce) {{
    *, *::before, *::after {{ transition-duration: 0.01ms !important; animation-duration: 0.01ms !important; }}
  }}
</style>
</head>
<body>
<header class="studio-bar">
  <div class="studio-inner">
    <div class="studio-id">
      <span class="studio-title">{html_lib.escape(copy['brand_display'])}</span>
      <span class="mode-badge">{mode_badge}</span>
      <span class="pill" id="dnaSummaryPill">{html_lib.escape(corner_shape)} · {html_lib.escape(btn_style)} · {html_lib.escape(layout_arch)}</span>
    </div>
    <div class="studio-controls">
      <select id="ecoSelect" class="ctrl" aria-label="Ecosistema de color">{eco_options}</select>
      <select id="fontEcoSelect" class="ctrl" aria-label="Ecosistema tipográfico">{font_options}</select>
      <input id="liveText" class="ctrl ctrl-input" type="text" placeholder="Probar texto..." aria-label="Texto de prueba en vivo" />
      <button id="applyLiveBtn" class="ctrl active" type="button">Probar</button>
      <button id="themeToggleBtn" class="ctrl" type="button">Modo: {default_mode.upper()}</button>
      <button id="viewportToggleBtn" class="ctrl" type="button">Vista: 1440px</button>
      <button id="achromBtn" class="ctrl" type="button">C=0</button>
    </div>
  </div>
</header>

<nav class="view-nav" aria-label="Vistas del estudio de marca">
  <div class="view-tabs">
    <button type="button" class="tab-pill active" data-view-tab="landing">Landing Real</button>
    <button type="button" class="tab-pill" data-view-tab="chroma">Mundos Chroma ({len(ecos)})</button>
    <button type="button" class="tab-pill" data-view-tab="fonts">Tipografía &amp; Envato ({len(env_cards_html)})</button>
    <button type="button" class="tab-pill" data-view-tab="dna">ADN Oráculo &amp; Tokens</button>
    <button type="button" class="tab-pill" data-view-tab="all">Vista Completa</button>
  </div>
</nav>

<section class="view-panel is-active" id="panel-landing" data-panel="landing">
  <div class="landing-stage" id="landingStage">
    <header class="lp-header">
      <div class="lp-brand">
        {f'<span class="lp-brand-svg" id="lpBrandSvg">{header_svg_lockup}</span>' if header_svg_lockup else f'<span id="lpBrandText">{html_lib.escape(copy["brand_display"])}</span>'}
      </div>
      <nav class="lp-nav" aria-label="Navegación de ejemplo">
        <a href="#lp-pillars">Arquitectura</a>
        <a href="#lp-method">Método</a>
        <a href="#lp-cta">Diagnóstico</a>
      </nav>
      <a href="#lp-cta" class="brand-btn btn-primary">{html_lib.escape(copy['cta_primary'])}</a>
    </header>

    <div class="lp-wrap">
      <section class="lp-hero">
        <div class="lp-hero-grid">
          <div class="lp-hero-copy">
            <h1>{html_lib.escape(copy['h1_lead'])} <em>{html_lib.escape(copy['h1_em'])}</em> {html_lib.escape(copy['h1_tail'])}</h1>
            <p class="lp-subtitle">{html_lib.escape(copy['subtitle'])}</p>
            <div class="cta-row">
              <a href="#lp-cta" class="brand-btn btn-primary">{html_lib.escape(copy['cta_primary'])}</a>
              <a href="#lp-pillars" class="brand-btn btn-ghost">{html_lib.escape(copy['cta_secondary'])}</a>
            </div>
          </div>
          <aside class="lp-proof-card brand-card" aria-label="Prueba verificable de sistema">
            <div class="card-top">
              <span class="pill" id="activeEcoBadge">{html_lib.escape(sel_eco_obj['name'])}</span>
              <span class="metrics">{html_lib.escape(gr.get('strategy', 'editorial'))} · {gr.get('angle_deg', 145)}°</span>
            </div>
            <h3>Sistema verificable desde el primer pantallazo</h3>
            <p>Contraste AAA en prosa, elevación por luminancia real y geometría calibrada para la identidad de {html_lib.escape(copy['brand_display'])}.</p>
            <div class="kpi-row">
              <div class="kpi-box"><div class="kpi-val">AAA</div><div class="kpi-lbl">Lectura &ge; 12:1</div></div>
              <div class="kpi-box"><div class="kpi-val">60fps</div><div class="kpi-lbl">{html_lib.escape(ki.get('duration_reveal', '0.618s'))}</div></div>
              <div class="kpi-box"><div class="kpi-val">CLS 0</div><div class="kpi-lbl">WOFF2 Local</div></div>
            </div>
          </aside>
        </div>
      </section>

      <section class="lp-pillars" id="lp-pillars">
        <h2>Pilares de arquitectura y percepción</h2>
        <div class="asym-grid">
          <article class="pillar-card brand-card">
            <span class="pill">Pilar rector</span>
            <h3>{html_lib.escape(copy['pillars'][0]['title'])}</h3>
            <p>{html_lib.escape(copy['pillars'][0]['desc'])}</p>
            <div class="z2-strip" style="margin-top:14px; background:var(--brand-surface-elevated); border:1px solid var(--brand-border); border-radius:var(--brand-radius-control)">
              <span>Estados semánticos</span>
              <span class="fb"><i style="color:var(--feedback-success)">●</i> OK <i style="color:var(--feedback-warning)">●</i> Aviso <i style="color:var(--feedback-error)">●</i> Error</span>
            </div>
          </article>
          <div class="asym-stack">
            <article class="pillar-card brand-card">
              <h3>{html_lib.escape(copy['pillars'][1]['title'])}</h3>
              <p>{html_lib.escape(copy['pillars'][1]['desc'])}</p>
            </article>
            <article class="pillar-card brand-card">
              <h3>{html_lib.escape(copy['pillars'][2]['title'])}</h3>
              <p>{html_lib.escape(copy['pillars'][2]['desc'])}</p>
            </article>
          </div>
        </div>
      </section>

      <section class="lp-method" id="lp-method">
        <div class="method-box">
          <blockquote class="pull-quote">&ldquo;{html_lib.escape(copy['quote'])}&rdquo;</blockquote>
          <div class="state-demo">
            <label for="demoEmail" style="font-size:12px; font-weight:700; color:var(--brand-text)">Prueba interactiva de foco y controles</label>
            <input id="demoEmail" class="demo-input" type="email" placeholder="nombre@empresa.com" />
            <div class="cta-row">
              <button type="button" class="brand-btn btn-primary">Confirmar</button>
              <button type="button" class="brand-btn btn-accent">Acento</button>
            </div>
          </div>
        </div>
      </section>

      <section class="lp-cta-band" id="lp-cta">
        <div>
          <h2>Convierte tu identidad en un sistema vivo</h2>
          <p>Paleta OKLCH, tipografía variable WOFF2 y geometría propia listos para producción en Astro.</p>
        </div>
        <a href="#panel-dna" class="brand-btn btn-primary" data-jump-tab="dna">Inspeccionar ADN y Tokens →</a>
      </section>
    </div>

    <footer class="lp-footer">
      <div><strong>{html_lib.escape(copy['brand_display'])}</strong> · Arquitectura visual PB19</div>
      <div id="lpFooterMeta">Color: {html_lib.escape(sel_eco_obj['name'])} · Tipografía: {html_lib.escape(sel_font_obj['display_family'])} + {html_lib.escape(sel_font_obj['body_family'])}</div>
    </footer>
  </div>
</section>

<section class="view-panel" id="panel-chroma" data-panel="chroma">
  <div class="chroma-grid">{''.join(chroma_cards_html)}</div>
</section>

<section class="view-panel" id="panel-fonts" data-panel="fonts">
  <div class="wp-grid">{''.join(wp_cards_html)}</div>
  {f'<div class="view-tabs" style="margin-bottom:14px">{eco_tabs_html}</div>' if env_cards_html else ''}
  <div class="fonts-grid">{''.join(env_cards_html) if env_cards_html else '<p>Sin muestras Envato vectoriales (modo offline / web-only).</p>'}</div>
</section>

<section class="view-panel" id="panel-dna" data-panel="dna">
  <div class="dna-grid">{prov_html}</div>
  <pre class="css-dump" id="liveCssDump"></pre>
</section>

<script>
const STUDIO = {payload_json};
const ORIG_SVG = new Map();

function applyStudioState(useEcoRecMode) {{
  const ecoSel = document.getElementById('ecoSelect');
  const fontSel = document.getElementById('fontEcoSelect');
  const ecoId = (ecoSel && STUDIO.ecos[ecoSel.value]) ? ecoSel.value : STUDIO.selectedEco;
  const fId = (fontSel && STUDIO.fontEcos[fontSel.value]) ? fontSel.value : STUDIO.selectedFontEco;
  const eco = STUDIO.ecos[ecoId] || Object.values(STUDIO.ecos)[0];
  const fEco = STUDIO.fontEcos[fId] || Object.values(STUDIO.fontEcos)[0];
  if (!eco) return;

  if (useEcoRecMode && eco.recommended_mode) {{
    document.documentElement.setAttribute('data-theme', eco.recommended_mode);
  }}
  const mode = document.documentElement.getAttribute('data-theme') || STUDIO.defaultMode || 'dark';
  const vars = eco[mode] || eco.dark || eco.light || {{}};
  Object.entries(vars).forEach(([k, v]) => document.documentElement.style.setProperty(k, v));

  if (fEco) {{
    const dispGen = ['source serif 4','literata','eb garamond','bodoni moda','spectral','bitter','brygada 1918'].includes(fEco.display_family.toLowerCase()) ? 'serif' : 'system-ui, sans-serif';
    const accGen = ['source serif 4','literata','eb garamond','bodoni moda','spectral','bitter','brygada 1918'].includes(fEco.accent_family.toLowerCase()) ? 'serif' : 'system-ui, sans-serif';
    document.documentElement.style.setProperty('--font-display', `'${{fEco.display_family}}', ${{dispGen}}`);
    document.documentElement.style.setProperty('--font-body', `'${{fEco.body_family}}', system-ui, sans-serif`);
    document.documentElement.style.setProperty('--font-accent', `'${{fEco.accent_family}}', ${{accGen}}`);
    document.documentElement.style.setProperty('--display-weight', String(fEco.display_weight || 700));
    document.documentElement.style.setProperty('--display-tracking', `${{(fEco.tracking_em || -0.022).toFixed(3)}}em`);
  }}

  const tb = document.getElementById('themeToggleBtn');
  if (tb) tb.textContent = 'Modo: ' + mode.toUpperCase();
  const badge = document.getElementById('activeEcoBadge');
  if (badge) badge.textContent = eco.name;
  const fMeta = document.getElementById('lpFooterMeta');
  if (fMeta && fEco) fMeta.textContent = `Color: ${{eco.name}} · Tipografía: ${{fEco.display_family}} + ${{fEco.body_family}}`;

  document.querySelectorAll('.eco-card').forEach(c => c.classList.toggle('selected', c.getAttribute('data-eco-id') === eco.id));
  const dump = document.getElementById('liveCssDump');
  if (dump) {{
    const cg = STUDIO.designDna.corner_geometry || {{}};
    const ly = STUDIO.designDna.layout_and_spacing || {{}};
    dump.textContent = `:root[data-theme="${{mode}}"] {{\\n` +
      Object.entries(vars).map(([k, v]) => `  ${{k}}: ${{v}};`).join('\\n') +
      `\\n  --brand-radius-card: ${{cg.radius_card}};\\n  --brand-radius-control: ${{cg.radius_control}};\\n  --brand-corner-shape: ${{cg.corner_shape}};\\n  --brand-layout: ${{ly.layout_archetype}};\\n}}`;
  }}
}}

function switchView(viewName) {{
  document.documentElement.setAttribute('data-active-view', viewName);
  document.querySelectorAll('.tab-pill[data-view-tab]').forEach(b => b.classList.toggle('active', b.getAttribute('data-view-tab') === viewName));
  document.querySelectorAll('.view-panel').forEach(p => {{
    p.classList.toggle('is-active', viewName === 'all' || p.getAttribute('data-panel') === viewName);
  }});
}}

document.addEventListener('DOMContentLoaded', () => {{
  document.querySelectorAll('.svg-container[data-uuid]').forEach(el => ORIG_SVG.set(el, el.innerHTML));
  document.getElementById('ecoSelect')?.addEventListener('change', () => applyStudioState(true));
  document.getElementById('fontEcoSelect')?.addEventListener('change', () => applyStudioState(false));
  document.getElementById('themeToggleBtn')?.addEventListener('click', () => {{
    const cur = document.documentElement.getAttribute('data-theme') || 'dark';
    document.documentElement.setAttribute('data-theme', cur === 'dark' ? 'light' : 'dark');
    applyStudioState(false);
  }});
  document.getElementById('achromBtn')?.addEventListener('click', () => {{
    const on = document.body.classList.toggle('achromatic-sim');
    document.getElementById('achromBtn')?.classList.toggle('active', on);
  }});
  document.getElementById('viewportToggleBtn')?.addEventListener('click', () => {{
    const st = document.getElementById('landingStage');
    const mob = st?.classList.toggle('is-mobile');
    const btn = document.getElementById('viewportToggleBtn');
    if (btn) btn.textContent = mob ? 'Vista: 390px' : 'Vista: 1440px';
  }});

  document.querySelectorAll('.tab-pill[data-view-tab]').forEach(btn => btn.addEventListener('click', () => {{
    switchView(btn.getAttribute('data-view-tab') || 'landing');
  }}));
  document.querySelectorAll('[data-jump-tab]').forEach(el => el.addEventListener('click', e => {{
    e.preventDefault();
    switchView(el.getAttribute('data-jump-tab') || 'dna');
  }}));
  document.querySelectorAll('.apply-eco-btn').forEach(btn => btn.addEventListener('click', () => {{
    const id = btn.getAttribute('data-eco-id');
    const sel = document.getElementById('ecoSelect');
    if (sel && id) {{ sel.value = id; applyStudioState(true); switchView('landing'); }}
  }}));
  document.querySelectorAll('.apply-font-btn').forEach(btn => btn.addEventListener('click', () => {{
    const id = btn.getAttribute('data-font-eco');
    const sel = document.getElementById('fontEcoSelect');
    if (sel && id) {{ sel.value = id; applyStudioState(false); switchView('landing'); }}
  }}));
  document.querySelectorAll('.tab-pill[data-eco-filter]').forEach(btn => btn.addEventListener('click', () => {{
    const f = btn.getAttribute('data-eco-filter') || 'all';
    document.querySelectorAll('.tab-pill[data-eco-filter]').forEach(b => b.classList.toggle('active', b === btn));
    document.querySelectorAll('.font-card').forEach(c => c.classList.toggle('is-hidden', f !== 'all' && c.getAttribute('data-eco-id') !== f));
  }}));

  const runLiveText = () => {{
    const txt = (document.getElementById('liveText')?.value || '').trim();
    if (!txt) return;
    document.querySelectorAll('.wp-headline, #lpBrandText').forEach(el => {{ el.textContent = txt; }});
    document.querySelectorAll('.svg-container[data-uuid]').forEach(el => {{
      const u = el.getAttribute('data-uuid');
      if (!u) return;
      const p = new URLSearchParams({{ itemUuid: u, text: txt, typed: '1' }});
      const v = el.getAttribute('data-variant');
      if (v) p.set('variant', v);
      const img = document.createElement('img');
      img.className = 'live-img';
      img.alt = txt;
      img.onerror = () => {{ if (ORIG_SVG.has(el)) el.innerHTML = ORIG_SVG.get(el); }};
      img.src = 'https://elements.envato.com/font-preview.svg?' + p.toString();
      el.replaceChildren(img);
    }});
  }};
  document.getElementById('applyLiveBtn')?.addEventListener('click', runLiveText);
  document.getElementById('liveText')?.addEventListener('keydown', e => {{ if (e.key === 'Enter') runLiveText(); }});

  applyStudioState(false);
}});
</script>
</body>
</html>"""
    return full_html


def run_unit_tests() -> int:
    print(f"Running brand_preview v{ENGINE_VERSION} PB19 + Headless Chrome E2E tests...")
    with tempfile.TemporaryDirectory(prefix="brand_preview_test_") as tmp:
        tp = Path(tmp)

        sig_a = {
            "has_oraculo": True,
            "astrology": {"sun_lon": 79.0, "dominant_element": "Air", "modality": "Mutable", "nakshatra": "Chitra", "shadbala_dominant": "Sun"},
            "sacred_geometry": {"golden_ratio": 1.618, "primary_angle_deg": 22.0},
            "human_design": {"energy_type": "Generator", "profile": "3/5"},
            "bazi": {"day_master_element": "Wood", "day_master_polarity": "Yang", "yong_shen": "Water"},
            "tcm": {"temperature_score": 0.4, "moisture_score": -0.22},
            "numerology": {"life_path": 1, "master_numbers": [11, 22]},
            "kabbalah": {"birth_solar_phase": "solar_noon"},
        }
        sig_b = {
            "has_oraculo": True,
            "astrology": {"sun_lon": 342.0, "dominant_element": "Water", "modality": "Cardinal", "nakshatra": "Revati", "shadbala_dominant": "Moon"},
            "sacred_geometry": {"golden_ratio": 1.618, "primary_angle_deg": 37.8},
            "human_design": {"energy_type": "Reflector", "profile": "2/4"},
            "bazi": {"day_master_element": "Water", "day_master_polarity": "Yin", "yong_shen": "Fire"},
            "tcm": {"temperature_score": -0.35, "moisture_score": 0.3},
            "numerology": {"life_path": 6, "master_numbers": []},
            "kabbalah": {"birth_solar_phase": "night"},
        }
        dna_a = compile_design_dna(sig_a, brand_seed="AURELIUS")
        dna_b = compile_design_dna(sig_b, brand_seed="SOLARIS")

        def _mock_cm(brand_name: str, dna: Dict[str, Any]) -> Dict[str, Any]:
            return {
                "brand": brand_name,
                "vertical_slug": brand_name.lower(),
                "selected_ecosystem_id": "eco_1",
                "recommended_mode": "dark",
                "design_dna": dna,
                "ecosystems": [
                    {
                        "id": "eco_1", "name": "Petróleo Abisal", "recommended_mode": "dark", "color_strategy": "Committed",
                        "themes": {
                            "dark": {"background": {"hex": "#040909"}, "surface": {"hex": "#0d1617"}, "surface_elevated": {"hex": "#162224"}, "primary": {"hex": "#006e73"}, "on_primary": {"hex": "#fbfdfd"}, "accent": {"hex": "#f0967d"}, "on_accent": {"hex": "#060303"}, "text_primary": {"hex": "#e4ecec"}, "text_body": {"hex": "#dbe5e5"}, "text_muted": {"hex": "#9aa8a9"}},
                            "light": {"background": {"hex": "#f3f9fa"}, "surface": {"hex": "#e4eff0"}, "surface_elevated": {"hex": "#ffffff"}, "primary": {"hex": "#004c50"}, "on_primary": {"hex": "#fbfdfd"}, "accent": {"hex": "#7a291c"}, "on_accent": {"hex": "#fefcfc"}, "text_primary": {"hex": "#071011"}, "text_body": {"hex": "#121f20"}, "text_muted": {"hex": "#4a5758"}},
                        },
                    },
                    {
                        "id": "eco_2", "name": "Ámbar Mineral", "recommended_mode": "light", "color_strategy": "Restrained",
                        "themes": {
                            "dark": {"background": {"hex": "#0c0905"}, "surface": {"hex": "#18130c"}, "surface_elevated": {"hex": "#231c13"}, "primary": {"hex": "#c97b18"}, "on_primary": {"hex": "#0a0704"}, "accent": {"hex": "#e7c89a"}, "on_accent": {"hex": "#0a0704"}, "text_primary": {"hex": "#f3efe8"}, "text_body": {"hex": "#ebe5da"}, "text_muted": {"hex": "#aea494"}},
                            "light": {"background": {"hex": "#faf7f0"}, "surface": {"hex": "#efe9dc"}, "surface_elevated": {"hex": "#ffffff"}, "primary": {"hex": "#9a5a08"}, "on_primary": {"hex": "#ffffff"}, "accent": {"hex": "#1e2a38"}, "on_accent": {"hex": "#ffffff"}, "text_primary": {"hex": "#16130e"}, "text_body": {"hex": "#201b14"}, "text_muted": {"hex": "#564e42"}},
                        },
                    },
                ],
            }

        fm_mock = {
            "brand": "AURELIUS",
            "selected_ecosystem_id": "eco-1",
            "candidate_ecosystems": [
                {"id": "eco-1", "name": "Editorial Serif", "scale_ratio": 1.333, "web_pair": {"display_family": "Source Serif 4", "body_family": "Hanken Grotesk"}, "workbench_presets": {"font_weight": "700", "letter_spacing_em": -0.022}},
                {"id": "eco-2", "name": "Grotesca Técnica", "scale_ratio": 1.250, "web_pair": {"display_family": "Bricolage Grotesque", "body_family": "Schibsted Grotesk"}, "workbench_presets": {"font_weight": "700", "letter_spacing_em": -0.024}},
            ],
        }
        mock_items = [{
            "title": "Clay Attica", "itemUuid": "3bf72a6c-f550-4ad0-8503-2724a09ab234", "text": "AURELIUS",
            "url": "https://app.envato.com/fonts/3bf72a6c-f550-4ad0-8503-2724a09ab234", "eco_id": "eco-1",
            "ecosystem_label": "eco-1: Editorial", "role_label": "Display / Titulares", "body_family": "Hanken Grotesk",
            "results": [{"filename": "AURELIUS_Clay.svg", "variantId": "", "svgContent": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 32"><defs><clipPath id="c1"><rect width="120" height="32"/></clipPath></defs><path clip-path="url(#c1)" d="M0 0h120v32H0z"/></svg>'}],
        }]

        html_a = render_unified_preview_html(_mock_cm("AURELIUS", dna_a), fm_mock, mock_items, output_dir=tp, previews_dir=tp / "previews")
        html_b = render_unified_preview_html(_mock_cm("SOLARIS", dna_b), fm_mock, mock_items, output_dir=tp, previews_dir=tp / "previews")

        # PB19 static invariants
        assert "transition: all" not in html_a and "transition-all" not in html_a
        assert "bg-clip-text" not in html_a
        assert "Plus Jakarta Sans" not in html_a and "Space Grotesk" not in html_a
        assert 'id="c1"' not in html_a
        assert 'data-layout-archetype="asymmetric_editorial_7_5"' in html_a
        assert 'data-layout-archetype="gallery_horizontal_flow"' in html_b

        if shutil.which("node"):
            for i, s_body in enumerate(re.findall(r"<script[^>]*>(.*?)</script>", html_a, re.S)):
                js_f = tp / f"chk_{i}.js"
                js_f.write_text(s_body, encoding="utf-8")
                res = subprocess.run(["node", "--check", str(js_f)], capture_output=True, text=True)
                assert res.returncode == 0, f"JS syntax check failed: {res.stderr}"

        chrome_bin = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
        if chrome_bin:
            probe = """<script>
window.addEventListener('error', e => { window.__ERRS = (window.__ERRS || []).concat([String(e.message)]); });
window.addEventListener('DOMContentLoaded', () => {
  setTimeout(() => {
    const snap = () => {
      const btn = document.querySelector('.lp-hero .btn-primary');
      const h1 = document.querySelector('.lp-hero h1');
      return {
        bg: getComputedStyle(document.body).backgroundColor,
        btnBg: btn ? getComputedStyle(btn).backgroundImage : '',
        btnRad: btn ? getComputedStyle(btn).borderRadius : '',
        h1Font: h1 ? getComputedStyle(h1).fontFamily : '',
        layout: document.documentElement.getAttribute('data-layout-archetype'),
        stageW: document.getElementById('landingStage')?.getBoundingClientRect().width || 0,
      };
    };
    const out = { errs: window.__ERRS || [], init: snap() };
    document.getElementById('ecoSelect').value = 'eco_2';
    document.getElementById('ecoSelect').dispatchEvent(new Event('change'));
    out.afterEco2 = snap();
    document.getElementById('fontEcoSelect').value = 'eco-2';
    document.getElementById('fontEcoSelect').dispatchEvent(new Event('change'));
    out.afterFont2 = snap();
    document.getElementById('themeToggleBtn').click();
    out.afterTheme = snap();
    document.getElementById('viewportToggleBtn').click();
    out.afterMobile = snap();
    document.querySelector('.tab-pill[data-view-tab="chroma"]').click();
    out.chromaActive = document.getElementById('panel-chroma')?.classList.contains('is-active');
    const pre = document.createElement('pre'); pre.id = '__E2E__'; pre.textContent = JSON.stringify(out);
    document.body.appendChild(pre);
  }, 80);
});
</script>"""
            fa = tp / "e2e_a.html"
            fb = tp / "e2e_b.html"
            fa.write_text(html_a.replace("</body>", probe + "</body>"), encoding="utf-8")
            fb.write_text(html_b.replace("</body>", probe + "</body>"), encoding="utf-8")
            dom_a = subprocess.check_output([chrome_bin, "--headless=new", "--no-sandbox", "--disable-gpu", "--virtual-time-budget=2000", "--dump-dom", f"file://{fa}"], text=True, timeout=30)
            dom_b = subprocess.check_output([chrome_bin, "--headless=new", "--no-sandbox", "--disable-gpu", "--virtual-time-budget=2000", "--dump-dom", f"file://{fb}"], text=True, timeout=30)
            ea = json.loads(html_lib.unescape(re.search(r'<pre id="__E2E__">(.*?)</pre>', dom_a, re.S).group(1)))
            eb = json.loads(html_lib.unescape(re.search(r'<pre id="__E2E__">(.*?)</pre>', dom_b, re.S).group(1)))
            assert ea["errs"] == [] and eb["errs"] == [], f"JS errors: {ea['errs']} / {eb['errs']}"
            assert ea["init"]["bg"] != ea["afterEco2"]["bg"], "ecoSelect did not update body background"
            assert ea["afterEco2"]["h1Font"] != ea["afterFont2"]["h1Font"], "fontEcoSelect did not update H1 font"
            assert ea["afterFont2"]["bg"] != ea["afterTheme"]["bg"], "themeToggleBtn did not update body background"
            assert ea["afterMobile"]["stageW"] <= 395, f"Mobile viewport toggle failed: {ea['afterMobile']}"
            assert ea["chromaActive"] is True, "Chroma view tab did not activate"
            assert ea["init"]["layout"] != eb["init"]["layout"], "Contrasting Oráculo charts must yield distinct layout archetypes"
            assert ea["init"]["btnRad"] != eb["init"]["btnRad"], "Contrasting Oráculo charts must yield distinct button radii"
    print(f"✅ BRAND_PREVIEW v{ENGINE_VERSION} UNIT + HEADLESS CHROME E2E TESTS PASSED (unified preview.html + landing + 8D Oráculo differentiation)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Unified PB19 Brand Studio & Landing Preview Builder v{ENGINE_VERSION}")
    parser.add_argument("--chroma", type=Path, default=None, help="Path to chroma_manifest.json")
    parser.add_argument("--font", type=Path, default=None, help="Path to font_manifest.json")
    parser.add_argument("--envato-manifest", type=Path, default=None, help="Path to previews/manifest.json")
    parser.add_argument("--brandbook", type=Path, default=None, help="Path to brandbook.json")
    parser.add_argument("--vertical-json", type=Path, default=None, help="Path to vertical.json")
    parser.add_argument("--brand", default="", help="Brand slug override")
    parser.add_argument("--title", default="", help="Custom HTML title")
    parser.add_argument("--output", "-o", type=Path, default=Path("./preview.html"), help="Output HTML file path")
    parser.add_argument("--test", action="store_true", help="Run self-contained tests")
    args = parser.parse_args()

    if args.test:
        return run_unit_tests()

    def _load(p: Optional[Path]) -> Optional[Any]:
        if p and p.is_file():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                print(f"[brand_preview] warning reading {p}: {exc}", file=sys.stderr)
        return None

    cm = _load(args.chroma)
    fm = _load(args.font)
    ev = _load(args.envato_manifest)
    bb = _load(args.brandbook)
    vd = _load(args.vertical_json)
    if cm and args.brand and not cm.get("brand"):
        cm["brand"] = args.brand

    out_p = args.output.resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)
    prev_dir = args.envato_manifest.resolve().parent if (args.envato_manifest and args.envato_manifest.is_file()) else None
    html_out = render_unified_preview_html(
        chroma_manifest=cm, font_manifest=fm, envato_items=ev, brandbook=bb,
        vertical_data=vd, output_dir=out_p.parent, previews_dir=prev_dir, title=args.title,
    )
    out_p.write_text(html_out, encoding="utf-8")
    print(f"✅ Unified PB19 preview written to {out_p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
