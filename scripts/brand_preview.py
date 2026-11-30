#!/usr/bin/env python3
"""
brand_preview.py — Unified PB19 6x6x6x6x6 Brand Studio & Landing Preview Builder (v2.0).
Lean, zero-bloat interactive preview combining:
- 6 Chroma OKLCH worlds + Dark/Light + C=0 achromatic check
- 6 Fontgen web pairs + 4-role Logo/Monogram + live custom Envato URL/UUID loader
- 6 ADN Oráculo morphology variants (smooth corner-shape, radii, buttons, layout, gradients)
- 6 Symbol / Monogram frame treatments (reactive to live Chroma + custom initials)
- 6 Kinetic 60fps GPU-only presets (with Loop ON/OFF & Replay)
- One-click `brand_selection.json` export for `orchesbrand --apply-selection`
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
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

LIB_DIR = Path(__file__).resolve().parent / "lib"
if str(LIB_DIR) not in sys.path:
    sys.path.insert(0, str(LIB_DIR))

from oraculo_morphology import (  # noqa: E402
    compile_design_dna_variants,
    extract_metaphysical_signature,
)


ENGINE_VERSION = "3.1"

SERIF_FAMILIES = {
    "source serif 4", "literata", "eb garamond", "bodoni moda",
    "spectral", "bitter", "brygada 1918", "crimson pro", "lora",
    "cormorant garamond", "fraunces", "newsreader", "instrument serif",
    "dm serif display", "playfair display", "cinzel", "marcellus",
    "prata", "italiana", "libre caslon display", "crimson pro",
    "vollkorn", "alegreya", "philosopher", "yeseva one", "cardo",
    "gilda display", "ibm plex serif",
}

LAYOUT_OPTIONS = [
    ("asymmetric_editorial_7_5", "Desktop: Texto Izq + Prueba Der (7/5)"),
    ("inverted_editorial_5_7", "Desktop: Prueba Izq + Texto Der (5/7)"),
    ("monolith_centered_pillar", "Desktop: Editorial Centrado"),
    ("split_balanced_50_50", "Desktop: Split 50/50 Equilibrado"),
    ("bento_modular_3x2", "Desktop: Bento Modular (3 Cols)"),
    ("swiss_manifesto_stack", "Desktop: Manifiesto Full-Width"),
]

MOBILE_LAYOUT_OPTIONS = [
    ("compact_above_fold", "Mobile: Compacto Above-the-Fold"),
    ("hero_first_left", "Mobile: Hero Izquierda"),
    ("hero_first_center", "Mobile: Hero Centrado + CTA Full"),
    ("proof_first_top", "Mobile: Tarjeta Prueba Arriba"),
    ("header_centered_stack", "Mobile: Header Centrado Protagonista"),
    ("editorial_tight", "Mobile: Editorial Ajustado (2-Col Pilares)"),
]

GRADIENT_PRESETS = [
    ("aurora_mesh", "Fondo: Aurora Dual OKLCH"),
    ("volumetric_beam", "Fondo: Haz Volumétrico"),
    ("solar_horizon", "Fondo: Horizonte Solar"),
    ("orbital_halo", "Fondo: Halo Orbital"),
    ("prism_ribbon", "Fondo: Prisma Cromático"),
    ("obsidian_architect", "Fondo: Obsidiana Especular"),
]

SYMBOL_STYLES = [
    ("bare_mono", "Monograma Puro"),
    ("circle_seal", "Sello Circular"),
    ("squircle_badge", "Insignia Squircle"),
    ("diamond_frame", "Rombo Chitra"),
    ("architectural_box", "Caja Arquitectónica"),
    ("dual_tone_emblem", "Emblema Bicolor"),
]

KINETIC_PRESETS = [
    ("editorial_reveal", "Editorial Reveal", "Entrada con máscara + respiración 1.0→1.06"),
    ("staggered_precision", "Staggered Precision", "Secuencia escalonada por partes + pulso"),
    ("orbital_float", "Orbital Float", "Levitación vertical + péndulo ±2.8°"),
    ("magnetic_pulse", "Magnetic Pulse", "Doble pulso focal + anillo expansivo"),
    ("counter_assemble", "Counter Assemble", "Ensamble opuesto ±14px + tensión"),
    ("jewel_shimmer", "Jewel Shimmer", "Emergencia + destello especular 60fps"),
]


def _fallback_on_hex(hex_str: str) -> str:
    h = str(hex_str or "").strip().lstrip("#")
    if len(h) != 6:
        return "#ffffff"
    try:
        r, g, b = int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0
    except ValueError:
        return "#ffffff"
    return "#0a0a0a" if (0.2126 * r + 0.7152 * g + 0.0722 * b) > 0.42 else "#ffffff"


def _sanitize_svg(svg_content: str, prefix: str, default_fill: str = "", label: str = "") -> str:
    if not svg_content or "<svg" not in svg_content.lower():
        return svg_content
    out = svg_content
    for old_id in set(re.findall(r'\bid="([^"]+)"', svg_content)):
        new_id = f"{prefix}_{old_id}"
        out = out.replace(f'id="{old_id}"', f'id="{new_id}"').replace(f"url(#{old_id})", f"url(#{new_id})").replace(f'href="#{old_id}"', f'href="#{new_id}"')
    out = re.sub(r'(\bstyle="[^"]*?)\b(?:fill|stroke)\s*:[^;"]+;?', r"\1", out, flags=re.IGNORECASE)
    out = re.sub(r'\s+(?:fill|stroke)="(?!none\b)[^"]*"', "", out, flags=re.IGNORECASE)
    vb_m = re.search(r'viewBox="([^"]+)"', out, flags=re.IGNORECASE)
    w_attr, h_attr = 320, 72
    if vb_m:
        nums = re.findall(r"[-+]?\d*\.?\d+", vb_m.group(1))
        if len(nums) == 4 and float(nums[2]) > 0 and float(nums[3]) > 0:
            w_attr, h_attr = max(1, int(round(float(nums[2])))), max(1, int(round(float(nums[3]))))

    def _rw(m: re.Match[str]) -> str:
        tag = re.sub(r'\s+(?:width|height|preserveAspectRatio|fill|aria-hidden)="[^"]*"', "", m.group(0), flags=re.IGNORECASE)
        extra = f' width="{w_attr}" height="{h_attr}" preserveAspectRatio="xMidYMid meet"'
        if default_fill:
            extra += f' fill="{html_lib.escape(default_fill)}"'
        if label:
            extra += f' role="img" aria-label="{html_lib.escape(label)}"'
        return tag[:-1] + extra + ">"

    return re.sub(r"<svg\b[^>]*>", _rw, out, count=1, flags=re.IGNORECASE)


def _extract_chroma_ecosystems(chroma_manifest: Optional[Dict[str, Any]], dna_variants: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], str, str]:
    base_dna = dna_variants[0]
    gr = base_dna.get("gradient_dna") or {}
    el = base_dna.get("elevation_and_light") or {}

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
        ms = "dark" if is_dark else "light"
        return {
            "--brand-bg": bg_hex, "--brand-surface": surf_hex, "--brand-surface-elevated": elev_hex,
            "--brand-border": brd_hex, "--brand-text": txt_hex, "--brand-text-body": body_hex, "--brand-muted": mut_hex,
            "--brand-primary": p_hex, "--brand-on-primary": on_p, "--brand-accent": a_hex, "--brand-on-accent": on_a, "--brand-secondary": s_hex,
            "--feedback-success": (m.get("feedback_success") or {}).get("hex", "#45b97c" if is_dark else "#0c6b3b"),
            "--feedback-warning": (m.get("feedback_warning") or {}).get("hex", "#e2a23b" if is_dark else "#8a5a00"),
            "--feedback-error": (m.get("feedback_error") or {}).get("hex", "#f27873" if is_dark else "#a32228"),
            "--brand-gradient-hero": gr.get(f"hero_gradient_{ms}", "none"),
            "--brand-gradient-cta": gr.get(f"cta_gradient_{ms}", p_hex),
            "--brand-glow-radial": gr.get(f"glow_radial_{ms}", "none"),
            "--brand-surface-highlight": el.get(f"surface_highlight_{ms}", "none"),
            "--brand-shadow-card": el.get(f"shadow_card_{ms}", "none"),
            "--brand-shadow-cta": el.get(f"shadow_cta_{ms}", "none"),
        }

    if not chroma_manifest or not chroma_manifest.get("ecosystems"):
        fb = {
            "id": "eco_default", "name": "Editorial Mineral (Default)", "recommended_mode": "dark", "color_strategy": "Committed", "audit": {},
            "dark": _pack_mode({"primary": {"hex": "#0f766e"}, "accent": {"hex": "#d97706"}, "background": {"hex": "#0b1012"}, "surface": {"hex": "#131b1e"}, "surface_elevated": {"hex": "#1b2529"}, "text_primary": {"hex": "#eff4f5"}, "text_body": {"hex": "#e2eaec"}, "text_muted": {"hex": "#97a6ab"}}, True),
            "light": _pack_mode({"primary": {"hex": "#0f5b55"}, "accent": {"hex": "#9a4604"}, "background": {"hex": "#f5f8f8"}, "surface": {"hex": "#e8eff0"}, "surface_elevated": {"hex": "#ffffff"}, "text_primary": {"hex": "#0b1214"}, "text_body": {"hex": "#141e21"}, "text_muted": {"hex": "#4a575b"}}, False),
        }
        return [fb], "eco_default", "dark"

    ecos_out = []
    for idx, eco in enumerate(chroma_manifest.get("ecosystems", [])):
        eid = eco.get("id") or f"eco_{idx + 1}"
        th = eco.get("themes") or {}
        ecos_out.append({
            "id": eid, "name": eco.get("name", eid),
            "recommended_mode": eco.get("recommended_mode", chroma_manifest.get("recommended_mode", "dark")),
            "color_strategy": eco.get("color_strategy", "Committed"),
            "audit": eco.get("audit") or {},
            "dark": _pack_mode(th.get("dark") or {}, True),
            "light": _pack_mode(th.get("light") or {}, False),
        })
    sel_id = chroma_manifest.get("selected_ecosystem_id") or ecos_out[0]["id"]
    sel_eco = next((e for e in ecos_out if e["id"] == sel_id), ecos_out[0])
    return ecos_out, sel_eco["id"], "dark"


def _extract_font_ecosystems(font_manifest: Optional[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], str, List[str]]:
    if not font_manifest or not font_manifest.get("candidate_ecosystems"):
        default_fe = [{
            "id": "eco-1", "name": "Editorial Serif & Humanist", "archetype": "Craft Editorial", "rationale": "Sistema tipográfico equilibrado.",
            "display_family": "Source Serif 4", "body_family": "Hanken Grotesk", "accent_family": "Source Serif 4",
            "scale_ratio": 1.333, "tracking_em": -0.022, "display_weight": 700,
            "logo_brand": "Bagina", "logo_uuid": "3bd954cf-9759-4238-b79a-42bc88e5c832",
            "monogram_icon": "Xenon Nue", "monogram_uuid": "12d5699d-d4a8-4231-abcc-4a1aec744a4a",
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
        dp_tok = tokens.get("display_primary") or {}
        ab_tok = tokens.get("accent_brand") or {}
        out.append({
            "id": eid, "name": eco.get("name", eid), "archetype": eco.get("archetype", ""), "rationale": eco.get("rationale", ""),
            "display_family": disp_fam, "body_family": body_fam,
            "accent_family": acc_fam if acc_fam.strip().lower() in SERIF_FAMILIES or "serif" in acc_fam.lower() else disp_fam,
            "scale_ratio": float(eco.get("scale_ratio") or 1.333),
            "tracking_em": float(wb.get("letter_spacing_em") or -0.022),
            "display_weight": int(wb.get("font_weight") or 700),
            "logo_brand": dp_tok.get("$value", ""), "logo_uuid": dp_tok.get("item_uuid", ""), "logo_url": dp_tok.get("url", ""),
            "monogram_icon": ab_tok.get("$value", ""), "monogram_uuid": ab_tok.get("item_uuid", ""), "monogram_url": ab_tok.get("url", ""),
        })
    sel_id = font_manifest.get("selected_ecosystem_id") or out[0]["id"]
    return out, sel_id, links


def _derive_landing_copy(brand: str, brandbook: Optional[Dict[str, Any]], vertical_data: Optional[Dict[str, Any]], brief_text: str = "") -> Dict[str, Any]:
    bb = brandbook or {}
    vd = vertical_data or {}
    meta = bb.get("metadata") or {}
    arch = bb.get("brand_architecture") or {}
    raw_name = str(vd.get("display_name") or meta.get("public_brand_name") or brand or "MARCA").split("—")[0].strip()
    public_name = raw_name if raw_name else brand

    um = vd.get("unique_mechanism") or {}
    onto = vd.get("ontological_foundation") or {}
    um_name = str(um.get("name") or "").strip()
    thesis = str(onto.get("thesis") or "").strip()
    role_desc = str(vd.get("role_in_ecosystem") or "").strip()

    # Extract authentic Spanish Oráculo brand narrative when vertical.json is absent
    brief_avatar = ""
    brief_magnet = ""
    if brief_text:
        m_av = re.search(r"Nombre\s*:\s*[“\"«]?([^”\"»\n]{4,60})", brief_text, re.IGNORECASE)
        if m_av:
            brief_avatar = m_av.group(1).strip().rstrip(".")
        m_mag = re.search(r"im[aá]n\s+visual[^:]*:\s*([^\n.]{8,110})", brief_text, re.IGNORECASE)
        if m_mag:
            brief_magnet = m_mag.group(1).strip()

    essence = str(arch.get("brand_essence") or "").strip()
    purpose = str(arch.get("purpose") or "").strip()
    mission = str(arch.get("mission") or "").strip()
    # Avoid English-only essence mixing into Spanish UI
    if essence and re.search(r"\b(the|and|with|for|architecture|sovereign)\b", essence, re.I):
        essence = ""

    if thesis and len(thesis.split()) <= 28:
        subtitle = thesis
    elif role_desc and len(role_desc.split()) <= 28:
        subtitle = role_desc
    elif purpose and len(purpose.split()) <= 26:
        subtitle = purpose
    elif mission and len(mission.split()) <= 26:
        subtitle = mission
    elif brief_magnet:
        subtitle = f"Sistema diseñado para {brief_avatar or public_name}: {brief_magnet}."
    else:
        subtitle = f"Arquitectura visual, tipografía de precisión y sistemas digitales propios diseñados para {public_name}."

    h1_lead = essence if (essence and 3 <= len(essence.split()) <= 8) else (f"{public_name}:" if um_name else "Identidad propia,")
    h1_em = um_name or (brief_avatar if brief_avatar else "presencia magnética")
    h1_tail = "y contraste real para convertir."

    pillars: List[Dict[str, str]] = []
    for p_str in (um.get("pillars") or [])[:3]:
        ps = str(p_str).strip()
        if ps:
            pillars.append({"title": ps[:46] + ("…" if len(ps) > 46 else ""), "desc": ps})
    if not pillars:
        for v in (arch.get("values") or [])[:3]:
            s = str(v)
            t, d = s.split(":", 1) if ":" in s else (s[:42], s)
            pillars.append({"title": t.strip(), "desc": d.strip()})
    while len(pillars) < 3:
        defaults = [
            {"title": "Jerarquía y Lectura Sostenida", "desc": "Proporción tipográfica calibrada y contraste AAA para sostener atención sin fatiga visual."},
            {"title": "Profundidad en OKLCH", "desc": "Superficies elevadas por luminancia real, atmósferas vivas y sombras direccionales coherentes."},
            {"title": "Geometría de Superficie", "desc": "Radios, esquinas y cadencia espacial derivados directamente de la dirección de arte."},
        ]
        pillars.append(defaults[len(pillars)])
    initials = "".join(w[0] for w in public_name.split()[:2] if w).upper() or brand[:2].upper()
    return {
        "brand_display": public_name, "initials": initials,
        "h1_lead": h1_lead, "h1_em": h1_em, "h1_tail": h1_tail, "subtitle": subtitle,
        "cta_primary": "Solicitar diagnóstico", "cta_secondary": "Explorar sistema",
        "pillars": pillars[:3],
        "quote": thesis or f"Cada superficie de {public_name} responde a un sistema verificable: contraste medido, tipografía real y geometría sin plantillas.",
    }


def render_unified_preview_html(
    chroma_manifest: Optional[Dict[str, Any]] = None,
    font_manifest: Optional[Dict[str, Any]] = None,
    envato_items: Optional[List[Dict[str, Any]]] = None,
    brandbook: Optional[Dict[str, Any]] = None,
    vertical_data: Optional[Dict[str, Any]] = None,
    symbol_manifest: Optional[Dict[str, Any]] = None,
    output_dir: Optional[Path] = None,
    previews_dir: Optional[Path] = None,
    title: str = "",
    brief_text: str = "",
) -> str:
    cm = chroma_manifest or {}
    fm = font_manifest or {}
    sm = symbol_manifest or {}
    brand = str(cm.get("brand") or fm.get("brand") or "BRAND").upper()
    vslug = str(cm.get("vertical_slug") or fm.get("vertical_slug") or brand.lower())
    arch = str(cm.get("vertical_archetype") or fm.get("style_profile") or "editorial_brand")

    dna_variants = cm.get("design_dna_variants")
    if not isinstance(dna_variants, list) or len(dna_variants) < 6:
        sig = extract_metaphysical_signature()
        dna_variants = compile_design_dna_variants(sig, vertical_archetype=arch, surface_geometry_override=cm.get("surface_geometry"))
    active_dna = cm.get("design_dna") or dna_variants[0]
    sel_dna_id = active_dna.get("id") or dna_variants[0]["id"]

    ecos, sel_eco_id, default_mode = _extract_chroma_ecosystems(cm, dna_variants)
    font_ecos, sel_font_id, google_links = _extract_font_ecosystems(fm)

    has_oraculo = bool(active_dna.get("has_oraculo") or cm.get("inputs_used", {}).get("has_oraculo") or fm.get("has_oraculo"))
    mode_badge = "ORÁCULO 8D" if has_oraculo else "ART DIRECTION"
    copy = _derive_landing_copy(brand, brandbook, vertical_data, brief_text=brief_text)

    sel_eco_obj = next((e for e in ecos if e["id"] == sel_eco_id), ecos[0])
    sel_font_obj = next((f for f in font_ecos if f["id"] == sel_font_id), font_ecos[0])
    init_vars = sel_eco_obj[default_mode]

    def _vars_css(vdict: Dict[str, str]) -> str:
        return "".join(f"{k}: {v}; " for k, v in vdict.items())

    cg = active_dna.get("corner_geometry") or {}
    ly = active_dna.get("layout_and_spacing") or {}
    ki = active_dna.get("kinetic_dna") or {}
    disp_gen = "serif" if sel_font_obj["display_family"].strip().lower() in SERIF_FAMILIES else "system-ui, sans-serif"
    acc_gen = "serif" if sel_font_obj["accent_family"].strip().lower() in SERIF_FAMILIES else "system-ui, sans-serif"

    svg_rel_prefix = ""
    if output_dir and previews_dir:
        try:
            rel = os.path.relpath(previews_dir, output_dir).replace("\\", "/")
            if rel and rel != ".":
                svg_rel_prefix = rel.rstrip("/") + "/"
        except ValueError:
            svg_rel_prefix = ""

    # Envato SVG cards + map by uuid
    env_cards_html: List[str] = []
    eco_filter_ids: List[str] = []
    svg_by_uuid: Dict[str, str] = {}
    for idx, item in enumerate(envato_items or []):
        res_list = item.get("results") or []
        if not res_list:
            continue
        v = res_list[0]
        eid_i = str(item.get("eco_id") or "eco-1")
        if eid_i not in eco_filter_ids:
            eco_filter_ids.append(eid_i)
        uuid = str(item.get("itemUuid") or "")
        svg_raw = v.get("svgContent") or ""
        svg_inline = _sanitize_svg(svg_raw, f"ev_{idx}", default_fill=init_vars["--brand-primary"], label=f"{item.get('title', 'Font')} — {item.get('text', brand)}")
        if uuid and uuid not in svg_by_uuid:
            svg_by_uuid[uuid] = _sanitize_svg(svg_raw, f"logo_{idx}", default_fill=init_vars["--brand-primary"], label=f"{item.get('title', 'Font')} — {item.get('text', brand)}")
        rel_svg = html_lib.escape(svg_rel_prefix + str(v.get("filename") or ""))
        u_url = html_lib.escape(str(item.get("url") or "#"))
        f_title = html_lib.escape(str(item.get("title") or "Fuente Envato"))
        eco_lbl = html_lib.escape(str(item.get("ecosystem_label") or eid_i))
        role_lbl = html_lib.escape(str(item.get("role_label") or "Display"))
        body_fam = html_lib.escape(str(item.get("body_family") or sel_font_obj["body_family"]))
        var_id = html_lib.escape(str(v.get("variantId") or ""))
        env_cards_html.append(f"""
        <article class="font-card brand-card" data-eco-id="{html_lib.escape(eid_i)}">
          <div class="card-head">
            <div><h3><a href="{u_url}" target="_blank" rel="noopener">{f_title} ↗</a></h3><span class="meta">{eco_lbl} · {role_lbl}</span></div>
            {f'<a href="{rel_svg}" download class="dl-link">SVG ↓</a>' if rel_svg else ''}
          </div>
          <div class="svg-container" data-uuid="{html_lib.escape(uuid)}" data-variant="{var_id}">{svg_inline}</div>
          <div class="cta-row">
            <button type="button" class="ctrl assign-envato-btn" data-role="logo" data-uuid="{html_lib.escape(uuid)}" data-name="{f_title}" data-url="{u_url}">Usar como Logo</button>
            <button type="button" class="ctrl assign-envato-btn" data-role="monogram" data-uuid="{html_lib.escape(uuid)}" data-name="{f_title}" data-url="{u_url}">Usar como Monograma</button>
            <button type="button" class="ctrl assign-envato-btn" data-role="both" data-uuid="{html_lib.escape(uuid)}" data-name="{f_title}" data-url="{u_url}">Usar en Ambos</button>
          </div>
          <p class="body-sample" style="font-family:'{body_fam}', system-ui, sans-serif"><strong>{body_fam}:</strong> Sistemas editoriales y comerciales con jerarquía nítida.</p>
        </article>""")

    if not env_cards_html:
        seen_uuids: set[str] = set()
        for fe in font_ecos:
            eid_i = str(fe.get("id") or "eco-1")
            body_fam = html_lib.escape(fe.get("body_family") or sel_font_obj["body_family"])
            for role_lbl, name_k, uuid_k, url_k in (
                ("Logo Brand", "logo_brand", "logo_uuid", "logo_url"),
                ("Monograma / Icono", "monogram_icon", "monogram_uuid", "monogram_url"),
            ):
                uuid = str(fe.get(uuid_k) or "").strip().lower()
                if not uuid or uuid in seen_uuids:
                    continue
                seen_uuids.add(uuid)
                if eid_i not in eco_filter_ids:
                    eco_filter_ids.append(eid_i)
                f_title = html_lib.escape(str(fe.get(name_k) or "Fuente Envato"))
                u_url = html_lib.escape(str(fe.get(url_k) or f"https://app.envato.com/fonts/{uuid}"))
                sample_txt = copy["initials"] if name_k == "monogram_icon" else copy["brand_display"]
                img_src = f"https://elements.envato.com/font-preview.svg?itemUuid={html_lib.escape(uuid)}&text={urllib.parse.quote(sample_txt)}&typed=1"
                env_cards_html.append(f"""
        <article class="font-card brand-card" data-eco-id="{html_lib.escape(eid_i)}">
          <div class="card-head">
            <div><h3><a href="{u_url}" target="_blank" rel="noopener">{f_title} ↗</a></h3><span class="meta">{html_lib.escape(fe.get('name') or eid_i)} · {role_lbl}</span></div>
          </div>
          <div class="svg-container" data-uuid="{html_lib.escape(uuid)}"><img class="live-img" alt="{html_lib.escape(sample_txt)}" loading="lazy" src="{img_src}" /></div>
          <div class="cta-row">
            <button type="button" class="ctrl assign-envato-btn" data-role="logo" data-uuid="{html_lib.escape(uuid)}" data-name="{f_title}" data-url="{u_url}">Usar como Logo</button>
            <button type="button" class="ctrl assign-envato-btn" data-role="monogram" data-uuid="{html_lib.escape(uuid)}" data-name="{f_title}" data-url="{u_url}">Usar como Monograma</button>
            <button type="button" class="ctrl assign-envato-btn" data-role="both" data-uuid="{html_lib.escape(uuid)}" data-name="{f_title}" data-url="{u_url}">Usar en Ambos</button>
          </div>
          <p class="body-sample" style="font-family:'{body_fam}', system-ui, sans-serif"><strong>{body_fam}:</strong> Sistemas editoriales y comerciales con jerarquía nítida.</p>
        </article>""")

    eco_tabs_html = f'<button type="button" class="tab-pill active" data-eco-filter="all">Todas ({len(env_cards_html)})</button>'
    for eid_i in eco_filter_ids:
        cnt = sum(1 for it in (envato_items or []) if it.get("results") and str(it.get("eco_id") or "eco-1") == eid_i)
        if cnt == 0:
            cnt = sum(1 for c in env_cards_html if f'data-eco-id="{html_lib.escape(eid_i)}"' in c)
        eco_tabs_html += f'<button type="button" class="tab-pill" data-eco-filter="{html_lib.escape(eid_i)}">{html_lib.escape(eid_i.upper())} ({cnt})</button>'

    # 6 Web Pairs cards
    wp_cards_html = []
    for fe in font_ecos:
        df, bf = html_lib.escape(fe["display_family"]), html_lib.escape(fe["body_family"])
        dg = "serif" if fe["display_family"].strip().lower() in SERIF_FAMILIES else "system-ui, sans-serif"
        fid = html_lib.escape(fe["id"])
        wp_cards_html.append(f"""
        <article class="wp-card brand-card" data-font-eco="{fid}">
          <div class="card-top"><span class="pill">{fid.upper()} · {html_lib.escape(fe['name'])}</span><span class="metrics">Ratio {fe['scale_ratio']:.3f}</span></div>
          <h3 class="wp-headline" data-orig-text="{html_lib.escape(copy['brand_display'])}" style="font-family:'{df}', {dg}; font-weight:{fe['display_weight']}; letter-spacing:{fe['tracking_em']:.3f}em">{html_lib.escape(copy['brand_display'])}</h3>
          <p class="wp-body" style="font-family:'{bf}', system-ui, sans-serif">Display Web: <strong>{df}</strong> · Body: <strong>{bf}</strong><br><span class="meta">Logo Envato: {html_lib.escape(fe.get('logo_brand') or '—')} · Monograma: {html_lib.escape(fe.get('monogram_icon') or '—')}</span></p>
          <div class="cta-row"><button type="button" class="brand-btn btn-primary apply-font-btn" data-font-eco="{fid}">Aplicar en Landing</button></div>
        </article>""")

    # 6 Chroma cards
    chroma_cards_html = []
    for eco in ecos:
        eid, ename = html_lib.escape(eco["id"]), html_lib.escape(eco["name"])
        rec_m, strat = html_lib.escape(str(eco.get("recommended_mode") or "dark").upper()), html_lib.escape(str(eco.get("color_strategy") or "Committed"))
        panes = []
        for mk in ("dark", "light"):
            v = eco[mk]
            au = (eco.get("audit") or {}).get(mk) or {}
            local_vars = ";".join(
                f"{vk}:{v[vk]}"
                for vk in (
                    "--brand-bg", "--brand-surface", "--brand-surface-elevated", "--brand-border",
                    "--brand-text", "--brand-text-body", "--brand-muted", "--brand-primary",
                    "--brand-on-primary", "--brand-accent", "--brand-on-accent", "--brand-secondary",
                )
            )
            sw_html = "".join(f'<span class="sw-pill" style="border-color:{v["--brand-border"]}"><i style="background:{v[k]}"></i><b>{lbl}</b> {v[k]}</span>' for lbl, k in (("bg", "--brand-bg"), ("surf", "--brand-surface"), ("prim", "--brand-primary"), ("acc", "--brand-accent"), ("txt", "--brand-text")))
            panes.append(f"""
            <div class="mode-view" data-mode="{mk}" style="{local_vars}; background:{v['--brand-glow-radial']}, {v['--brand-bg']}; color:{v['--brand-text']}; border:1px solid {v['--brand-border']}; border-radius:var(--brand-radius-card)">
              <div class="surface-card brand-card" style="background:{v['--brand-surface']}; border:1px solid {v['--brand-border']}; box-shadow:{v['--brand-shadow-card']}, {v['--brand-surface-highlight']}">
                <div class="card-top"><span class="pill" style="color:{v['--brand-accent']}">{html_lib.escape(vslug)} · {mk.upper()}</span><span class="metrics">WCAG {au.get('body_to_bg_ratio','—')}:1 · Lc {au.get('body_lc','—')}</span></div>
                <h4 style="color:{v['--brand-text']}">Dirección cromática OKLCH</h4>
                <p style="color:{v['--brand-text-body']}">Lectura AAA sostenida y elevación por luminancia real.</p>
                <div class="cta-row">
                  <span class="brand-btn btn-primary" style="background:{v['--brand-gradient-cta']}; color:{v['--brand-on-primary']}">Primario</span>
                  <span class="brand-btn btn-accent" style="background:{v['--brand-accent']}; color:{v['--brand-on-accent']}">Acento</span>
                </div>
              </div>
              <div class="sw-strip">{sw_html}</div>
            </div>""")
        chroma_cards_html.append(f"""
        <article class="eco-card{' selected' if eco['id'] == sel_eco_id else ''}" data-eco-id="{eid}">
          <div class="eco-head"><div><h3>{ename}</h3><span class="tag">Rec: {rec_m} · {strat}</span></div><button type="button" class="ctrl apply-eco-btn" data-eco-id="{eid}">Aplicar en Landing</button></div>
          {''.join(panes)}
        </article>""")

    # 6 ADN Oráculo Cards
    dna_cards_html = []
    for dv in dna_variants:
        did = html_lib.escape(dv.get("id", "dna_1"))
        dname = html_lib.escape(dv.get("name", did))
        dcg = dv.get("corner_geometry") or {}
        dly = dv.get("layout_and_spacing") or {}
        dgr = dv.get("gradient_dna") or {}
        dna_cards_html.append(f"""
        <article class="dna-card brand-card{' selected' if dv.get('id') == sel_dna_id else ''}" data-dna-id="{did}" style="border-radius:{dcg.get('radius_card','14px')}">
          <div class="card-top"><span class="pill">{html_lib.escape(dcg.get('corner_shape','squircle'))} · {html_lib.escape(dcg.get('radius_card','14px'))}/{html_lib.escape(dcg.get('radius_control','8px'))}</span><span class="metrics">{html_lib.escape(dgr.get('strategy',''))}</span></div>
          <h3>{dname}</h3>
          <p class="dna-sig">Botón: <strong>{html_lib.escape(dcg.get('button_style',''))}</strong> · Layout: <strong>{html_lib.escape(dly.get('layout_archetype',''))}</strong> · Densidad: <strong>{html_lib.escape(dly.get('density','balanced'))}</strong></p>
          <div class="cta-row"><button type="button" class="brand-btn btn-primary apply-dna-btn" data-dna-id="{did}" style="border-radius:{dcg.get('radius_control','8px')}">Aplicar ADN</button></div>
        </article>""")

    prov_html = "".join(
        f'<div class="prov-item"><strong>{html_lib.escape(p["axis"])}</strong> <span>({html_lib.escape(p["domain"])})</span>: {html_lib.escape(p["signal"])} → <code>{html_lib.escape(p["token_effect"])}</code></div>'
        for p in (active_dna.get("provenance") or [])
    )

    # 6 Symbol cards & 6 Kinetic cards
    symbol_cards_html = "".join(
        f"""<article class="sym-card brand-card" data-sym-style="{sid}">
          <div class="card-top"><span class="pill">{html_lib.escape(sname)}</span><span class="metrics">{sid}</span></div>
          <div class="sym-stage"><div class="sym-badge sym-style-{sid}" data-sym-preview="{sid}"></div></div>
          <div class="cta-row"><button type="button" class="brand-btn btn-primary apply-sym-btn" data-sym-style="{sid}">Aplicar Símbolo</button></div>
        </article>"""
        for sid, sname in SYMBOL_STYLES
    )
    kinetic_cards_html = "".join(
        f"""<article class="kin-card brand-card" data-kin-preset="{kid}">
          <div class="card-top"><span class="pill">{html_lib.escape(kname)}</span><span class="metrics">60fps GPU</span></div>
          <p class="meta">{html_lib.escape(kdesc)}</p>
          <div class="sym-stage"><div class="kin-box kinetic-{kid} is-playing"><div class="sym-badge sym-style-circle_seal k-mark" data-kin-preview="{kid}"></div></div></div>
          <div class="cta-row">
            <button type="button" class="brand-btn btn-primary apply-kin-btn" data-kin-preset="{kid}">Aplicar Kinetic</button>
            <button type="button" class="ctrl replay-one-kin-btn" title="Recargar esta animación">↻</button>
          </div>
        </article>"""
        for kid, kname, kdesc in KINETIC_PRESETS
    )

    page_title = title or f"Brand Studio PB19 — {copy['brand_display']} ({brand})"
    eco_options = "".join(f'<option value="{html_lib.escape(e["id"])}"{" selected" if e["id"] == sel_eco_id else ""}>{html_lib.escape(e["name"])}</option>' for e in ecos)
    font_options = "".join(f'<option value="{html_lib.escape(f["id"])}"{" selected" if f["id"] == sel_font_id else ""}>{html_lib.escape(f["display_family"])} + {html_lib.escape(f["body_family"])}</option>' for f in font_ecos)
    dna_options = "".join(f'<option value="{html_lib.escape(d["id"])}"{" selected" if d["id"] == sel_dna_id else ""}>{html_lib.escape(d["name"])}</option>' for d in dna_variants)
    init_layout = ly.get("layout_archetype", "asymmetric_editorial_7_5")
    layout_options = "".join(f'<option value="{lid}"{" selected" if lid == init_layout else ""}>{html_lib.escape(lname)}</option>' for lid, lname in LAYOUT_OPTIONS)
    init_mob_layout = "proof_first_top" if init_layout == "inverted_editorial_5_7" else ("hero_first_center" if init_layout == "monolith_centered_pillar" else "compact_above_fold")
    mobile_layout_options = "".join(f'<option value="{mid}"{" selected" if mid == init_mob_layout else ""}>{html_lib.escape(mname)}</option>' for mid, mname in MOBILE_LAYOUT_OPTIONS)
    strat_raw = str((active_dna.get("gradient_dna") or {}).get("strategy") or "aurora_mesh")
    _grad_map = {"abyssal_mesh": "aurora_mesh", "architectural_beam": "volumetric_beam", "solar_crown": "solar_horizon", "mineral_sheen": "orbital_halo", "prism_kinetic": "prism_ribbon", "editorial_horizon": "obsidian_architect"}
    init_grad = _grad_map.get(strat_raw, strat_raw if strat_raw in dict(GRADIENT_PRESETS) else "aurora_mesh")
    gradient_options = "".join(f'<option value="{gid}"{" selected" if gid == init_grad else ""}>{html_lib.escape(gname)}</option>' for gid, gname in GRADIENT_PRESETS)
    motion_arch = str(ki.get("motion_archetype") or "").lower()
    init_kin = "staggered_precision" if "swift" in motion_arch or "precision" in motion_arch else ("orbital_float" if "fluid" in motion_arch or "orbital" in motion_arch else "editorial_reveal")
    init_sym = "diamond_frame" if "swift" in motion_arch else ("squircle_badge" if cg.get("corner_shape") == "squircle" else "circle_seal")
    sym_options = "".join(f'<option value="{sid}"{" selected" if sid == init_sym else ""}>{html_lib.escape(sname)}</option>' for sid, sname in SYMBOL_STYLES)
    kin_options = "".join(f'<option value="{kid}"{" selected" if kid == init_kin else ""}>{html_lib.escape(kname)}</option>' for kid, kname, _ in KINETIC_PRESETS)

    payload_json = json.dumps({
        "brand": brand,
        "brandDisplay": copy["brand_display"],
        "initials": copy["initials"],
        "verticalSlug": vslug,
        "ecos": {e["id"]: e for e in ecos},
        "fontEcos": {f["id"]: f for f in font_ecos},
        "dnaVariants": {d["id"]: d for d in dna_variants},
        "selectedEco": sel_eco_id,
        "selectedFontEco": sel_font_id,
        "selectedDna": sel_dna_id,
        "selectedLayout": init_layout,
        "selectedMobileLayout": init_mob_layout,
        "selectedGrad": init_grad,
        "selectedSymbolStyle": init_sym,
        "selectedKinetic": init_kin,
        "kineticDelayMs": 450,
        "kineticDurationMs": 1400,
        "mobilePadY": 22,
        "mobilePadX": 16,
        "logoSizePx": 22,
        "iconSizePx": 42,
        "defaultMode": "dark",
        "symbolSvgRaw": sm.get("svg_mono") or "",
        "svgByUuid": svg_by_uuid,
    }, ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="es" data-theme="dark" data-layout-archetype="{html_lib.escape(init_layout)}" data-mobile-layout="{html_lib.escape(init_mob_layout)}" data-grad-preset="{html_lib.escape(init_grad)}" data-kinetic-preset="{html_lib.escape(init_kin)}" data-button-style="{html_lib.escape(cg.get('button_style','solid_bevel_glow'))}">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{html_lib.escape(page_title)}</title>
{''.join(google_links)}
<style>
  :root {{
    {_vars_css(init_vars)}
    --brand-radius-card: {cg.get('radius_card','16px')};
    --brand-radius-control: {cg.get('radius_control','10px')};
    --brand-radius-badge: {cg.get('radius_badge','999px')};
    --brand-corner-shape-card: {cg.get('corner_shape','squircle')};
    --brand-corner-shape-control: {cg.get('corner_shape','squircle')};
    --brand-space-section: {ly.get('space_section','clamp(4rem, 7vw, 6.5rem)')};
    --brand-card-padding: {ly.get('card_padding','1.5rem')};
    --brand-container-max: {ly.get('container_max','78rem')};
    --brand-prose-measure: {ly.get('prose_measure','66ch')};
    --brand-motion-hover: {ki.get('duration_hover','0.236s')};
    --brand-motion-reveal: {ki.get('duration_reveal','0.618s')};
    --brand-ease-primary: {ki.get('easing_reveal','cubic-bezier(0.16, 1, 0.3, 1)')};
    --kinetic-delay: 450ms;
    --kinetic-duration: 1400ms;
    --lp-mobile-pad-y: 22px;
    --lp-mobile-pad-x: 16px;
    --lp-logo-size: 22px;
    --lp-icon-size: 42px;
    --font-display: '{html_lib.escape(sel_font_obj["display_family"])}', {disp_gen};
    --font-body: '{html_lib.escape(sel_font_obj["body_family"])}', system-ui, sans-serif;
    --font-accent: '{html_lib.escape(sel_font_obj["accent_family"])}', {acc_gen};
    --display-weight: {sel_font_obj["display_weight"]};
    --display-tracking: {sel_font_obj["tracking_em"]:.3f}em;
    --hero-cols: {ly.get('hero_columns','7fr 5fr')};
    --preview-h: 62px;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: var(--brand-bg); color: var(--brand-text-body); font-family: var(--font-body); line-height: 1.6; }}
  body.achromatic-sim {{ filter: grayscale(1); }}
  h1, h2, h3, h4 {{ color: var(--brand-text); font-family: var(--font-display); font-weight: var(--display-weight); letter-spacing: var(--display-tracking); line-height: 1.12; text-wrap: balance; }}
  p {{ max-inline-size: var(--brand-prose-measure); }}
  a {{ color: var(--brand-primary); text-underline-offset: 0.22em; }}

  .studio-bar {{ position: sticky; top: 0; z-index: 50; background: color-mix(in oklch, var(--brand-bg) 90%, transparent); backdrop-filter: blur(12px); border-bottom: 1px solid var(--brand-border); padding: 10px 16px; }}
  .studio-inner {{ max-width: 1440px; margin: 0 auto; display: flex; flex-direction: column; gap: 8px; }}
  .studio-row {{ display: flex; flex-wrap: wrap; gap: 7px; align-items: center; justify-content: space-between; max-width: 100%; }}
  .studio-id {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
  .studio-title {{ font-family: var(--font-display); font-size: 16px; font-weight: 700; color: var(--brand-text); }}
  .mode-badge, .pill, .tag {{ font-size: 10px; font-weight: 700; padding: 3px 9px; border-radius: var(--brand-radius-badge); border: 1px solid var(--brand-border); color: var(--brand-muted); background: color-mix(in oklch, var(--brand-surface) 70%, transparent); }}
  .ctrl, .tab-pill {{ background: var(--brand-surface); color: var(--brand-text); border: 1px solid var(--brand-border); border-radius: var(--brand-radius-control); padding: 6px 10px; font-size: 12px; font-weight: 600; cursor: pointer; font-family: var(--font-body); max-width: 100%; transition: background-color var(--brand-motion-hover) var(--brand-ease-primary), border-color var(--brand-motion-hover) var(--brand-ease-primary); }}
  select.ctrl {{ max-width: min(100%, 240px); text-overflow: ellipsis; }}
  .ctrl-sm {{ max-width: 78px; cursor: text; }}
  .ctrl-input {{ min-width: 150px; cursor: text; }}
  .ctrl.active, .tab-pill.active {{ background: var(--brand-primary); color: var(--brand-on-primary); border-color: var(--brand-primary); }}
  .ctrl:focus-visible, .tab-pill:focus-visible, .brand-btn:focus-visible {{ outline: 2px solid var(--brand-accent); outline-offset: 2px; }}

  .view-nav {{ max-width: 1440px; margin: 12px auto 0; padding: 0 16px; display: flex; flex-wrap: wrap; gap: 6px; }}
  .view-panel {{ display: none; max-width: 1440px; margin: 0 auto; padding: 16px 16px 40px; }}
  .view-panel.is-active {{ display: block; }}
  html[data-active-view="all"] .view-panel {{ display: block; }}

  .brand-btn {{ display: inline-flex; align-items: center; justify-content: center; gap: 8px; min-height: 44px; padding: 10px 20px; font-size: 14px; font-weight: 700; font-family: var(--font-body); text-decoration: none; cursor: pointer; border-radius: var(--brand-radius-control); border: 1px solid transparent; transition: transform var(--brand-motion-hover) var(--brand-ease-primary), background-color var(--brand-motion-hover) var(--brand-ease-primary), box-shadow var(--brand-motion-hover) var(--brand-ease-primary); }}
  .brand-btn:hover {{ transform: translateY(-1px); }}
  .btn-primary {{ background: var(--brand-gradient-cta); color: var(--brand-on-primary); box-shadow: var(--brand-shadow-cta); }}
  .btn-accent {{ background: var(--brand-accent); color: var(--brand-on-accent); }}
  .btn-ghost {{ background: transparent; color: var(--brand-text); border-color: var(--brand-border); }}
  html[data-button-style="outlined_magnetic"] .btn-primary {{ background: transparent; color: var(--brand-primary); border: 2px solid var(--brand-primary); box-shadow: none; }}
  html[data-button-style="split_frame"] .btn-primary {{ background: var(--brand-surface-elevated); color: var(--brand-text); border: 1px solid var(--brand-primary); box-shadow: 4px 4px 0 var(--brand-primary); }}
  html[data-button-style="monolith_slab"] .btn-primary {{ background: var(--brand-primary); color: var(--brand-on-primary); box-shadow: none; letter-spacing: 0.02em; }}

  .brand-card {{ background: var(--brand-surface); border: 1px solid var(--brand-border); border-radius: var(--brand-radius-card); padding: var(--brand-card-padding); box-shadow: var(--brand-shadow-card), var(--brand-surface-highlight); }}
  .brand-card.selected, .eco-card.selected {{ border-color: var(--brand-primary); }}
  .landing-stage {{ position: relative; background: var(--brand-bg); border: 1px solid var(--brand-border); border-radius: var(--brand-radius-card); overflow: hidden; box-shadow: var(--brand-shadow-card); margin: 0 auto; transition: max-width var(--brand-motion-reveal) var(--brand-ease-primary); }}
  .landing-stage-bg {{ position: absolute; inset: -18%; pointer-events: none; z-index: 0; background: var(--brand-glow-radial), var(--brand-gradient-hero); will-change: transform; animation: bgDrift 18s ease-in-out infinite alternate; }}
  @keyframes bgDrift {{ 0% {{ transform: translate3d(-2%, -2%, 0) scale(1); }} 50% {{ transform: translate3d(2%, 1.5%, 0) scale(1.04); }} 100% {{ transform: translate3d(-1%, 2.5%, 0) scale(1.02); }} }}
  body.bg-static .landing-stage-bg {{ animation: none !important; transform: none !important; }}
  .landing-stage::before {{ content: ""; position: absolute; inset: 0; pointer-events: none; z-index: 1; opacity: 0.022; mix-blend-mode: overlay; background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='120' height='120'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='2' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E"); }}
  .landing-stage > *:not(.landing-stage-bg) {{ position: relative; z-index: 2; }}
  .landing-stage.is-mobile {{ max-width: 390px; }}
  .lp-wrap {{ max-width: var(--brand-container-max); margin: 0 auto; padding: 0 24px; }}
  .lp-header {{ display: flex; justify-content: space-between; align-items: center; gap: 14px; padding: 16px 24px; border-bottom: 1px solid var(--brand-border); background: color-mix(in oklch, var(--brand-surface) 72%, transparent); }}
  .lp-brand {{ display: flex; align-items: center; gap: 12px; color: var(--brand-text); min-width: 0; }}
  .lp-brand-title {{ font-family: var(--font-display); font-weight: var(--display-weight); letter-spacing: var(--display-tracking); font-size: var(--lp-logo-size, 22px); color: var(--brand-text); line-height: 1.05; overflow-wrap: anywhere; }}
  .lp-brand-svg svg {{ height: calc(var(--lp-logo-size, 22px) * 1.18); width: auto; max-width: 190px; display: block; }}
  .lp-brand-svg svg, .lp-brand-svg svg * {{ fill: var(--brand-text) !important; }}
  .lp-brand-svg img {{ height: calc(var(--lp-logo-size, 22px) * 1.18) !important; filter: url(#chromaTintText); }}
  .lp-nav {{ display: flex; gap: 18px; align-items: center; }}
  .lp-nav a {{ color: var(--brand-muted); text-decoration: none; font-size: 13px; font-weight: 600; }}
  .landing-stage.is-mobile .lp-nav {{ display: none; }}

  /* Symbol & Monogram 6 Styles (100% Live Chroma-Reactive + Scalable Icon Size) */
  .sym-badge {{ width: var(--lp-icon-size, 42px); height: var(--lp-icon-size, 42px); display: inline-flex; align-items: center; justify-content: center; font-family: var(--font-display); font-weight: 700; font-size: calc(var(--lp-icon-size, 42px) * 0.38); color: var(--brand-primary); flex-shrink: 0; transition: color var(--brand-motion-hover) var(--brand-ease-primary), border-color var(--brand-motion-hover) var(--brand-ease-primary), background var(--brand-motion-hover) var(--brand-ease-primary); }}
  .sym-badge svg {{ width: 72%; height: 72%; display: block; }}
  .sym-badge svg, .sym-badge svg * {{ fill: currentColor !important; stroke: none; }}
  .sym-badge img {{ width: 76%; height: 76%; object-fit: contain; display: block; filter: url(#chromaTintPrimary); }}
  .sym-style-bare_mono {{ background: transparent; color: var(--brand-primary); }}
  .sym-style-circle_seal {{ border-radius: 999px; border: 1.5px solid var(--brand-primary); color: var(--brand-primary); background: color-mix(in oklch, var(--brand-primary) 14%, var(--brand-surface)); box-shadow: inset 0 0 12px color-mix(in oklch, var(--brand-primary) 18%, transparent); }}
  .sym-style-squircle_badge {{ border-radius: 12px; background: var(--brand-gradient-cta); color: var(--brand-on-primary); box-shadow: var(--brand-shadow-cta); }}
  .sym-style-squircle_badge img, .sym-style-dual_tone_emblem img {{ filter: url(#chromaTintOnPrimary); }}
  .sym-style-diamond_frame {{ border-radius: 6px; border: 1.5px solid var(--brand-accent); color: var(--brand-accent); background: color-mix(in oklch, var(--brand-accent) 12%, var(--brand-surface)); transform: rotate(45deg); }}
  .sym-style-diamond_frame > * {{ transform: rotate(-45deg); }}
  .sym-style-diamond_frame img {{ filter: url(#chromaTintAccent); }}
  .sym-style-architectural_box {{ border-radius: 4px; border: 1.5px solid var(--brand-primary); color: var(--brand-text); background: var(--brand-surface-elevated); box-shadow: inset 0 1px 0 color-mix(in oklch, var(--brand-accent) 32%, transparent); }}
  .sym-style-architectural_box img {{ filter: url(#chromaTintText); }}
  .sym-style-dual_tone_emblem {{ border-radius: 12px; border: 1px solid color-mix(in oklch, var(--brand-accent) 55%, transparent); background: linear-gradient(135deg in oklch, var(--brand-primary) 0%, color-mix(in oklch, var(--brand-accent) 42%, var(--brand-primary)) 100%); color: var(--brand-on-primary); }}

  /* 6 Distinct Kinetic 60fps GPU-Only Choreographies (Hero + Proof + Pillars + Mark) */
  @keyframes kEditIn {{ 0% {{ opacity: 0; transform: translateY(30px); clip-path: inset(0 0 100% 0); }} 100% {{ opacity: 1; transform: none; clip-path: inset(0 0 0 0); }} }}
  @keyframes kStagIn {{ 0% {{ opacity: 0; transform: translateX(-34px); }} 100% {{ opacity: 1; transform: none; }} }}
  @keyframes kOrbIn {{ 0% {{ opacity: 0; transform: translateY(26px) rotate(-10deg) scale(0.92); }} 100% {{ opacity: 1; transform: none; }} }}
  @keyframes kMagIn {{ 0% {{ opacity: 0; transform: scale(0.80); }} 65% {{ opacity: 1; transform: scale(1.05); }} 100% {{ opacity: 1; transform: scale(1); }} }}
  @keyframes kSplitL {{ 0% {{ opacity: 0; transform: translateX(-38px); }} 100% {{ opacity: 1; transform: none; }} }}
  @keyframes kSplitR {{ 0% {{ opacity: 0; transform: translateX(38px); }} 100% {{ opacity: 1; transform: none; }} }}
  @keyframes kJewelIn {{ 0% {{ opacity: 0; transform: perspective(700px) rotateY(18deg) scale(0.90); }} 100% {{ opacity: 1; transform: none; }} }}
  @keyframes kBreath {{ 0%, 100% {{ transform: scale(1); }} 50% {{ transform: scale(1.09); }} }}
  @keyframes kStagger {{ 0%, 100% {{ transform: translateY(0); }} 50% {{ transform: translateY(-8px); }} }}
  @keyframes kFloat {{ 0%, 100% {{ transform: translateY(0) rotate(-3deg); }} 50% {{ transform: translateY(-10px) rotate(7deg); }} }}
  @keyframes kPulse {{ 0%, 100% {{ transform: scale(1); box-shadow: 0 0 0 0 color-mix(in oklch, var(--brand-primary) 55%, transparent); }} 50% {{ transform: scale(1.08); box-shadow: 0 0 0 14px transparent; }} }}
  @keyframes kCounter {{ 0%, 100% {{ transform: translateX(-6px) rotate(-4deg); }} 50% {{ transform: translateX(8px) rotate(4deg); }} }}
  @keyframes kShimmer {{ 0%, 100% {{ opacity: 1; transform: scale(1); filter: brightness(1); }} 50% {{ opacity: 0.65; transform: scale(1.08); filter: brightness(1.32); }} }}

  html[data-kinetic-preset="editorial_reveal"] .landing-stage.is-playing .lp-hero-copy {{ animation: kEditIn var(--kinetic-duration) var(--brand-ease-primary) var(--kinetic-delay) both; }}
  html[data-kinetic-preset="editorial_reveal"] .landing-stage.is-playing .lp-proof-card {{ animation: kEditIn var(--kinetic-duration) var(--brand-ease-primary) calc(var(--kinetic-delay) + 180ms) both; }}
  html[data-kinetic-preset="staggered_precision"] .landing-stage.is-playing .lp-hero-copy {{ animation: kStagIn var(--kinetic-duration) var(--brand-ease-primary) var(--kinetic-delay) both; }}
  html[data-kinetic-preset="staggered_precision"] .landing-stage.is-playing .lp-proof-card {{ animation: kStagIn var(--kinetic-duration) var(--brand-ease-primary) calc(var(--kinetic-delay) + 160ms) both; }}
  html[data-kinetic-preset="staggered_precision"] .landing-stage.is-playing .lp-pillars .brand-card {{ animation: kStagIn var(--kinetic-duration) var(--brand-ease-primary) calc(var(--kinetic-delay) + 300ms) both; }}
  html[data-kinetic-preset="orbital_float"] .landing-stage.is-playing .lp-hero-copy {{ animation: kOrbIn var(--kinetic-duration) var(--brand-ease-primary) var(--kinetic-delay) both; }}
  html[data-kinetic-preset="orbital_float"] .landing-stage.is-playing .lp-proof-card {{ animation: kOrbIn var(--kinetic-duration) var(--brand-ease-primary) calc(var(--kinetic-delay) + 180ms) both, kFloat calc(var(--kinetic-duration) * 3.0) ease-in-out calc(var(--kinetic-delay) + var(--kinetic-duration)) infinite; }}
  html[data-kinetic-preset="magnetic_pulse"] .landing-stage.is-playing .lp-hero-copy,
  html[data-kinetic-preset="magnetic_pulse"] .landing-stage.is-playing .lp-proof-card {{ animation: kMagIn var(--kinetic-duration) var(--brand-ease-primary) var(--kinetic-delay) both; }}
  html[data-kinetic-preset="magnetic_pulse"] .landing-stage.is-playing .lp-hero .btn-primary {{ animation: kPulse calc(var(--kinetic-duration) * 2.0) ease-in-out calc(var(--kinetic-delay) + var(--kinetic-duration)) infinite; }}
  html[data-kinetic-preset="counter_assemble"] .landing-stage.is-playing .lp-hero-copy {{ animation: kSplitL var(--kinetic-duration) var(--brand-ease-primary) var(--kinetic-delay) both; }}
  html[data-kinetic-preset="counter_assemble"] .landing-stage.is-playing .lp-proof-card {{ animation: kSplitR var(--kinetic-duration) var(--brand-ease-primary) var(--kinetic-delay) both; }}
  html[data-kinetic-preset="jewel_shimmer"] .landing-stage.is-playing .lp-hero-copy {{ animation: kJewelIn var(--kinetic-duration) var(--brand-ease-primary) var(--kinetic-delay) both; }}
  html[data-kinetic-preset="jewel_shimmer"] .landing-stage.is-playing .lp-proof-card {{ animation: kJewelIn var(--kinetic-duration) var(--brand-ease-primary) calc(var(--kinetic-delay) + 160ms) both; }}

  .kinetic-editorial_reveal.is-playing .k-mark {{ animation: kEditIn var(--kinetic-duration) var(--brand-ease-primary) var(--kinetic-delay) both, kBreath calc(var(--kinetic-duration) * 2.2) ease-in-out calc(var(--kinetic-delay) + var(--kinetic-duration)) infinite; }}
  .kinetic-staggered_precision.is-playing .k-mark {{ animation: kStagIn var(--kinetic-duration) var(--brand-ease-primary) var(--kinetic-delay) both, kStagger calc(var(--kinetic-duration) * 1.8) ease-in-out calc(var(--kinetic-delay) + var(--kinetic-duration)) infinite; }}
  .kinetic-orbital_float.is-playing .k-mark {{ animation: kOrbIn var(--kinetic-duration) var(--brand-ease-primary) var(--kinetic-delay) both, kFloat calc(var(--kinetic-duration) * 2.4) ease-in-out calc(var(--kinetic-delay) + var(--kinetic-duration)) infinite; }}
  .kinetic-magnetic_pulse.is-playing .k-mark {{ animation: kMagIn var(--kinetic-duration) var(--brand-ease-primary) var(--kinetic-delay) both, kPulse calc(var(--kinetic-duration) * 1.9) ease-in-out calc(var(--kinetic-delay) + var(--kinetic-duration)) infinite; }}
  .kinetic-counter_assemble.is-playing .k-mark {{ animation: kSplitL var(--kinetic-duration) var(--brand-ease-primary) var(--kinetic-delay) both, kCounter calc(var(--kinetic-duration) * 2.0) ease-in-out calc(var(--kinetic-delay) + var(--kinetic-duration)) infinite; }}
  .kinetic-jewel_shimmer.is-playing .k-mark {{ animation: kJewelIn var(--kinetic-duration) var(--brand-ease-primary) var(--kinetic-delay) both, kShimmer calc(var(--kinetic-duration) * 2.1) ease-in-out calc(var(--kinetic-delay) + var(--kinetic-duration)) infinite; }}
  body.no-loop .k-mark, body.no-loop .lp-hero-copy, body.no-loop .lp-proof-card, body.no-loop .lp-pillars .brand-card, body.no-loop .lp-hero .btn-primary {{ animation: none !important; opacity: 1 !important; transform: none !important; clip-path: none !important; }}

  /* Fullscreen & Hide Controls Mode */
  body.controls-hidden .studio-bar, body.controls-hidden .view-nav {{ display: none !important; }}
  body.controls-hidden .view-panel {{ max-width: 100%; padding: 0; }}
  body.controls-hidden .landing-stage {{ border-radius: 0; border: 0; }}
  .floating-dock {{ display: none; position: fixed; right: 16px; bottom: 16px; z-index: 80; gap: 6px; padding: 6px 8px; border-radius: 999px; background: color-mix(in oklch, var(--brand-surface) 92%, transparent); backdrop-filter: blur(12px); border: 1px solid var(--brand-border); box-shadow: var(--brand-shadow-card); }}
  body.controls-hidden .floating-dock {{ display: flex; }}

  /* 6 Independent Landing Layout Archetypes */
  .lp-hero {{ padding: var(--brand-space-section) 0; }}
  .lp-hero-grid {{ display: grid; grid-template-columns: var(--hero-cols); gap: 26px; align-items: center; }}
  .lp-hero-grid > *, .asym-grid > *, .method-box > * {{ min-width: 0; }}
  html[data-layout-archetype="asymmetric_editorial_7_5"] .lp-hero-grid {{ grid-template-columns: 7fr 5fr; }}
  html[data-layout-archetype="inverted_editorial_5_7"] .lp-hero-grid {{ grid-template-columns: 5fr 7fr; }}
  html[data-layout-archetype="inverted_editorial_5_7"] .lp-hero-copy {{ order: 2; }}
  html[data-layout-archetype="inverted_editorial_5_7"] .lp-proof-card {{ order: 1; }}
  html[data-layout-archetype="inverted_editorial_5_7"] .asym-grid {{ grid-template-columns: 1fr 1.35fr; }}
  html[data-layout-archetype="monolith_centered_pillar"] .lp-hero-grid {{ grid-template-columns: 1fr; text-align: center; justify-items: center; }}
  html[data-layout-archetype="monolith_centered_pillar"] .lp-hero-copy {{ display: flex; flex-direction: column; align-items: center; max-width: 48rem; }}
  html[data-layout-archetype="monolith_centered_pillar"] .lp-proof-card {{ width: min(100%, 44rem); text-align: left; }}
  html[data-layout-archetype="split_balanced_50_50"] .lp-hero-grid {{ grid-template-columns: 1fr 1fr; }}
  html[data-layout-archetype="split_balanced_50_50"] .asym-grid {{ grid-template-columns: 1fr 1fr; }}
  html[data-layout-archetype="bento_modular_3x2"] .lp-hero-grid {{ grid-template-columns: 1.15fr 0.85fr; }}
  html[data-layout-archetype="bento_modular_3x2"] .asym-grid {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
  html[data-layout-archetype="bento_modular_3x2"] .asym-stack {{ display: contents; }}
  html[data-layout-archetype="swiss_manifesto_stack"] .lp-hero-grid {{ grid-template-columns: 1fr; }}
  html[data-layout-archetype="swiss_manifesto_stack"] .asym-grid {{ grid-template-columns: 1fr; }}
  html[data-layout-archetype="swiss_manifesto_stack"] .method-box {{ grid-template-columns: 1fr; }}

  /* 6 Distinct Mobile Layouts + Custom Mobile Padding/Margin & Scale */
  .landing-stage.is-mobile .lp-wrap {{ padding: 0 var(--lp-mobile-pad-x, 16px); }}
  .landing-stage.is-mobile .lp-header {{ padding: 12px var(--lp-mobile-pad-x, 16px); flex-wrap: wrap; gap: 10px; }}
  .landing-stage.is-mobile .lp-hero {{ padding: var(--lp-mobile-pad-y, 22px) 0; }}
  .landing-stage.is-mobile .lp-pillars, .landing-stage.is-mobile .lp-method {{ padding: calc(var(--lp-mobile-pad-y, 22px) * 0.85) 0; }}
  .landing-stage.is-mobile .lp-hero h1 {{ font-size: clamp(1.65rem, 6vw, 2.2rem); margin-bottom: 10px; }}
  .landing-stage.is-mobile .lp-subtitle {{ font-size: 15px; margin-bottom: 14px; }}
  .landing-stage.is-mobile .lp-hero-grid, .landing-stage.is-mobile .asym-grid, .landing-stage.is-mobile .method-box {{ grid-template-columns: 1fr; gap: 14px; }}
  html[data-mobile-layout="hero_first_left"] .landing-stage.is-mobile .lp-hero-grid {{ text-align: left; }}
  html[data-mobile-layout="hero_first_center"] .landing-stage.is-mobile .lp-hero-grid {{ text-align: center; justify-items: center; }}
  html[data-mobile-layout="hero_first_center"] .landing-stage.is-mobile .lp-hero-copy {{ align-items: center; display: flex; flex-direction: column; }}
  html[data-mobile-layout="hero_first_center"] .landing-stage.is-mobile .cta-row {{ width: 100%; justify-content: center; }}
  html[data-mobile-layout="hero_first_center"] .landing-stage.is-mobile .cta-row .brand-btn {{ width: 100%; }}
  html[data-mobile-layout="proof_first_top"] .landing-stage.is-mobile .lp-proof-card {{ order: -1; }}
  html[data-mobile-layout="compact_above_fold"] .landing-stage.is-mobile .lp-hero {{ padding: max(12px, calc(var(--lp-mobile-pad-y, 22px) * 0.65)) 0; }}
  html[data-mobile-layout="compact_above_fold"] .landing-stage.is-mobile .lp-proof-card {{ padding: 12px; }}
  html[data-mobile-layout="header_centered_stack"] .landing-stage.is-mobile .lp-header {{ flex-direction: column; text-align: center; }}
  html[data-mobile-layout="header_centered_stack"] .landing-stage.is-mobile .lp-brand {{ justify-content: center; }}
  html[data-mobile-layout="header_centered_stack"] .landing-stage.is-mobile .lp-header .brand-btn {{ width: 100%; }}
  html[data-mobile-layout="editorial_tight"] .landing-stage.is-mobile .asym-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }}
  html[data-mobile-layout="editorial_tight"] .landing-stage.is-mobile .asym-stack {{ display: contents; }}
  .lp-hero h1 {{ font-size: clamp(2.1rem, 1.5rem + 2.4vw, 3.6rem); margin-bottom: 14px; }}
  .lp-hero h1 em {{ font-family: var(--font-accent); font-style: italic; color: var(--brand-accent); font-weight: 500; }}
  .lp-subtitle {{ font-size: 17px; color: var(--brand-text-body); margin-bottom: 22px; }}
  .cta-row {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }}
  .kpi-row {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin-top: 10px; }}
  .kpi-box {{ background: var(--brand-surface-elevated); border: 1px solid var(--brand-border); border-radius: var(--brand-radius-control); padding: 10px; }}
  .kpi-val {{ font-family: var(--font-display); font-size: 19px; font-weight: 700; color: var(--brand-text); font-variant-numeric: tabular-nums; }}
  .kpi-lbl {{ font-size: 11px; color: var(--brand-muted); }}

  .lp-pillars, .lp-method {{ padding: calc(var(--brand-space-section) * 0.65) 0; border-top: 1px solid var(--brand-border); }}
  .lp-pillars h2 {{ font-size: clamp(1.5rem, 1.2rem + 1.2vw, 2.2rem); margin-bottom: 18px; }}
  .asym-grid {{ display: grid; grid-template-columns: 1.35fr 1fr; gap: 16px; }}
  .asym-stack {{ display: flex; flex-direction: column; gap: 16px; }}
  .landing-stage.is-mobile .asym-grid, .landing-stage.is-mobile .method-box {{ grid-template-columns: 1fr; }}
  .method-box {{ background: var(--brand-surface-elevated); border: 1px solid var(--brand-border); border-radius: var(--brand-radius-card); padding: var(--brand-card-padding); display: grid; grid-template-columns: 1.2fr 1fr; gap: 20px; align-items: center; }}
  .pull-quote {{ font-family: var(--font-accent); font-style: italic; font-size: 19px; color: var(--brand-text); }}
  .demo-input {{ width: 100%; min-height: 44px; padding: 10px 12px; border-radius: var(--brand-radius-control); border: 1px solid var(--brand-border); background: var(--brand-bg); color: var(--brand-text); font-family: var(--font-body); margin-bottom: 10px; }}
  .lp-cta-band {{ margin: calc(var(--brand-space-section) * 0.45) 0; background: var(--brand-glow-radial), var(--brand-gradient-hero); border: 1px solid var(--brand-border); border-radius: var(--brand-radius-card); padding: calc(var(--brand-card-padding) * 1.3); display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 16px; }}
  .lp-footer {{ border-top: 1px solid var(--brand-border); padding: 20px 24px; background: var(--brand-surface); display: flex; flex-wrap: wrap; justify-content: space-between; gap: 12px; font-size: 13px; color: var(--brand-muted); }}

  .grid-cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 14px; }}
  .eco-card {{ background: var(--brand-surface); border: 1px solid var(--brand-border); border-radius: var(--brand-radius-card); padding: 14px; display: flex; flex-direction: column; gap: 10px; }}
  .eco-head, .card-head, .card-top {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }}
  .metrics {{ font-family: ui-monospace, monospace; font-size: 10px; color: var(--brand-muted); }}
  .mode-view {{ display: none; padding: 12px; flex-direction: column; gap: 10px; }}
  html[data-theme="dark"] .mode-view[data-mode="dark"], html[data-theme="light"] .mode-view[data-mode="light"] {{ display: flex; }}
  .sw-strip {{ display: flex; flex-wrap: wrap; gap: 5px; }}
  .sw-pill {{ display: inline-flex; align-items: center; gap: 4px; font-size: 10px; font-family: ui-monospace, monospace; padding: 3px 6px; border-radius: 6px; border: 1px solid; }}
  .sw-pill i {{ width: 10px; height: 10px; border-radius: 3px; display: inline-block; }}
  .font-card.is-hidden {{ display: none; }}
  .meta {{ font-size: 11px; color: var(--brand-muted); display: block; margin-top: 2px; }}
  .dl-link {{ font-size: 11px; color: var(--brand-muted); border: 1px solid var(--brand-border); border-radius: 6px; padding: 3px 8px; text-decoration: none; }}
  .svg-container {{ background: var(--brand-glow-radial), var(--brand-bg); border: 1px solid var(--brand-border); border-radius: var(--brand-radius-control); min-height: 80px; padding: 10px; display: flex; align-items: center; justify-content: center; overflow: hidden; margin: 8px 0; }}
  .svg-container svg {{ width: 100%; height: var(--preview-h); max-width: 100%; max-height: var(--preview-h); display: block; }}
  .svg-container svg, .svg-container svg * {{ fill: var(--brand-primary) !important; stroke: none; }}
  .live-img {{ max-width: 100%; max-height: var(--preview-h); width: auto; height: auto; display: block; object-fit: contain; filter: url(#chromaTintPrimary); }}
  .envato-adder {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 16px; }}
  .sym-stage {{ min-height: 86px; display: flex; align-items: center; justify-content: center; background: var(--brand-glow-radial), var(--brand-bg); border: 1px solid var(--brand-border); border-radius: var(--brand-radius-control); margin: 10px 0; }}
  .kinetic-controls-bar {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 16px; }}
  .range-lbl {{ display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--brand-text-body); }}
  .sym-stage .sym-badge {{ width: 54px; height: 54px; font-size: 20px; }}
  .prov-box {{ margin-top: 16px; display: grid; gap: 8px; }}
  .prov-item {{ font-size: 12px; color: var(--brand-text-body); padding: 8px 12px; background: var(--brand-surface); border: 1px solid var(--brand-border); border-radius: var(--brand-radius-control); }}

  .modal-backdrop {{ display: none; position: fixed; inset: 0; z-index: 90; background: rgba(0,0,0,0.65); align-items: center; justify-content: center; padding: 16px; }}
  .modal-backdrop.open {{ display: flex; }}
  .modal-card {{ width: min(760px, 100%); max-height: 88vh; overflow: auto; display: flex; flex-direction: column; gap: 12px; background: var(--brand-surface-elevated); }}
  .json-pre {{ background: var(--brand-bg); border: 1px solid var(--brand-border); border-radius: var(--brand-radius-control); padding: 12px; font-family: ui-monospace, monospace; font-size: 12px; white-space: pre-wrap; max-height: 48vh; overflow: auto; color: var(--brand-text-body); }}

  @media (max-width: 768px) {{
    .studio-bar {{ position: static; }}
    .lp-nav {{ display: none; }}
    .lp-header {{ flex-wrap: wrap; gap: 10px; padding: 12px var(--lp-mobile-pad-x, 16px); }}
    .lp-header .brand-btn {{ padding: 8px 14px; font-size: 13px; min-height: 38px; }}
    .lp-hero-grid, .asym-grid, .method-box, .kpi-row, .grid-cards {{ grid-template-columns: 1fr !important; text-align: left; }}
    .lp-wrap {{ padding: 0 var(--lp-mobile-pad-x, 16px); }}
  }}
  @supports (corner-shape: round) {{
    .brand-card, .surface-card, .eco-card, .landing-stage {{ corner-shape: var(--brand-corner-shape-card, squircle); }}
    .brand-btn, .ctrl, .tab-pill, .demo-input {{ corner-shape: var(--brand-corner-shape-control, squircle); }}
  }}
  @media (prefers-reduced-motion: reduce) {{
    *, *::before, *::after {{ transition-duration: 0.01ms !important; animation-duration: 0.01ms !important; }}
  }}
</style>
</head>
<body>
<svg width="0" height="0" aria-hidden="true" style="position:absolute;pointer-events:none">
  <defs>
    <filter id="chromaTintPrimary" color-interpolation-filters="sRGB"><feFlood id="floodPrimary" flood-color="{init_vars['--brand-primary']}" result="c"/><feComposite in="c" in2="SourceAlpha" operator="in"/></filter>
    <filter id="chromaTintText" color-interpolation-filters="sRGB"><feFlood id="floodText" flood-color="{init_vars['--brand-text']}" result="c"/><feComposite in="c" in2="SourceAlpha" operator="in"/></filter>
    <filter id="chromaTintOnPrimary" color-interpolation-filters="sRGB"><feFlood id="floodOnPrimary" flood-color="{init_vars['--brand-on-primary']}" result="c"/><feComposite in="c" in2="SourceAlpha" operator="in"/></filter>
    <filter id="chromaTintAccent" color-interpolation-filters="sRGB"><feFlood id="floodAccent" flood-color="{init_vars['--brand-accent']}" result="c"/><feComposite in="c" in2="SourceAlpha" operator="in"/></filter>
  </defs>
</svg>
<header class="studio-bar">
  <div class="studio-inner">
    <div class="studio-row">
      <div class="studio-id">
        <span class="studio-title">{html_lib.escape(copy['brand_display'])}</span>
        <span class="mode-badge">{mode_badge}</span>
        <span class="pill" id="dnaSummaryPill">{html_lib.escape(cg.get('corner_shape','squircle'))} · {html_lib.escape(ly.get('layout_archetype',''))}</span>
      </div>
      <div class="studio-row">
        <input id="liveText" class="ctrl ctrl-input" type="text" placeholder="Probar texto..." aria-label="Texto de prueba" />
        <button id="applyLiveBtn" class="ctrl active" type="button">Probar</button>
        <input id="monogramInput" class="ctrl ctrl-sm" type="text" maxlength="3" value="{html_lib.escape(copy['initials'])}" aria-label="Iniciales del monograma" title="Iniciales del monograma" />
        <button id="logoModeBtn" class="ctrl" type="button">Logo: Fuente Display</button>
        <button id="replayKineticBtn" class="ctrl" type="button" title="Recargar animación Kinetic">↻ Recargar Animación</button>
        <button id="bgMotionToggleBtn" class="ctrl active" type="button" title="Fondo atmosférico vivo">Fondo Vivo: ON</button>
        <button id="loopToggleBtn" class="ctrl active" type="button">Loop: ON</button>
        <button id="themeToggleBtn" class="ctrl" type="button">Modo: DARK</button>
        <button id="viewportToggleBtn" class="ctrl" type="button">Vista: 1440px</button>
        <button id="achromBtn" class="ctrl" type="button">C=0</button>
        <button id="hideControlsBtn" class="ctrl" type="button" title="Ocultar barra de controles (tecla H)">Ocultar Controles</button>
        <button id="fullscreenBtn" class="ctrl" type="button" title="Pantalla completa">Pantalla Completa</button>
        <button id="exportJsonBtn" class="ctrl active" type="button">Exportar JSON</button>
      </div>
    </div>
    <div class="studio-row">
      <select id="ecoSelect" class="ctrl" aria-label="Chroma (6 mundos)">{eco_options}</select>
      <select id="fontEcoSelect" class="ctrl" aria-label="Fuentes (6 mundos)">{font_options}</select>
      <select id="dnaSelect" class="ctrl" aria-label="ADN Oráculo (6 variantes)">{dna_options}</select>
      <select id="layoutSelect" class="ctrl" aria-label="Disposición Desktop (6)">{layout_options}</select>
      <select id="mobileLayoutSelect" class="ctrl" aria-label="Disposición Mobile (6)">{mobile_layout_options}</select>
      <select id="gradientSelect" class="ctrl" aria-label="Fondo Vivo (6)">{gradient_options}</select>
      <select id="symbolSelect" class="ctrl" aria-label="Símbolo (6 estilos)">{sym_options}</select>
      <select id="kineticSelect" class="ctrl" aria-label="Kinetic (6 presets)">{kin_options}</select>
    </div>
    <div class="studio-row">
      <label class="range-lbl">Pad Y Mobile: <input id="mobilePadYInput" type="range" min="10" max="64" step="2" value="22" /> <strong id="mobilePadYVal">22px</strong></label>
      <label class="range-lbl">Pad X Mobile: <input id="mobilePadXInput" type="range" min="10" max="28" step="2" value="16" /> <strong id="mobilePadXVal">16px</strong></label>
      <label class="range-lbl">Logo: <input id="logoSizeInput" type="range" min="16" max="44" step="1" value="22" /> <strong id="logoSizeVal">22px</strong></label>
      <label class="range-lbl">Ícono: <input id="iconSizeInput" type="range" min="28" max="68" step="2" value="42" /> <strong id="iconSizeVal">42px</strong></label>
    </div>
  </div>
</header>

<nav class="view-nav" aria-label="Secciones del estudio">
  <button type="button" class="tab-pill active" data-view-tab="landing">Landing Real</button>
  <button type="button" class="tab-pill" data-view-tab="chroma">Chroma ({len(ecos)})</button>
  <button type="button" class="tab-pill" data-view-tab="fonts">Fuentes &amp; Envato ({len(font_ecos)})</button>
  <button type="button" class="tab-pill" data-view-tab="dna">ADN Oráculo ({len(dna_variants)})</button>
  <button type="button" class="tab-pill" data-view-tab="symbol">Símbolo (6)</button>
  <button type="button" class="tab-pill" data-view-tab="kinetic">Kinetic (6)</button>
  <button type="button" class="tab-pill" data-view-tab="all">Vista Completa</button>
</nav>

<section class="view-panel is-active" id="panel-landing" data-panel="landing">
  <div class="landing-stage is-playing" id="landingStage">
    <div class="landing-stage-bg" aria-hidden="true"></div>
    <header class="lp-header">
      <div class="lp-brand">
        <div class="kinetic-staggered_precision is-playing" id="lpKineticWrap"><div class="sym-badge sym-style-circle_seal k-mark" id="lpSymbolBadge"></div></div>
        <span class="lp-brand-title" id="lpBrandTitle">{html_lib.escape(copy['brand_display'])}</span>
        <span class="lp-brand-svg" id="lpBrandSvg" style="display:none"></span>
      </div>
      <nav class="lp-nav" aria-label="Navegación de ejemplo"><a href="#lp-pillars">Arquitectura</a><a href="#lp-method">Método</a><a href="#lp-cta">Diagnóstico</a></nav>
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
          <aside class="lp-proof-card brand-card">
            <div class="card-top"><span class="pill" id="activeEcoBadge">{html_lib.escape(sel_eco_obj['name'])}</span><span class="metrics" id="activeFontBadge">{html_lib.escape(sel_font_obj['display_family'])} + {html_lib.escape(sel_font_obj['body_family'])}</span></div>
            <h3>Sistema verificable desde el primer pantallazo</h3>
            <p>Contraste AAA en prosa, elevación por luminancia real y morfología 8D calibrada para {html_lib.escape(copy['brand_display'])}.</p>
            <div class="kpi-row">
              <div class="kpi-box"><div class="kpi-val">AAA</div><div class="kpi-lbl">Lectura &ge; 12:1</div></div>
              <div class="kpi-box"><div class="kpi-val">60fps</div><div class="kpi-lbl" id="activeKinBadge">staggered_precision</div></div>
              <div class="kpi-box"><div class="kpi-val">CLS 0</div><div class="kpi-lbl">WOFF2 Local</div></div>
            </div>
          </aside>
        </div>
      </section>
      <section class="lp-pillars" id="lp-pillars">
        <h2>Pilares de arquitectura y percepción</h2>
        <div class="asym-grid">
          <article class="brand-card"><span class="pill">Pilar rector</span><h3>{html_lib.escape(copy['pillars'][0]['title'])}</h3><p>{html_lib.escape(copy['pillars'][0]['desc'])}</p></article>
          <div class="asym-stack">
            <article class="brand-card"><h3>{html_lib.escape(copy['pillars'][1]['title'])}</h3><p>{html_lib.escape(copy['pillars'][1]['desc'])}</p></article>
            <article class="brand-card"><h3>{html_lib.escape(copy['pillars'][2]['title'])}</h3><p>{html_lib.escape(copy['pillars'][2]['desc'])}</p></article>
          </div>
        </div>
      </section>
      <section class="lp-method" id="lp-method">
        <div class="method-box">
          <blockquote class="pull-quote">&ldquo;{html_lib.escape(copy['quote'])}&rdquo;</blockquote>
          <div>
            <input class="demo-input" type="email" placeholder="nombre@empresa.com" aria-label="Correo de prueba" />
            <div class="cta-row"><button type="button" class="brand-btn btn-primary">Confirmar</button><button type="button" class="brand-btn btn-accent">Acento</button></div>
          </div>
        </div>
      </section>
      <section class="lp-cta-band" id="lp-cta">
        <div><h2>Convierte tu identidad en un sistema vivo</h2><p>Exporta tu combinación definitiva y aplícala con <code>orchesbrand --apply-selection</code>.</p></div>
        <button type="button" class="brand-btn btn-primary" id="lpExportBtn">Exportar JSON definitivo →</button>
      </section>
    </div>
    <footer class="lp-footer">
      <div><strong>{html_lib.escape(copy['brand_display'])}</strong> · PB19 Studio</div>
      <div id="lpFooterMeta"></div>
    </footer>
  </div>
</section>

<section class="view-panel" id="panel-chroma" data-panel="chroma"><div class="grid-cards">{''.join(chroma_cards_html)}</div></section>

<section class="view-panel" id="panel-fonts" data-panel="fonts">
  <div class="brand-card envato-adder">
    <strong>Agregar fuente de Envato en vivo:</strong>
    <input id="customEnvatoUrl" class="ctrl ctrl-input" type="text" placeholder="https://app.envato.com/fonts/... o UUID" aria-label="URL o UUID de Envato" />
    <select id="customEnvatoRole" class="ctrl" aria-label="Rol de la fuente"><option value="logo">Para Logo (Título)</option><option value="monogram">Para Monograma (Iniciales)</option><option value="both">Para Ambos (Logo + Monograma)</option></select>
    <button id="addEnvatoBtn" class="ctrl active" type="button">Agregar y Previsualizar</button>
  </div>
  <div class="grid-cards" style="margin-bottom:16px">{''.join(wp_cards_html)}</div>
  {f'<div class="view-nav" style="padding:0;margin-bottom:12px">{eco_tabs_html}</div>' if env_cards_html else ''}
  <div class="grid-cards" id="envatoFontsGrid">{''.join(env_cards_html) if env_cards_html else '<p>Pega una URL de Envato arriba para previsualizar en vivo.</p>'}</div>
</section>

<section class="view-panel" id="panel-dna" data-panel="dna">
  <div class="grid-cards">{''.join(dna_cards_html)}</div>
  {f'<div class="prov-box">{prov_html}</div>' if prov_html else ''}
</section>

<section class="view-panel" id="panel-symbol" data-panel="symbol"><div class="grid-cards">{symbol_cards_html}</div></section>
<section class="view-panel" id="panel-kinetic" data-panel="kinetic">
  <div class="brand-card kinetic-controls-bar">
    <button type="button" class="brand-btn btn-primary" id="replayKineticTabBtn">↻ Recargar Animaciones</button>
    <label class="range-lbl">Espera inicial: <input id="kineticDelayInput" type="range" min="0" max="2000" step="50" value="450" /> <strong id="kineticDelayVal">450ms</strong></label>
    <label class="range-lbl">Duración: <input id="kineticDurationInput" type="range" min="400" max="3000" step="50" value="1400" /> <strong id="kineticDurationVal">1400ms</strong></label>
  </div>
  <div class="grid-cards">{kinetic_cards_html}</div>
</section>

<div class="floating-dock" id="floatingStudioDock">
  <button type="button" class="ctrl active" id="showControlsBtn">Mostrar Controles (H)</button>
  <button type="button" class="ctrl" id="floatReplayBtn">↻ Animar</button>
  <button type="button" class="ctrl" id="floatFsBtn">Pantalla Completa</button>
</div>

<div class="modal-backdrop" id="exportModal" role="dialog" aria-modal="true" aria-labelledby="exportTitle">
  <div class="brand-card modal-card">
    <div class="card-top"><h3 id="exportTitle">brand_selection.json definitivo</h3><button type="button" class="ctrl" id="closeModalBtn">Cerrar</button></div>
    <p class="meta">Guarda este JSON y ejecútalo con: <code>orchesbrand --apply-selection brand_selection.json --output-dir &lt;ws&gt;/brand [--astro-repo &lt;ruta&gt;]</code></p>
    <pre class="json-pre" id="exportJsonPre"></pre>
    <div class="cta-row">
      <button type="button" class="brand-btn btn-primary" id="copyJsonBtn">Copiar JSON</button>
      <button type="button" class="brand-btn btn-accent" id="downloadJsonBtn">Descargar brand_selection.json</button>
    </div>
  </div>
</div>

<script>
const STUDIO = {payload_json};
const STATE = {{
  ecoId: STUDIO.selectedEco,
  fontEcoId: STUDIO.selectedFontEco,
  dnaId: STUDIO.selectedDna,
  layoutArchetype: STUDIO.selectedLayout || 'asymmetric_editorial_7_5',
  mobileLayout: STUDIO.selectedMobileLayout || 'compact_above_fold',
  gradPreset: STUDIO.selectedGrad || 'aurora_mesh',
  bgAnimated: true,
  symbolStyle: STUDIO.selectedSymbolStyle,
  kineticPreset: STUDIO.selectedKinetic,
  kineticDelayMs: STUDIO.kineticDelayMs ?? 450,
  kineticDurationMs: STUDIO.kineticDurationMs ?? 1400,
  mobilePadY: STUDIO.mobilePadY ?? 22,
  mobilePadX: STUDIO.mobilePadX ?? 16,
  logoSizePx: STUDIO.logoSizePx ?? 22,
  iconSizePx: STUDIO.iconSizePx ?? 42,
  mode: STUDIO.defaultMode || 'dark',
  logoSource: 'display_web',
  logoText: STUDIO.brandDisplay,
  monogramInitials: STUDIO.initials,
  customLogoEnvato: null,
  customMonogramEnvato: null,
  loopOn: true,
}};
const ORIG_SVG = new Map();

function buildGradientExpression(preset, isDark) {{
  const gp = isDark ? 30 : 18;
  const g2 = Math.round(gp * 0.72);
  const g3 = Math.round(gp * 0.45);
  const stop = (v, p, pos) => `color-mix(in oklch, ${{v}} ${{p}}%, transparent) ${{pos}}`;
  const glow = (v, p, anc, shp='ellipse 115% 75%') =>
    `radial-gradient(${{shp}} at ${{anc}}, ${{stop(v, p, '0%')}}, ${{stop(v, Math.round(p*0.74), '14%')}}, ${{stop(v, Math.round(p*0.48), '30%')}}, ${{stop(v, Math.round(p*0.24), '50%')}}, ${{stop(v, Math.round(p*0.08), '70%')}}, transparent 100%)`;
  if (preset === 'volumetric_beam') return `${{glow('var(--brand-primary)', gp, '16% 6%')}}, ${{glow('var(--brand-accent)', g3, '88% 18%')}}`;
  if (preset === 'solar_horizon') return `${{glow('var(--brand-accent)', gp, '50% 0%')}}, ${{glow('var(--brand-primary)', g2, '50% 42%')}}`;
  if (preset === 'orbital_halo') return `${{glow('var(--brand-primary)', gp, '50% 24%', 'circle')}}, ${{glow('var(--brand-accent)', g2, '50% 24%', 'ellipse 120% 70%')}}`;
  if (preset === 'prism_ribbon') return `${{glow('var(--brand-accent)', g2, '20% 18%')}}, ${{glow('var(--brand-primary)', gp, '80% 14%')}}, ${{glow('var(--brand-secondary)', g3, '50% 85%')}}`;
  if (preset === 'obsidian_architect') return `${{glow('var(--brand-primary)', g2, '50% 0%')}}, ${{glow('var(--brand-accent)', Math.round(g3*0.8), '86% 90%')}}`;
  return `${{glow('var(--brand-primary)', gp, '18% 12%')}}, ${{glow('var(--brand-accent)', g2, '84% 78%')}}`;
}}

function buildSelectionPayload() {{
  const eco = STUDIO.ecos[STATE.ecoId] || Object.values(STUDIO.ecos)[0];
  const fEco = STUDIO.fontEcos[STATE.fontEcoId] || Object.values(STUDIO.fontEcos)[0];
  const dna = STUDIO.dnaVariants[STATE.dnaId] || Object.values(STUDIO.dnaVariants)[0];
  const slugifyFont = s => '@fontsource-variable/' + String(s || '').trim().toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  return {{
    $schema: "orchesbrand-selection/v2",
    brand: STUDIO.brand,
    vertical_slug: STUDIO.verticalSlug,
    chroma: {{ ecosystem_id: eco.id, ecosystem_name: eco.name, mode: STATE.mode }},
    typography: {{
      ecosystem_id: fEco.id,
      display_web: fEco.display_family,
      body_web: fEco.body_family,
      logo_source: STATE.logoSource,
      logo_text: STATE.logoText,
      logo_envato_url: (STATE.customLogoEnvato && STATE.customLogoEnvato.url) || fEco.logo_url || "",
      monogram_initials: STATE.monogramInitials,
      monogram_envato_url: (STATE.customMonogramEnvato && STATE.customMonogramEnvato.url) || fEco.monogram_url || "",
    }},
    required_fontsource_packages: Array.from(new Set([slugifyFont(fEco.display_family), slugifyFont(fEco.body_family)])),
    morphology: {{
      dna_variant_id: dna.id,
      corner_shape: dna.corner_geometry.corner_shape,
      radius_card: dna.corner_geometry.radius_card,
      radius_control: dna.corner_geometry.radius_control,
      button_style: dna.corner_geometry.button_style,
      layout_archetype: STATE.layoutArchetype,
    }},
    layout: {{ archetype: STATE.layoutArchetype, desktop_archetype: STATE.layoutArchetype, mobile_archetype: STATE.mobileLayout }},
    mobile: {{ pad_y_px: STATE.mobilePadY, pad_x_px: STATE.mobilePadX }},
    branding_scale: {{ logo_size_px: STATE.logoSizePx, icon_size_px: STATE.iconSizePx }},
    gradient: {{ preset: STATE.gradPreset, animated: STATE.bgAnimated }},
    symbol: {{ style: STATE.symbolStyle, initials: STATE.monogramInitials }},
    kinetic: {{ preset: STATE.kineticPreset, loop: STATE.loopOn, delay_ms: STATE.kineticDelayMs, duration_ms: STATE.kineticDurationMs }},
  }};
}}

function renderMonogramContent(targetEl, useEnvatoMonogram) {{
  if (!targetEl) return;
  if (STUDIO.symbolSvgRaw && !STATE.customMonogramEnvato) {{
    targetEl.innerHTML = STUDIO.symbolSvgRaw;
    return;
  }}
  if (useEnvatoMonogram && STATE.customMonogramEnvato && STATE.customMonogramEnvato.uuid) {{
    const img = document.createElement('img');
    img.alt = STATE.monogramInitials;
    img.style.cssText = 'width:76%;height:76%;object-fit:contain;display:block;';
    img.src = 'https://elements.envato.com/font-preview.svg?' + new URLSearchParams({{ itemUuid: STATE.customMonogramEnvato.uuid, text: STATE.monogramInitials, typed: '1' }}).toString();
    targetEl.replaceChildren(img);
    return;
  }}
  targetEl.textContent = STATE.monogramInitials || STUDIO.initials;
}}

function applyStudioState(syncLayoutFromDna) {{
  const eco = STUDIO.ecos[STATE.ecoId] || Object.values(STUDIO.ecos)[0];
  const fEco = STUDIO.fontEcos[STATE.fontEcoId] || Object.values(STUDIO.fontEcos)[0];
  const dna = STUDIO.dnaVariants[STATE.dnaId] || Object.values(STUDIO.dnaVariants)[0];
  if (!eco || !fEco || !dna) return;

  document.documentElement.setAttribute('data-theme', STATE.mode);
  const vars = eco[STATE.mode] || eco.dark || eco.light || {{}};
  Object.entries(vars).forEach(([k, v]) => document.documentElement.style.setProperty(k, v));

  // Sync live SVG <feFlood> tint filters so Envato <img>s take active Chroma colors
  const setFlood = (id, col) => {{ const f = document.getElementById(id); if (f && col) f.setAttribute('flood-color', col); }};
  setFlood('floodPrimary', vars['--brand-primary']);
  setFlood('floodText', vars['--brand-text']);
  setFlood('floodOnPrimary', vars['--brand-on-primary']);
  setFlood('floodAccent', vars['--brand-accent']);

  // Apply ADN Oráculo DNA + independent Layout + Kinetic timing live
  const cg = dna.corner_geometry || {{}};
  const el = dna.elevation_and_light || {{}};
  const gr = dna.gradient_dna || {{}};
  const ly = dna.layout_and_spacing || {{}};
  if (syncLayoutFromDna && ly.layout_archetype) STATE.layoutArchetype = ly.layout_archetype;
  document.documentElement.setAttribute('data-layout-archetype', STATE.layoutArchetype || 'asymmetric_editorial_7_5');
  document.documentElement.setAttribute('data-mobile-layout', STATE.mobileLayout || 'compact_above_fold');
  document.documentElement.setAttribute('data-grad-preset', STATE.gradPreset || 'aurora_mesh');
  document.documentElement.setAttribute('data-kinetic-preset', STATE.kineticPreset || 'editorial_reveal');
  document.documentElement.setAttribute('data-button-style', cg.button_style || 'solid_bevel_glow');
  document.documentElement.style.setProperty('--brand-radius-card', cg.radius_card || '16px');
  document.documentElement.style.setProperty('--brand-radius-control', cg.radius_control || '10px');
  document.documentElement.style.setProperty('--brand-corner-shape-card', cg.corner_shape || 'squircle');
  document.documentElement.style.setProperty('--brand-corner-shape-control', cg.corner_shape || 'squircle');
  document.documentElement.style.setProperty('--hero-cols', ly.hero_columns || '7fr 5fr');
  document.documentElement.style.setProperty('--brand-space-section', ly.space_section || 'clamp(4rem, 7vw, 6.5rem)');
  document.documentElement.style.setProperty('--brand-card-padding', ly.card_padding || '1.5rem');
  document.documentElement.style.setProperty('--brand-gradient-hero', gr['hero_gradient_' + STATE.mode] || vars['--brand-gradient-hero']);
  document.documentElement.style.setProperty('--brand-gradient-cta', gr['cta_gradient_' + STATE.mode] || vars['--brand-gradient-cta']);
  document.documentElement.style.setProperty('--brand-glow-radial', buildGradientExpression(STATE.gradPreset, STATE.mode === 'dark'));
  document.documentElement.style.setProperty('--brand-shadow-card', el['shadow_card_' + STATE.mode] || vars['--brand-shadow-card']);
  document.documentElement.style.setProperty('--kinetic-delay', `${{STATE.kineticDelayMs}}ms`);
  document.documentElement.style.setProperty('--kinetic-duration', `${{STATE.kineticDurationMs}}ms`);
  document.documentElement.style.setProperty('--lp-mobile-pad-y', `${{STATE.mobilePadY}}px`);
  document.documentElement.style.setProperty('--lp-mobile-pad-x', `${{STATE.mobilePadX}}px`);
  document.documentElement.style.setProperty('--lp-logo-size', `${{STATE.logoSizePx}}px`);
  document.documentElement.style.setProperty('--lp-icon-size', `${{STATE.iconSizePx}}px`);

  // Apply Typography live (including Header Brand Title!)
  const dispGen = ['source serif 4','literata','eb garamond','bodoni moda','spectral','bitter','brygada 1918'].includes(fEco.display_family.toLowerCase()) ? 'serif' : 'system-ui, sans-serif';
  const accGen = ['source serif 4','literata','eb garamond','bodoni moda','spectral','bitter','brygada 1918'].includes(fEco.accent_family.toLowerCase()) ? 'serif' : 'system-ui, sans-serif';
  document.documentElement.style.setProperty('--font-display', `'${{fEco.display_family}}', ${{dispGen}}`);
  document.documentElement.style.setProperty('--font-body', `'${{fEco.body_family}}', system-ui, sans-serif`);
  document.documentElement.style.setProperty('--font-accent', `'${{fEco.accent_family}}', ${{accGen}}`);
  document.documentElement.style.setProperty('--display-weight', String(fEco.display_weight || 700));
  document.documentElement.style.setProperty('--display-tracking', `${{(fEco.tracking_em || -0.022).toFixed(3)}}em`);

  // Header Logo mode (Display Web Font vs Envato SVG)
  const titleEl = document.getElementById('lpBrandTitle');
  const svgEl = document.getElementById('lpBrandSvg');
  if (titleEl && svgEl) {{
    titleEl.textContent = STATE.logoText;
    const logoUuid = (STATE.customLogoEnvato && STATE.customLogoEnvato.uuid) || fEco.logo_uuid || '';
    if (STATE.logoSource === 'envato_svg' && logoUuid) {{
      titleEl.style.display = 'none';
      svgEl.style.display = 'inline-block';
      if (STUDIO.svgByUuid[logoUuid] && STATE.logoText === STUDIO.brandDisplay) {{
        svgEl.innerHTML = STUDIO.svgByUuid[logoUuid];
      }} else {{
        const img = document.createElement('img');
        img.alt = STATE.logoText;
        img.style.cssText = 'height:26px;width:auto;max-width:180px;display:block;';
        img.src = 'https://elements.envato.com/font-preview.svg?' + new URLSearchParams({{ itemUuid: logoUuid, text: STATE.logoText, typed: '1' }}).toString();
        svgEl.replaceChildren(img);
      }}
    }} else {{
      svgEl.style.display = 'none';
      titleEl.style.display = 'inline-block';
    }}
  }}

  // Symbol & Kinetic in Header + Preview tabs
  const lpSym = document.getElementById('lpSymbolBadge');
  if (lpSym) {{
    lpSym.className = `sym-badge sym-style-${{STATE.symbolStyle}} k-mark`;
    renderMonogramContent(lpSym, true);
  }}
  const lpKin = document.getElementById('lpKineticWrap');
  if (lpKin) lpKin.className = `kinetic-${{STATE.kineticPreset}} is-playing`;
  document.querySelectorAll('[data-sym-preview]').forEach(el => renderMonogramContent(el, true));
  document.querySelectorAll('[data-kin-preview]').forEach(el => {{
    el.className = `sym-badge sym-style-${{STATE.symbolStyle}} k-mark`;
    renderMonogramContent(el, true);
  }});

  // Sync selects & labels
  const s = (id, val) => {{ const e = document.getElementById(id); if (e && e.value !== val) e.value = val; }};
  s('ecoSelect', STATE.ecoId); s('fontEcoSelect', STATE.fontEcoId); s('dnaSelect', STATE.dnaId);
  s('layoutSelect', STATE.layoutArchetype); s('mobileLayoutSelect', STATE.mobileLayout);
  s('gradientSelect', STATE.gradPreset); s('symbolSelect', STATE.symbolStyle); s('kineticSelect', STATE.kineticPreset);
  const tb = document.getElementById('themeToggleBtn'); if (tb) tb.textContent = 'Modo: ' + STATE.mode.toUpperCase();
  const lb = document.getElementById('logoModeBtn'); if (lb) lb.textContent = STATE.logoSource === 'envato_svg' ? 'Logo: Envato SVG' : 'Logo: Fuente Display';
  const pill = document.getElementById('dnaSummaryPill'); if (pill) pill.textContent = `${{cg.corner_shape}} · ${{cg.button_style}} · ${{STATE.layoutArchetype}}`;
  const eb = document.getElementById('activeEcoBadge'); if (eb) eb.textContent = eco.name;
  const fb = document.getElementById('activeFontBadge'); if (fb) fb.textContent = `${{fEco.display_family}} + ${{fEco.body_family}}`;
  const kb = document.getElementById('activeKinBadge'); if (kb) kb.textContent = `${{STATE.kineticPreset}} (${{STATE.kineticDelayMs}}ms / ${{STATE.kineticDurationMs}}ms)`;
  const fm = document.getElementById('lpFooterMeta'); if (fm) fm.textContent = `Color: ${{eco.name}} · Fuentes: ${{fEco.display_family}} + ${{fEco.body_family}} · Layout: ${{STATE.layoutArchetype}}`;

  document.querySelectorAll('.eco-card').forEach(c => c.classList.toggle('selected', c.getAttribute('data-eco-id') === eco.id));
  document.querySelectorAll('.dna-card').forEach(c => c.classList.toggle('selected', c.getAttribute('data-dna-id') === dna.id));
}}

function replayKineticAnimations() {{
  const targets = [document.getElementById('landingStage'), document.getElementById('lpKineticWrap'), ...document.querySelectorAll('.kin-box')].filter(Boolean);
  targets.forEach(el => el.classList.remove('is-playing'));
  void document.body.offsetWidth;
  targets.forEach(el => el.classList.add('is-playing'));
}}

function switchView(v) {{
  document.documentElement.setAttribute('data-active-view', v);
  document.querySelectorAll('.tab-pill[data-view-tab]').forEach(b => b.classList.toggle('active', b.getAttribute('data-view-tab') === v));
  document.querySelectorAll('.view-panel').forEach(p => p.classList.toggle('is-active', v === 'all' || p.getAttribute('data-panel') === v));
}}

document.addEventListener('DOMContentLoaded', () => {{
  document.querySelectorAll('.svg-container[data-uuid]').forEach(el => ORIG_SVG.set(el, el.innerHTML));
  document.getElementById('ecoSelect')?.addEventListener('change', e => {{ STATE.ecoId = e.target.value; applyStudioState(false); }});
  document.getElementById('fontEcoSelect')?.addEventListener('change', e => {{ STATE.fontEcoId = e.target.value; applyStudioState(false); }});
  document.getElementById('dnaSelect')?.addEventListener('change', e => {{ STATE.dnaId = e.target.value; applyStudioState(true); }});
  const setViewportMobile = isMob => {{
    document.getElementById('landingStage')?.classList.toggle('is-mobile', isMob);
    const b = document.getElementById('viewportToggleBtn');
    if (b) b.textContent = isMob ? 'Vista: 390px' : 'Vista: 1440px';
  }};
  const setControlsHidden = hide => {{
    document.body.classList.toggle('controls-hidden', hide);
    const b = document.getElementById('hideControlsBtn');
    if (b) b.textContent = hide ? 'Mostrar Controles' : 'Ocultar Controles';
  }};
  const toggleFullscreen = () => {{
    if (!document.fullscreenElement) {{
      document.documentElement.requestFullscreen?.().catch(() => {{}});
    }} else {{
      document.exitFullscreen?.().catch(() => {{}});
    }}
  }};
  document.getElementById('hideControlsBtn')?.addEventListener('click', () => setControlsHidden(!document.body.classList.contains('controls-hidden')));
  document.getElementById('showControlsBtn')?.addEventListener('click', () => setControlsHidden(false));
  document.getElementById('floatReplayBtn')?.addEventListener('click', replayKineticAnimations);
  document.getElementById('fullscreenBtn')?.addEventListener('click', toggleFullscreen);
  document.getElementById('floatFsBtn')?.addEventListener('click', toggleFullscreen);
  document.addEventListener('fullscreenchange', () => {{
    const isFs = Boolean(document.fullscreenElement);
    setControlsHidden(isFs);
    const lbl = isFs ? 'Salir Pantalla Completa' : 'Pantalla Completa';
    const b1 = document.getElementById('fullscreenBtn'); if (b1) b1.textContent = lbl;
    const b2 = document.getElementById('floatFsBtn'); if (b2) b2.textContent = lbl;
  }});
  document.addEventListener('keydown', e => {{
    if (['INPUT', 'SELECT', 'TEXTAREA'].includes(document.activeElement?.tagName || '')) return;
    if (e.key === 'h' || e.key === 'H') setControlsHidden(!document.body.classList.contains('controls-hidden'));
    if (e.key === 'Escape' && document.body.classList.contains('controls-hidden') && !document.fullscreenElement) setControlsHidden(false);
  }});
  document.querySelectorAll('.replay-one-kin-btn').forEach(b => b.addEventListener('click', () => {{
    const box = b.closest('.kin-card')?.querySelector('.kin-box');
    if (!box) return;
    box.classList.remove('is-playing');
    void box.offsetWidth;
    box.classList.add('is-playing');
  }}));

  document.getElementById('layoutSelect')?.addEventListener('change', e => {{ STATE.layoutArchetype = e.target.value; applyStudioState(false); setViewportMobile(false); }});
  document.getElementById('mobileLayoutSelect')?.addEventListener('change', e => {{ STATE.mobileLayout = e.target.value; applyStudioState(false); setViewportMobile(true); }});
  document.getElementById('gradientSelect')?.addEventListener('change', e => {{ STATE.gradPreset = e.target.value; applyStudioState(false); }});
  document.getElementById('bgMotionToggleBtn')?.addEventListener('click', () => {{
    STATE.bgAnimated = !document.body.classList.toggle('bg-static');
    const b = document.getElementById('bgMotionToggleBtn');
    if (b) {{ b.textContent = STATE.bgAnimated ? 'Fondo Vivo: ON' : 'Fondo Vivo: OFF'; b.classList.toggle('active', STATE.bgAnimated); }}
  }});
  const bindRange = (id, lblId, key, autoMob) => document.getElementById(id)?.addEventListener('input', e => {{
    STATE[key] = parseInt(e.target.value || '16', 10);
    const l = document.getElementById(lblId); if (l) l.textContent = `${{STATE[key]}}px`;
    applyStudioState(false);
    if (autoMob) setViewportMobile(true);
  }});
  bindRange('mobilePadYInput', 'mobilePadYVal', 'mobilePadY', true);
  bindRange('mobilePadXInput', 'mobilePadXVal', 'mobilePadX', true);
  bindRange('logoSizeInput', 'logoSizeVal', 'logoSizePx', false);
  bindRange('iconSizeInput', 'iconSizeVal', 'iconSizePx', false);
  document.getElementById('symbolSelect')?.addEventListener('change', e => {{ STATE.symbolStyle = e.target.value; applyStudioState(false); }});
  document.getElementById('kineticSelect')?.addEventListener('change', e => {{ STATE.kineticPreset = e.target.value; applyStudioState(false); replayKineticAnimations(); }});
  document.getElementById('replayKineticBtn')?.addEventListener('click', replayKineticAnimations);
  document.getElementById('replayKineticTabBtn')?.addEventListener('click', replayKineticAnimations);
  document.getElementById('kineticDelayInput')?.addEventListener('input', e => {{
    STATE.kineticDelayMs = Math.max(0, parseInt(e.target.value || '450', 10));
    const lbl = document.getElementById('kineticDelayVal'); if (lbl) lbl.textContent = `${{STATE.kineticDelayMs}}ms`;
    applyStudioState(false);
  }});
  document.getElementById('kineticDurationInput')?.addEventListener('input', e => {{
    STATE.kineticDurationMs = Math.max(200, parseInt(e.target.value || '1400', 10));
    const lbl = document.getElementById('kineticDurationVal'); if (lbl) lbl.textContent = `${{STATE.kineticDurationMs}}ms`;
    applyStudioState(false);
  }});
  document.getElementById('monogramInput')?.addEventListener('input', e => {{ STATE.monogramInitials = (e.target.value || STUDIO.initials).toUpperCase(); applyStudioState(false); }});
  document.getElementById('logoModeBtn')?.addEventListener('click', () => {{ STATE.logoSource = STATE.logoSource === 'display_web' ? 'envato_svg' : 'display_web'; applyStudioState(false); }});
  document.getElementById('loopToggleBtn')?.addEventListener('click', () => {{
    STATE.loopOn = !document.body.classList.toggle('no-loop');
    const b = document.getElementById('loopToggleBtn');
    if (b) {{ b.textContent = STATE.loopOn ? 'Loop: ON' : 'Loop: OFF'; b.classList.toggle('active', STATE.loopOn); }}
  }});
  document.getElementById('themeToggleBtn')?.addEventListener('click', () => {{ STATE.mode = STATE.mode === 'dark' ? 'light' : 'dark'; applyStudioState(false); }});
  document.getElementById('achromBtn')?.addEventListener('click', () => document.getElementById('achromBtn')?.classList.toggle('active', document.body.classList.toggle('achromatic-sim')));
  document.getElementById('viewportToggleBtn')?.addEventListener('click', () => {{
    const mob = document.getElementById('landingStage')?.classList.toggle('is-mobile');
    const b = document.getElementById('viewportToggleBtn');
    if (b) b.textContent = mob ? 'Vista: 390px' : 'Vista: 1440px';
  }});

  document.querySelectorAll('.tab-pill[data-view-tab]').forEach(btn => btn.addEventListener('click', () => switchView(btn.getAttribute('data-view-tab') || 'landing')));
  document.querySelectorAll('.apply-eco-btn').forEach(b => b.addEventListener('click', () => {{ STATE.ecoId = b.getAttribute('data-eco-id'); applyStudioState(false); switchView('landing'); }}));
  document.querySelectorAll('.apply-font-btn').forEach(b => b.addEventListener('click', () => {{ STATE.fontEcoId = b.getAttribute('data-font-eco'); applyStudioState(false); switchView('landing'); }}));
  document.querySelectorAll('.apply-dna-btn').forEach(b => b.addEventListener('click', () => {{ STATE.dnaId = b.getAttribute('data-dna-id'); applyStudioState(true); switchView('landing'); }}));
  document.querySelectorAll('.apply-sym-btn').forEach(b => b.addEventListener('click', () => {{ STATE.symbolStyle = b.getAttribute('data-sym-style'); applyStudioState(false); switchView('landing'); }}));
  document.querySelectorAll('.apply-kin-btn').forEach(b => b.addEventListener('click', () => {{ STATE.kineticPreset = b.getAttribute('data-kin-preset'); applyStudioState(false); replayKineticAnimations(); switchView('landing'); }}));

  const bindAssign = btn => btn.addEventListener('click', () => {{
    const role = btn.getAttribute('data-role');
    const info = {{ uuid: btn.getAttribute('data-uuid'), name: btn.getAttribute('data-name'), url: btn.getAttribute('data-url') }};
    if (role === 'logo') {{ STATE.customLogoEnvato = info; STATE.logoSource = 'envato_svg'; }}
    else if (role === 'monogram') {{ STATE.customMonogramEnvato = info; }}
    else {{ STATE.customLogoEnvato = info; STATE.customMonogramEnvato = info; STATE.logoSource = 'envato_svg'; }}
    applyStudioState(false); switchView('landing');
  }});
  document.querySelectorAll('.assign-envato-btn').forEach(bindAssign);

  // Live Custom Envato URL/UUID loader (inspired by baiosfera/brandfont)
  document.getElementById('addEnvatoBtn')?.addEventListener('click', () => {{
    const raw = (document.getElementById('customEnvatoUrl')?.value || '').trim();
    const role = document.getElementById('customEnvatoRole')?.value || 'both';
    const m = raw.match(/([0-9a-f]{{8}}-[0-9a-f]{{4}}-[0-9a-f]{{4}}-[0-9a-f]{{4}}-[0-9a-f]{{12}})/i);
    if (!m) return;
    const uuid = m[1].toLowerCase();
    const url = raw.startsWith('http') ? raw : `https://app.envato.com/fonts/${{uuid}}`;
    const sampleTxt = role === 'monogram' ? STATE.monogramInitials : STATE.logoText;
    const card = document.createElement('article');
    card.className = 'font-card brand-card';
    card.dataset.ecoId = 'custom';
    card.innerHTML = `<div class="card-head"><div><h3><a href="${{url}}" target="_blank" rel="noopener">Envato Custom (${{uuid.slice(0,8)}}) ↗</a></h3><span class="meta">Agregada en vivo · ${{role}}</span></div></div><div class="svg-container" data-uuid="${{uuid}}"><img class="live-img" alt="${{sampleTxt}}" src="https://elements.envato.com/font-preview.svg?itemUuid=${{uuid}}&text=${{encodeURIComponent(sampleTxt)}}&typed=1" /></div><div class="cta-row"><button type="button" class="ctrl assign-envato-btn" data-role="logo" data-uuid="${{uuid}}" data-name="Custom" data-url="${{url}}">Usar como Logo</button><button type="button" class="ctrl assign-envato-btn" data-role="monogram" data-uuid="${{uuid}}" data-name="Custom" data-url="${{url}}">Usar como Monograma</button><button type="button" class="ctrl assign-envato-btn" data-role="both" data-uuid="${{uuid}}" data-name="Custom" data-url="${{url}}">Usar en Ambos</button></div>`;
    card.querySelectorAll('.assign-envato-btn').forEach(bindAssign);
    document.getElementById('envatoFontsGrid')?.prepend(card);
    if (role === 'logo') {{ STATE.customLogoEnvato = {{ uuid, name: 'Custom', url }}; STATE.logoSource = 'envato_svg'; }}
    else if (role === 'monogram') {{ STATE.customMonogramEnvato = {{ uuid, name: 'Custom', url }}; }}
    else {{ STATE.customLogoEnvato = {{ uuid, name: 'Custom', url }}; STATE.customMonogramEnvato = {{ uuid, name: 'Custom', url }}; STATE.logoSource = 'envato_svg'; }}
    applyStudioState(false);
  }});

  document.querySelectorAll('.tab-pill[data-eco-filter]').forEach(btn => btn.addEventListener('click', () => {{
    const f = btn.getAttribute('data-eco-filter') || 'all';
    document.querySelectorAll('.tab-pill[data-eco-filter]').forEach(b => b.classList.toggle('active', b === btn));
    document.querySelectorAll('.font-card').forEach(c => c.classList.toggle('is-hidden', f !== 'all' && c.getAttribute('data-eco-id') !== f));
  }}));

  const runLiveText = () => {{
    const txt = (document.getElementById('liveText')?.value || '').trim();
    if (!txt) return;
    STATE.logoText = txt;
    document.querySelectorAll('.wp-headline').forEach(el => {{ el.textContent = txt; }});
    document.querySelectorAll('.svg-container[data-uuid]').forEach(el => {{
      const u = el.getAttribute('data-uuid'); if (!u) return;
      const img = document.createElement('img'); img.className = 'live-img'; img.alt = txt;
      img.onerror = () => {{ if (ORIG_SVG.has(el)) el.innerHTML = ORIG_SVG.get(el); }};
      img.src = 'https://elements.envato.com/font-preview.svg?' + new URLSearchParams({{ itemUuid: u, text: txt, typed: '1' }}).toString();
      el.replaceChildren(img);
    }});
    applyStudioState(false);
  }};
  document.getElementById('applyLiveBtn')?.addEventListener('click', runLiveText);
  document.getElementById('liveText')?.addEventListener('keydown', e => {{ if (e.key === 'Enter') runLiveText(); }});

  const openExport = () => {{
    const pre = document.getElementById('exportJsonPre');
    if (pre) pre.textContent = JSON.stringify(buildSelectionPayload(), null, 2);
    document.getElementById('exportModal')?.classList.add('open');
  }};
  document.getElementById('exportJsonBtn')?.addEventListener('click', openExport);
  document.getElementById('lpExportBtn')?.addEventListener('click', openExport);
  document.getElementById('closeModalBtn')?.addEventListener('click', () => document.getElementById('exportModal')?.classList.remove('open'));
  document.getElementById('copyJsonBtn')?.addEventListener('click', () => {{
    const txt = document.getElementById('exportJsonPre')?.textContent || '';
    navigator.clipboard?.writeText(txt).catch(() => {{}});
  }});
  document.getElementById('downloadJsonBtn')?.addEventListener('click', () => {{
    const txt = document.getElementById('exportJsonPre')?.textContent || '';
    const slug = String(STUDIO.verticalSlug || STUDIO.brand || 'brand').toLowerCase().replace(/[^a-z0-9_-]+/g, '_').replace(/^_+|_+$/g, '') || 'brand';
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([txt], {{ type: 'application/json' }}));
    a.download = `brand_selection_${{slug}}.json`;
    a.click();
  }});

  applyStudioState(false);
}});
</script>
</body>
</html>"""


def run_unit_tests() -> int:
    print(f"Running brand_preview v{ENGINE_VERSION} 6x6x6x6x6 + Headless Chrome E2E tests...")
    with tempfile.TemporaryDirectory(prefix="brand_preview_v2_test_") as tmp:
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
        dna_vars = compile_design_dna_variants(sig_a, brand_seed="AURELIUS")
        cm = {
            "brand": "AURELIUS", "vertical_slug": "aurelius", "selected_ecosystem_id": "eco_1", "recommended_mode": "dark",
            "design_dna": dna_vars[0], "design_dna_variants": dna_vars,
            "ecosystems": [
                {
                    "id": f"eco_{i}", "name": f"Mundo {i}", "recommended_mode": "dark" if i % 2 else "light", "color_strategy": "Committed",
                    "themes": {
                        "dark": {"background": {"hex": f"#0{i}0a0c"}, "surface": {"hex": "#12181c"}, "surface_elevated": {"hex": "#1c2429"}, "primary": {"hex": f"#{i}a766e"}, "on_primary": {"hex": "#ffffff"}, "accent": {"hex": "#e7c89a"}, "on_accent": {"hex": "#0a0a0a"}, "text_primary": {"hex": "#eff4f5"}, "text_body": {"hex": "#e2eaec"}, "text_muted": {"hex": "#97a6ab"}},
                        "light": {"background": {"hex": "#f5f8f8"}, "surface": {"hex": "#e8eff0"}, "surface_elevated": {"hex": "#ffffff"}, "primary": {"hex": f"#{i}a5b55"}, "on_primary": {"hex": "#ffffff"}, "accent": {"hex": "#9a4604"}, "on_accent": {"hex": "#ffffff"}, "text_primary": {"hex": "#0b1214"}, "text_body": {"hex": "#141e21"}, "text_muted": {"hex": "#4a575b"}},
                    },
                }
                for i in range(1, 7)
            ],
        }
        fm = {
            "brand": "AURELIUS", "selected_ecosystem_id": "eco-1",
            "candidate_ecosystems": [
                {"id": f"eco-{i}", "name": f"Font {i}", "scale_ratio": 1.333, "web_pair": {"display_family": fam, "body_family": bfam}, "workbench_presets": {"font_weight": "700", "letter_spacing_em": -0.022}}
                for i, (fam, bfam) in enumerate([("Source Serif 4", "Hanken Grotesk"), ("Bricolage Grotesque", "Schibsted Grotesk"), ("Bodoni Moda", "Albert Sans"), ("Literata", "Work Sans"), ("Archivo", "Manrope"), ("Piazzolla", "Sora")], 1)
            ],
        }
        html_out = render_unified_preview_html(cm, fm, output_dir=tp)
        assert "transition: all" not in html_out and "bg-clip-text" not in html_out
        assert "Plus Jakarta Sans" not in html_out and "Space Grotesk" not in html_out
        assert html_out.count('class="eco-card') == 6
        assert html_out.count('class="dna-card') == 6
        assert html_out.count('class="sym-card') == 6
        assert html_out.count('class="kin-card') == 6
        assert 'id="layoutSelect"' in html_out and 'value="bento_modular_3x2"' in html_out
        assert 'id="replayKineticBtn"' in html_out and 'id="kineticDelayInput"' in html_out and 'id="kineticDurationInput"' in html_out
        assert 'value="both"' in html_out and 'id="chromaTintPrimary"' in html_out
        assert 'data-theme="dark"' in html_out

        if shutil.which("node"):
            for i, s_body in enumerate(re.findall(r"<script[^>]*>(.*?)</script>", html_out, re.S)):
                js_f = tp / f"chk_{i}.js"
                js_f.write_text(s_body, encoding="utf-8")
                res = subprocess.run(["node", "--check", str(js_f)], capture_output=True, text=True)
                assert res.returncode == 0, f"JS syntax error: {res.stderr}"

        chrome_bin = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
        if chrome_bin:
            probe = """<script>
window.addEventListener('error', e => { window.__ERRS = (window.__ERRS || []).concat([String(e.message)]); });
window.addEventListener('DOMContentLoaded', () => {
  setTimeout(() => {
    const out = { errs: window.__ERRS || [] };
    document.getElementById('ecoSelect').value = 'eco_2';
    document.getElementById('ecoSelect').dispatchEvent(new Event('change'));
    document.getElementById('fontEcoSelect').value = 'eco-2';
    document.getElementById('fontEcoSelect').dispatchEvent(new Event('change'));
    document.getElementById('dnaSelect').value = 'dna_2_venus_magnet';
    document.getElementById('dnaSelect').dispatchEvent(new Event('change'));
    document.getElementById('layoutSelect').value = 'bento_modular_3x2';
    document.getElementById('layoutSelect').dispatchEvent(new Event('change'));
    document.getElementById('mobileLayoutSelect').value = 'proof_first_top';
    document.getElementById('mobileLayoutSelect').dispatchEvent(new Event('change'));
    document.getElementById('gradientSelect').value = 'prism_ribbon';
    document.getElementById('gradientSelect').dispatchEvent(new Event('change'));
    document.getElementById('mobilePadYInput').value = '16';
    document.getElementById('mobilePadYInput').dispatchEvent(new Event('input'));
    document.getElementById('logoSizeInput').value = '28';
    document.getElementById('logoSizeInput').dispatchEvent(new Event('input'));
    document.getElementById('iconSizeInput').value = '50';
    document.getElementById('iconSizeInput').dispatchEvent(new Event('input'));
    document.getElementById('symbolSelect').value = 'squircle_badge';
    document.getElementById('symbolSelect').dispatchEvent(new Event('change'));
    document.getElementById('kineticSelect').value = 'editorial_reveal';
    document.getElementById('kineticSelect').dispatchEvent(new Event('change'));
    out.animEdit = getComputedStyle(document.querySelector('.lp-hero-copy')).animationName;
    document.getElementById('kineticSelect').value = 'orbital_float';
    document.getElementById('kineticSelect').dispatchEvent(new Event('change'));
    out.animOrbital = getComputedStyle(document.querySelector('.lp-hero-copy')).animationName;
    document.getElementById('kineticSelect').value = 'magnetic_pulse';
    document.getElementById('kineticSelect').dispatchEvent(new Event('change'));
    out.animMag = getComputedStyle(document.querySelector('.lp-hero-copy')).animationName;
    document.getElementById('hideControlsBtn').click();
    out.controlsHidden = document.body.classList.contains('controls-hidden');
    document.getElementById('showControlsBtn').click();
    document.getElementById('kineticSelect').value = 'orbital_float';
    document.getElementById('kineticSelect').dispatchEvent(new Event('change'));
    document.getElementById('kineticDelayInput').value = '700';
    document.getElementById('kineticDelayInput').dispatchEvent(new Event('input'));
    document.getElementById('kineticDurationInput').value = '1850';
    document.getElementById('kineticDurationInput').dispatchEvent(new Event('input'));
    document.getElementById('replayKineticBtn').click();
    document.getElementById('monogramInput').value = 'AU';
    document.getElementById('monogramInput').dispatchEvent(new Event('input'));
    document.getElementById('customEnvatoRole').value = 'both';
    document.getElementById('customEnvatoUrl').value = 'https://app.envato.com/fonts/3bf72a6c-f550-4ad0-8503-2724a09ab234';
    document.getElementById('addEnvatoBtn').click();
    const addedImg = document.querySelector('#envatoFontsGrid .live-img');
    out.addedImgSrc = addedImg ? addedImg.getAttribute('src') : '';
    document.querySelectorAll('img.live-img').forEach(im => im.removeAttribute('src'));
    document.getElementById('exportJsonBtn').click();
    out.exported = JSON.parse(document.getElementById('exportJsonPre').textContent);
    out.layout = document.documentElement.getAttribute('data-layout-archetype');
    out.theme = document.documentElement.getAttribute('data-theme');
    out.h1Font = getComputedStyle(document.querySelector('.lp-hero h1')).fontFamily;
    out.titleFont = getComputedStyle(document.getElementById('lpBrandTitle')).fontFamily;
    const pre = document.createElement('pre'); pre.id = '__E2E__'; pre.textContent = JSON.stringify(out);
    document.body.appendChild(pre);
  }, 80);
});
</script>"""
            f_e2e = tp / "e2e.html"
            f_e2e.write_text(html_out.replace("</body>", probe + "</body>"), encoding="utf-8")
            dom = subprocess.check_output([chrome_bin, "--headless=new", "--no-sandbox", "--disable-gpu", "--virtual-time-budget=2000", "--dump-dom", f"file://{f_e2e}"], text=True, timeout=30)
            e2e = json.loads(html_lib.unescape(re.search(r'<pre id="__E2E__">(.*?)</pre>', dom, re.S).group(1)))
            assert e2e["errs"] == [], f"JS errors: {e2e['errs']}"
            assert e2e["animEdit"] != e2e["animOrbital"] and e2e["animOrbital"] != e2e["animMag"], f"Kinetic presets must produce distinct animations: {e2e}"
            assert e2e["controlsHidden"] is True
            assert e2e["theme"] == "dark"
            assert e2e["layout"] == "bento_modular_3x2"
            assert e2e["exported"]["chroma"]["ecosystem_id"] == "eco_2"
            assert e2e["exported"]["chroma"]["mode"] == "dark"
            assert e2e["exported"]["typography"]["ecosystem_id"] == "eco-2"
            assert e2e["exported"]["morphology"]["dna_variant_id"] == "dna_2_venus_magnet"
            assert e2e["exported"]["layout"]["desktop_archetype"] == "bento_modular_3x2"
            assert e2e["exported"]["layout"]["mobile_archetype"] == "proof_first_top"
            assert e2e["exported"]["mobile"]["pad_y_px"] == 16
            assert e2e["exported"]["branding_scale"]["logo_size_px"] == 28
            assert e2e["exported"]["branding_scale"]["icon_size_px"] == 50
            assert e2e["exported"]["gradient"]["preset"] == "prism_ribbon"
            assert e2e["exported"]["symbol"]["style"] == "squircle_badge"
            assert e2e["exported"]["symbol"]["initials"] == "AU"
            assert e2e["exported"]["kinetic"]["preset"] == "orbital_float"
            assert e2e["exported"]["kinetic"]["delay_ms"] == 700
            assert e2e["exported"]["kinetic"]["duration_ms"] == 1850
            assert "3bf72a6c-f550-4ad0-8503-2724a09ab234" in e2e["addedImgSrc"]
            assert "3bf72a6c-f550-4ad0-8503-2724a09ab234" in e2e["exported"]["typography"]["logo_envato_url"]
            assert "3bf72a6c-f550-4ad0-8503-2724a09ab234" in e2e["exported"]["typography"]["monogram_envato_url"]
    print(f"✅ BRAND_PREVIEW v{ENGINE_VERSION} UNIT + HEADLESS CHROME E2E TESTS PASSED (6x6x6x6x6 + live Envato URL + brand_selection.json)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Unified PB19 6x6x6x6x6 Brand Studio Preview v{ENGINE_VERSION}")
    parser.add_argument("--chroma", type=Path, default=None)
    parser.add_argument("--font", type=Path, default=None)
    parser.add_argument("--envato-manifest", type=Path, default=None)
    parser.add_argument("--symbol-manifest", type=Path, default=None)
    parser.add_argument("--brandbook", type=Path, default=None)
    parser.add_argument("--vertical-json", type=Path, default=None)
    parser.add_argument("--brief", type=Path, default=None)
    parser.add_argument("--brand", default="")
    parser.add_argument("--title", default="")
    parser.add_argument("--output", "-o", type=Path, default=None)
    parser.add_argument("--test", action="store_true")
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
    sm = _load(args.symbol_manifest)
    bb = _load(args.brandbook)
    vd = _load(args.vertical_json)
    brief_txt = args.brief.read_text(encoding="utf-8", errors="replace") if (args.brief and args.brief.is_file()) else ""
    if cm and args.brand and not cm.get("brand"):
        cm["brand"] = args.brand

    if args.output:
        out_p = args.output.resolve()
    else:
        raw_slug = (vd or {}).get("vertical_slug") or (cm or {}).get("vertical_slug") or args.brand or (cm or {}).get("brand") or (fm or {}).get("brand") or "brand"
        safe_slug = re.sub(r"[^a-z0-9_-]+", "_", str(raw_slug).lower()).strip("_") or "brand"
        out_p = Path(f"./preview_{safe_slug}.html").resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)
    prev_dir = args.envato_manifest.resolve().parent if (args.envato_manifest and args.envato_manifest.is_file()) else None
    html_out = render_unified_preview_html(
        chroma_manifest=cm, font_manifest=fm, envato_items=ev, brandbook=bb,
        vertical_data=vd, symbol_manifest=sm, output_dir=out_p.parent, previews_dir=prev_dir, title=args.title,
        brief_text=brief_txt,
    )
    out_p.write_text(html_out, encoding="utf-8")
    print(f"✅ Unified PB19 preview written to {out_p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
