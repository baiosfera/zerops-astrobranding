#!/usr/bin/env python3
"""
oraculo_morphology.py — 8-Domain Metaphysical Visual DNA Engine (v1.0).
Zero-dependency deterministic compiler that translates Oráculo 8-domain signatures
(Astrology, Sacred Geometry, Human Design, BaZi, TCM, Numerology, Kabbalah Zmanim,
and Shadbala Kinetics) into unique corner geometry, light/shadow vectors, OKLCH
gradient grammars, landing layout archetypes, typography bias, and W3C DTCG 2025.10
composite tokens.

Strictly opt-in: when `has_oraculo=False`, derives clean PB19 morphology solely
from `vertical_archetype` + `surface_geometry_override` with zero metaphysical leakage.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


ENGINE_VERSION = "3.0"

_SIGN_MAP = {
    "aries": "Aries", "tauro": "Taurus", "taurus": "Taurus", "géminis": "Gemini",
    "geminis": "Gemini", "gemini": "Gemini", "cáncer": "Cancer", "cancer": "Cancer",
    "leo": "Leo", "virgo": "Virgo", "libra": "Libra", "escorpio": "Scorpio",
    "scorpio": "Scorpio", "sagitario": "Sagittarius", "sagittarius": "Sagittarius",
    "capricornio": "Capricorn", "capricorn": "Capricorn", "acuario": "Aquarius",
    "aquarius": "Aquarius", "piscis": "Pisces", "pisces": "Pisces",
}

_SIGN_ELEMENT = {
    "Aries": "Fire", "Leo": "Fire", "Sagittarius": "Fire",
    "Taurus": "Earth", "Virgo": "Earth", "Capricorn": "Earth",
    "Gemini": "Air", "Libra": "Air", "Aquarius": "Air",
    "Cancer": "Water", "Scorpio": "Water", "Pisces": "Water",
}

_SIGN_MODALITY = {
    "Aries": "Cardinal", "Cancer": "Cardinal", "Libra": "Cardinal", "Capricorn": "Cardinal",
    "Taurus": "Fixed", "Leo": "Fixed", "Scorpio": "Fixed", "Aquarius": "Fixed",
    "Gemini": "Mutable", "Virgo": "Mutable", "Sagittarius": "Mutable", "Pisces": "Mutable",
}

_ELEMENT_MAP = {
    "agua": "Water", "water": "Water", "fuego": "Fire", "fire": "Fire",
    "madera": "Wood", "wood": "Wood", "tierra": "Earth", "earth": "Earth",
    "metal": "Metal", "aire": "Air", "air": "Air",
}

_DAY_MASTER_ELEMENT = {
    "jia": ("Wood", "Yang"), "yi": ("Wood", "Yin"),
    "bing": ("Fire", "Yang"), "ding": ("Fire", "Yin"),
    "wu": ("Earth", "Yang"), "ji": ("Earth", "Yin"),
    "geng": ("Metal", "Yang"), "xin": ("Metal", "Yin"),
    "ren": ("Water", "Yang"), "gui": ("Water", "Yin"),
}

_DEFAULT_ARCHETYPE_DNA: Dict[str, Dict[str, Any]] = {
    "architectural_b2b": {
        "corner_shape": "bevel", "radius_card": "12px", "radius_control": "8px",
        "button_style": "monolith_slab", "elevation_style": "border_1px",
        "shadow_depth": "whisper", "gradient_strategy": "architectural_beam",
        "layout_archetype": "manifesto_swiss_grid", "density": "balanced",
        "scale_ratio": 1.250, "tracking_em": -0.020, "display_weight": 700,
    },
    "luxury_editorial": {
        "corner_shape": "squircle", "radius_card": "12px", "radius_control": "999px",
        "button_style": "pill_luminous", "elevation_style": "layered_depth",
        "shadow_depth": "sculpted", "gradient_strategy": "editorial_horizon",
        "layout_archetype": "asymmetric_editorial_7_5", "density": "expansive",
        "scale_ratio": 1.333, "tracking_em": -0.022, "display_weight": 600,
    },
    "organic_wellness": {
        "corner_shape": "squircle", "radius_card": "18px", "radius_control": "999px",
        "button_style": "squircle_tactile", "elevation_style": "soft_shadow",
        "shadow_depth": "whisper", "gradient_strategy": "abyssal_mesh",
        "layout_archetype": "editorial_split_sticky", "density": "expansive",
        "scale_ratio": 1.250, "tracking_em": -0.015, "display_weight": 600,
    },
    "bold_brutalist": {
        "corner_shape": "square", "radius_card": "0px", "radius_control": "0px",
        "button_style": "monolith_slab", "elevation_style": "border_1px",
        "shadow_depth": "monolithic", "gradient_strategy": "architectural_beam",
        "layout_archetype": "manifesto_swiss_grid", "density": "editorial_compact",
        "scale_ratio": 1.500, "tracking_em": -0.032, "display_weight": 800,
    },
    "fintech_clinical": {
        "corner_shape": "round", "radius_card": "12px", "radius_control": "8px",
        "button_style": "outlined_magnetic", "elevation_style": "border_1px",
        "shadow_depth": "whisper", "gradient_strategy": "mineral_sheen",
        "layout_archetype": "bento_modular_hub", "density": "balanced",
        "scale_ratio": 1.250, "tracking_em": -0.020, "display_weight": 700,
    },
    "warm_hospitality": {
        "corner_shape": "squircle", "radius_card": "16px", "radius_control": "12px",
        "button_style": "squircle_tactile", "elevation_style": "soft_shadow",
        "shadow_depth": "sculpted", "gradient_strategy": "solar_crown",
        "layout_archetype": "gallery_horizontal_flow", "density": "expansive",
        "scale_ratio": 1.333, "tracking_em": -0.018, "display_weight": 600,
    },
    "creative_playful": {
        "corner_shape": "superellipse(1.5)", "radius_card": "18px", "radius_control": "999px",
        "button_style": "pill_luminous", "elevation_style": "soft_shadow",
        "shadow_depth": "luminous_halo", "gradient_strategy": "prism_kinetic",
        "layout_archetype": "bento_modular_hub", "density": "balanced",
        "scale_ratio": 1.333, "tracking_em": -0.024, "display_weight": 700,
    },
    "cosmic_archetypal": {
        "corner_shape": "notch", "radius_card": "14px", "radius_control": "10px",
        "button_style": "solid_bevel_glow", "elevation_style": "layered_depth",
        "shadow_depth": "luminous_halo", "gradient_strategy": "abyssal_mesh",
        "layout_archetype": "asymmetric_editorial_7_5", "density": "expansive",
        "scale_ratio": 1.333, "tracking_em": -0.022, "display_weight": 700,
    },
    "design_system_atelier": {
        "corner_shape": "bevel", "radius_card": "12px", "radius_control": "8px",
        "button_style": "split_frame", "elevation_style": "layered_depth",
        "shadow_depth": "sculpted", "gradient_strategy": "architectural_beam",
        "layout_archetype": "bento_modular_hub", "density": "balanced",
        "scale_ratio": 1.250, "tracking_em": -0.024, "display_weight": 700,
    },
    "editorial_manifesto": {
        "corner_shape": "square", "radius_card": "0px", "radius_control": "0px",
        "button_style": "outlined_magnetic", "elevation_style": "border_1px",
        "shadow_depth": "whisper", "gradient_strategy": "editorial_horizon",
        "layout_archetype": "monolith_centered_pillar", "density": "expansive",
        "scale_ratio": 1.500, "tracking_em": -0.028, "display_weight": 700,
    },
    "editorial_brand": {
        "corner_shape": "squircle", "radius_card": "10px", "radius_control": "6px",
        "button_style": "solid_bevel_glow", "elevation_style": "layered_depth",
        "shadow_depth": "sculpted", "gradient_strategy": "editorial_horizon",
        "layout_archetype": "asymmetric_editorial_7_5", "density": "balanced",
        "scale_ratio": 1.333, "tracking_em": -0.022, "display_weight": 700,
    },
}


def _norm_sign(raw: Optional[str]) -> str:
    if not raw:
        return ""
    tok = re.sub(r"[^a-zA-ZáéíóúñÁÉÍÓÚÑ]", "", str(raw).strip().lower())
    return _SIGN_MAP.get(tok, "")


def _norm_element(raw: Optional[str]) -> str:
    if not raw:
        return ""
    tok = re.sub(r"[^a-zA-Z]", "", str(raw).strip().lower())
    return _ELEMENT_MAP.get(tok, "")


def _safe_float(val: Any, default: Optional[float] = None) -> Optional[float]:
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _safe_int(val: Any, default: Optional[int] = None) -> Optional[int]:
    if val is None or val == "":
        return default
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return default


def _parse_hhmm_minutes(raw: Optional[str]) -> Optional[int]:
    if not raw:
        return None
    m = re.search(r"(\d{1,2}):(\d{2})(?:\s*(AM|PM))?", str(raw), re.IGNORECASE)
    if not m:
        return None
    hh, mm = int(m.group(1)), int(m.group(2))
    ampm = (m.group(3) or "").upper()
    if ampm == "PM" and hh < 12:
        hh += 12
    elif ampm == "AM" and hh == 12:
        hh = 0
    return hh * 60 + mm


def _classify_solar_phase(hour_min: Optional[int], sunrise_min: Optional[int] = None, chatzos_min: Optional[int] = None, sunset_min: Optional[int] = None) -> str:
    if hour_min is None:
        return "solar_noon"
    sr = sunrise_min if sunrise_min is not None else 360   # 06:00
    cz = chatzos_min if chatzos_min is not None else 720   # 12:00
    ss = sunset_min if sunset_min is not None else 1080    # 18:00
    if sr - 60 <= hour_min < sr + 90:
        return "dawn"
    if sr + 90 <= hour_min < cz - 75:
        return "morning"
    if cz - 75 <= hour_min <= cz + 75:
        return "solar_noon"
    if cz + 75 < hour_min < ss - 90:
        return "afternoon"
    if ss - 90 <= hour_min <= ss + 60:
        return "dusk"
    return "night"


def _derive_kinetic_from_shadbala(dominant: str, rupas: Optional[float] = None) -> Dict[str, Any]:
    dom = (dominant or "Sun").strip().capitalize()
    if dom in ("Mercury", "Mars"):
        return {
            "motion_archetype": "Swift Kinetic Precision",
            "duration_hover": "0.160s", "duration_icon": "0.260s",
            "duration_reveal": "0.380s", "duration_page": "0.650s", "duration_hero": "0.950s",
            "easing_hover": "cubic-bezier(0.25, 1, 0.5, 1)",
            "easing_reveal": "cubic-bezier(0.22, 1, 0.36, 1)",
            "easing_hero": "cubic-bezier(0.25, 1, 0.5, 1)",
        }
    if dom == "Saturn":
        return {
            "motion_archetype": "Monumental Gravitas",
            "duration_hover": "0.280s", "duration_icon": "0.450s",
            "duration_reveal": "0.850s", "duration_page": "1.200s", "duration_hero": "1.800s",
            "easing_hover": "cubic-bezier(0.4, 0, 0.2, 1)",
            "easing_reveal": "cubic-bezier(0.33, 1, 0.68, 1)",
            "easing_hero": "cubic-bezier(0.65, 0, 0.35, 1)",
        }
    if dom in ("Moon", "Venus"):
        return {
            "motion_archetype": "Harmonic Fluidity",
            "duration_hover": "0.220s", "duration_icon": "0.350s",
            "duration_reveal": "0.560s", "duration_page": "0.900s", "duration_hero": "1.300s",
            "easing_hover": "cubic-bezier(0.37, 0, 0.63, 1)",
            "easing_reveal": "cubic-bezier(0.16, 1, 0.3, 1)",
            "easing_hero": "cubic-bezier(0.45, 0, 0.55, 1)",
        }
    # Sun / Jupiter default: golden ratio steady reveal
    return {
        "motion_archetype": "Solar Radiant Authority",
        "duration_hover": "0.236s", "duration_icon": "0.382s",
        "duration_reveal": "0.618s", "duration_page": "1.000s", "duration_hero": "1.618s",
        "easing_hover": "cubic-bezier(0.4, 0, 0.2, 1)",
        "easing_reveal": "cubic-bezier(0.16, 1, 0.3, 1)",
        "easing_hero": "cubic-bezier(0.65, 0, 0.35, 1)",
    }


def extract_metaphysical_signature(
    brief_path: Optional[Path] = None,
    shards_path: Optional[Path] = None,
    brandbook_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Strictly opt-in extraction of the 8-domain Oráculo signature from
    `client_dumps_15_shards.json`, `astrobranding_*.md`, and optional `brandbook.json`.
    Returns `has_oraculo=False` when no Oráculo files/signals are supplied.
    """
    sig: Dict[str, Any] = {
        "has_oraculo": False,
        "sources": [],
        "astrology": {
            "sun_sign": "", "sun_lon": None, "ascendant_sign": "", "sidereal_asc_sign": "",
            "mc_sign": "", "sidereal_mc_sign": "", "sidereal_mc_deg": None,
            "venus_sign": "", "sidereal_venus_sign": "", "moon_sign": "",
            "house_2_sign": "", "house_7_sign": "", "house_8_sign": "", "house_11_sign": "",
            "dominant_element": "", "arroyo_percentages": {}, "modality": "",
            "nakshatra": "", "nakshatra_pada": None, "nakshatra_deity": "",
            "shadbala_dominant": "", "shadbala_rupas": None,
            "dasha_mahadasha": "", "dasha_antardasha": "",
        },
        "sacred_geometry": {
            "golden_ratio": 1.618, "primary_angle_deg": None, "harmonic_count": 7, "stroke_ratio": 0.0618,
        },
        "human_design": {
            "energy_type": "", "profile": "", "authority": "", "defined_centers_count": 0, "incarnation_cross": "",
        },
        "bazi": {
            "day_master": "", "day_master_element": "", "day_master_polarity": "", "yong_shen": "", "pillars_elements": [],
        },
        "tcm": {
            "temperature": "", "temperature_score": 0.0, "moisture": "", "moisture_score": 0.0, "yang_ratio": 0.5,
        },
        "numerology": {
            "life_path": None, "brand_expression": None, "brand_soul_urge": None, "brand_personality": None,
            "chaldean_compound": None, "chaldean_single": None, "master_numbers": [],
        },
        "kabbalah": {
            "birth_solar_phase": "", "tikkun_theme": "",
        },
        "kinetic": {},
    }

    astro = sig["astrology"]
    geom = sig["sacred_geometry"]
    hd = sig["human_design"]
    bazi = sig["bazi"]
    tcm = sig["tcm"]
    num = sig["numerology"]
    kab = sig["kabbalah"]

    # 1. Shards JSON (highest precision structured truth)
    if shards_path and shards_path.is_file():
        try:
            sdata = json.loads(shards_path.read_text(encoding="utf-8"))
            sig["has_oraculo"] = True
            sig["sources"].append(f"shards:{shards_path.name}")

            s1 = (sdata.get("shard_01") or {}).get("data") or {}
            tripod = s1.get("tripod_of_iron") or {}
            triad = s1.get("client_triad") or {}
            planets = s1.get("planets") or {}
            houses = s1.get("houses") or {}
            arroyo = s1.get("arroyo_elements") or {}

            sun_obj = tripod.get("sun") or (planets.get("Sun") if isinstance(planets, dict) else {}) or {}
            if isinstance(sun_obj, dict):
                astro["sun_sign"] = _norm_sign(sun_obj.get("sign")) or astro["sun_sign"]
                astro["sun_lon"] = _safe_float(sun_obj.get("longitude"), astro["sun_lon"])

            mc_obj = tripod.get("midheaven_house_10") or {}
            if isinstance(mc_obj, dict):
                astro["mc_sign"] = _norm_sign(mc_obj.get("sign")) or astro["mc_sign"]
            h2_obj = tripod.get("house_2_wealth") or {}
            if isinstance(h2_obj, dict):
                astro["house_2_sign"] = _norm_sign(h2_obj.get("sign")) or astro["house_2_sign"]

            if isinstance(houses, dict):
                h1 = houses.get("1") or houses.get("House_1") or {}
                if isinstance(h1, dict):
                    astro["ascendant_sign"] = _norm_sign(h1.get("sign")) or astro["ascendant_sign"]

            if isinstance(triad, dict):
                astro["house_7_sign"] = _norm_sign(triad.get("house_7_mirror")) or astro["house_7_sign"]
                astro["house_8_sign"] = _norm_sign(triad.get("house_8_high_ticket")) or astro["house_8_sign"]
                astro["house_11_sign"] = _norm_sign(triad.get("house_11_community")) or astro["house_11_sign"]
                v_obj = triad.get("venus") or (planets.get("Venus") if isinstance(planets, dict) else {}) or {}
                if isinstance(v_obj, dict):
                    astro["venus_sign"] = _norm_sign(v_obj.get("sign")) or astro["venus_sign"]

            if isinstance(planets, dict):
                m_obj = planets.get("Moon") or {}
                if isinstance(m_obj, dict):
                    astro["moon_sign"] = _norm_sign(m_obj.get("sign")) or astro["moon_sign"]

            if isinstance(arroyo, dict):
                astro["dominant_element"] = _norm_element(arroyo.get("dominant_element")) or astro["dominant_element"]
                if isinstance(arroyo.get("percentages"), dict):
                    astro["arroyo_percentages"] = arroyo["percentages"]

            s2 = (sdata.get("shard_02") or {}).get("data") or {}
            fb = s2.get("fagan_bradley") or {}
            if isinstance(fb, dict):
                fb_asc = fb.get("ascendant") or {}
                fb_mc = fb.get("midheaven") or {}
                fb_planets = fb.get("planets") or {}
                if isinstance(fb_asc, dict):
                    astro["sidereal_asc_sign"] = _norm_sign(fb_asc.get("sign")) or astro["sidereal_asc_sign"]
                if isinstance(fb_mc, dict):
                    astro["sidereal_mc_sign"] = _norm_sign(fb_mc.get("sign")) or astro["sidereal_mc_sign"]
                    astro["sidereal_mc_deg"] = _safe_float(fb_mc.get("degree"), astro["sidereal_mc_deg"])
                if isinstance(fb_planets, dict) and isinstance(fb_planets.get("Venus"), dict):
                    astro["sidereal_venus_sign"] = _norm_sign(fb_planets["Venus"].get("sign")) or astro["sidereal_venus_sign"]

            s3 = (sdata.get("shard_03") or {}).get("data") or {}
            shad = s3.get("shadbala") or {}
            if isinstance(shad, dict):
                astro["shadbala_dominant"] = str(shad.get("dominant_planet") or "").strip() or astro["shadbala_dominant"]
                astro["shadbala_rupas"] = _safe_float(shad.get("max_rupas"), astro["shadbala_rupas"])
            nak = s3.get("nakshatra") or {}
            if isinstance(nak, dict):
                raw_n = str(nak.get("name") or "").strip()
                astro["nakshatra"] = raw_n.split()[0].strip(",.") if raw_n else astro["nakshatra"]
                astro["nakshatra_pada"] = _safe_int(nak.get("pada"), astro["nakshatra_pada"])
                astro["nakshatra_deity"] = str(nak.get("deity") or "").strip() or astro["nakshatra_deity"]

            s4 = (sdata.get("shard_04") or {}).get("data") or {}
            dm = s4.get("day_master") or {}
            if isinstance(dm, dict):
                raw_dm = str(dm.get("name") or "").strip()
                bazi["day_master"] = raw_dm.split()[0].strip(",.") if raw_dm else bazi["day_master"]
                bazi["day_master_element"] = _norm_element(dm.get("element")) or bazi["day_master_element"]
                bazi["day_master_polarity"] = str(dm.get("polarity") or "").strip() or bazi["day_master_polarity"]
            ys = s4.get("yong_shen") or {}
            if isinstance(ys, dict):
                bazi["yong_shen"] = _norm_element(ys.get("element")) or bazi["yong_shen"]
            fp = s4.get("four_pillars") or {}
            if isinstance(fp, dict):
                bazi["pillars_elements"] = [
                    _norm_element((fp.get(p) or {}).get("element"))
                    for p in ("year", "month", "day", "hour")
                    if isinstance(fp.get(p), dict) and (fp.get(p) or {}).get("element")
                ]

            s5 = (sdata.get("shard_05") or {}).get("data") or {}
            if isinstance(s5, dict) and s5:
                et = str(s5.get("energy_type") or "").strip()
                if "generator" in et.lower() and "manifesting" not in et.lower():
                    hd["energy_type"] = "Generator"
                elif "manifesting generator" in et.lower():
                    hd["energy_type"] = "Manifesting Generator"
                elif et:
                    hd["energy_type"] = et
                hd["profile"] = str(s5.get("profile") or "").strip() or hd["profile"]
                hd["authority"] = str(s5.get("inner_authority") or "").strip() or hd["authority"]
                hd["incarnation_cross"] = str(s5.get("incarnation_cross") or "").strip() or hd["incarnation_cross"]
                def_c = s5.get("defined_centers")
                if isinstance(def_c, list) and def_c:
                    hd["defined_centers_count"] = len(def_c)
                elif isinstance(s5.get("centers"), dict):
                    hd["defined_centers_count"] = sum(
                        1 for v in s5["centers"].values()
                        if v is True or (isinstance(v, dict) and v.get("defined") is True)
                    )

            s6 = (sdata.get("shard_06") or {}).get("data") or {}
            zm = s6.get("zmanim_halachic_times") or s6.get("zmanim") or {}
            tik = s6.get("tikkun_rav_berg") or {}
            if isinstance(tik, dict):
                kab["tikkun_theme"] = str(tik.get("correction_theme") or "").strip() or kab["tikkun_theme"]

            s13 = (sdata.get("shard_13") or {}).get("data") or {}
            hh = _safe_int(s13.get("hour"))
            mm = _safe_int(s13.get("minute"), 0) or 0
            birth_min = (hh * 60 + mm) if hh is not None else None
            sr_min = _parse_hhmm_minutes(zm.get("sunrise")) if isinstance(zm, dict) else None
            cz_min = _parse_hhmm_minutes(zm.get("chatzos") or zm.get("solar_noon")) if isinstance(zm, dict) else None
            ss_min = _parse_hhmm_minutes(zm.get("sunset") or zm.get("shkia")) if isinstance(zm, dict) else None
            if birth_min is not None:
                kab["birth_solar_phase"] = _classify_solar_phase(birth_min, sr_min, cz_min, ss_min)

            s9 = (sdata.get("shard_09") or {}).get("data") or {}
            founder = s9.get("founder") or {}
            if isinstance(founder, dict):
                num["life_path"] = _safe_int(founder.get("life_path_number"), num["life_path"])
            brands = s9.get("brands") or []
            if isinstance(brands, list) and brands:
                # Prefer master/non-personal brand if multiple exist, else first
                chosen_b = next((b for b in brands if isinstance(b, dict) and b.get("pythagorean_expression") in (11, 22, 33)), brands[0])
                if isinstance(chosen_b, dict):
                    num["brand_expression"] = _safe_int(chosen_b.get("pythagorean_expression"), num["brand_expression"])
                    num["brand_soul_urge"] = _safe_int(chosen_b.get("pythagorean_soul_urge"), num["brand_soul_urge"])
                    num["brand_personality"] = _safe_int(chosen_b.get("pythagorean_personality"), num["brand_personality"])
                    num["chaldean_compound"] = _safe_int(chosen_b.get("chaldean_compound"), num["chaldean_compound"])
                    num["chaldean_single"] = _safe_int(chosen_b.get("chaldean_single"), num["chaldean_single"])

            s10 = (sdata.get("shard_10") or {}).get("data") or {}
            vd = s10.get("vimshottari_dasha") or {}
            if isinstance(vd, dict):
                astro["dasha_mahadasha"] = str(vd.get("mahadasha") or "").strip() or astro["dasha_mahadasha"]
                astro["dasha_antardasha"] = str(vd.get("antardasha") or "").strip() or astro["dasha_antardasha"]

            s12 = (sdata.get("shard_12") or {}).get("data") or s4.get("tcm_health") or {}
            if isinstance(s12, dict):
                const = s12.get("constitution") or {}
                if isinstance(const, dict):
                    tcm["temperature"] = str(const.get("temperature") or "").strip().lower() or tcm["temperature"]
                    tcm["temperature_score"] = _safe_float(const.get("temperature_score"), tcm["temperature_score"]) or 0.0
                    tcm["moisture"] = str(const.get("moisture") or "").strip().lower() or tcm["moisture"]
                    tcm["moisture_score"] = _safe_float(const.get("moisture_score"), tcm["moisture_score"]) or 0.0
                    tcm["yang_ratio"] = _safe_float(const.get("yang_ratio"), tcm["yang_ratio"]) or 0.5
        except (OSError, json.JSONDecodeError) as exc:
            print(f"[oraculo_morphology] warning reading shards {shards_path}: {exc}", file=sys.stderr)

    # 2. Astrobranding Markdown Brief (fills any gaps + §4 Sacred Geometry + §5 Kinetic table)
    if brief_path and brief_path.is_file():
        try:
            text = brief_path.read_text(encoding="utf-8", errors="replace")
            matched_brief = False

            def _rx(pat: str) -> Optional[re.Match[str]]:
                return re.search(pat, text, re.IGNORECASE | re.MULTILINE)

            if not astro["sun_sign"]:
                m = _rx(r"(?:Sol\s+Natal[^\n]*?|\*\*Tropical\s+Placidus:\*\*\s*Sol\s+en\s+\*{0,2})([A-Za-zÁÉÍÓÚáéíóúñ]+)")
                if m and _norm_sign(m.group(1)):
                    astro["sun_sign"] = _norm_sign(m.group(1))
                    matched_brief = True
            if astro["sun_lon"] is None:
                m = _rx(r"Longitud\s+solar[^\d]*(\d+(?:\.\d+)?)")
                if m:
                    astro["sun_lon"] = float(m.group(1))
                    matched_brief = True
            if not astro["mc_sign"]:
                m = _rx(r"(?:Medio\s+Cielo[^\n]*?|\*\*Occidental\s+Tropical:\*\*\s*MC\s+en\s+\*{0,2})([A-Za-zÁÉÍÓÚáéíóúñ]+)")
                if m and _norm_sign(m.group(1)):
                    astro["mc_sign"] = _norm_sign(m.group(1))
                    matched_brief = True
            if not astro["sidereal_mc_sign"]:
                m = _rx(r"MC\s+(?:Sideral|en)\s+\*{0,2}([A-Za-zÁÉÍÓÚáéíóúñ]+)\s+(\d+(?:\.\d+)?)°")
                if m and _norm_sign(m.group(1)):
                    astro["sidereal_mc_sign"] = _norm_sign(m.group(1))
                    astro["sidereal_mc_deg"] = astro["sidereal_mc_deg"] or float(m.group(2))
                    matched_brief = True
            if not astro["venus_sign"]:
                m = _rx(r"Venus\s+tropical:\*{0,2}\s*\*{0,2}([A-Za-zÁÉÍÓÚáéíóúñ]+)")
                if m and _norm_sign(m.group(1)):
                    astro["venus_sign"] = _norm_sign(m.group(1))
                    matched_brief = True
            if not astro["dominant_element"]:
                m = _rx(r"Elemento\s+dominante[^\n:]*:\*{0,2}\s*([A-Za-zÁÉÍÓÚáéíóú]+)")
                if m and _norm_element(m.group(1)):
                    astro["dominant_element"] = _norm_element(m.group(1))
                    matched_brief = True
            if not bazi["yong_shen"]:
                m = _rx(r"Yong\s*Shen[^:\n]*:\*{0,2}\s*([A-Za-zÁÉÍÓÚáéíóú]+)")
                if m and _norm_element(m.group(1)):
                    bazi["yong_shen"] = _norm_element(m.group(1))
                    matched_brief = True
            if not bazi["day_master"]:
                m = _rx(r"Day\s*Master[^:\n]*:\*{0,2}\s*([A-Za-z]+)")
                if m:
                    bazi["day_master"] = m.group(1).strip()
                    matched_brief = True
            if not astro["nakshatra"]:
                m = _rx(r"Nakshatra[^:\n]*:\*{0,2}\s*([A-Za-z]+)")
                if m:
                    astro["nakshatra"] = m.group(1).strip()
                    matched_brief = True
            if not astro["shadbala_dominant"]:
                m = _rx(r"(?:Dominante\s+Shadbala|planeta\s+dominante\s+por\s+Shadbala\s+es\s+el)[^A-Za-z\n]*\*{0,2}([A-Za-zÁÉÍÓÚáéíóú]+)")
                if m:
                    raw_p = m.group(1).strip().lower()
                    p_map = {"sol": "Sun", "sun": "Sun", "luna": "Moon", "moon": "Moon", "mercurio": "Mercury", "mercury": "Mercury", "venus": "Venus", "marte": "Mars", "mars": "Mars", "júpiter": "Jupiter", "jupiter": "Jupiter", "saturno": "Saturn", "saturn": "Saturn"}
                    astro["shadbala_dominant"] = p_map.get(raw_p, m.group(1).strip().capitalize())
                    matched_brief = True

            # §4 Sacred Geometry
            m_phi = _rx(r"Proporción\s+áurea[^\d]*1\s*:\s*(\d+\.\d+)")
            if m_phi:
                geom["golden_ratio"] = float(m_phi.group(1))
            m_ang = _rx(r"Ángulo\s+primario[^\d]*(\d+(?:\.\d+)?)°")
            if m_ang:
                geom["primary_angle_deg"] = float(m_ang.group(1))
                matched_brief = True
            m_hc = _rx(r"(\d+)\s+círculos\s+concéntricos")
            if m_hc:
                geom["harmonic_count"] = int(m_hc.group(1))

            # §8.1 Human Design
            if not hd["energy_type"]:
                m_hd = _rx(r"\*\*Tipo:\*\*\s*([^\n]+)")
                if m_hd:
                    et = m_hd.group(1).strip()
                    hd["energy_type"] = "Generator" if "generator" in et.lower() and "manifesting" not in et.lower() else et
                    matched_brief = True
            if not hd["profile"]:
                m_pr = _rx(r"\*\*Perfil:\*\*\s*(\d+/\d+)")
                if m_pr:
                    hd["profile"] = m_pr.group(1).strip()
            if not hd["authority"]:
                m_au = _rx(r"\*\*Autoridad:\*\*\s*([^\n]+)")
                if m_au:
                    hd["authority"] = m_au.group(1).strip()

            # §8.3 TCM
            if not tcm["temperature"]:
                m_tcm = _rx(r"\*\*Constitución:\*\*\s*Caliente\s*\(([+-]?\d+\.\d+)\)\s*y\s*Seca\s*\(([+-]?\d+\.\d+)\)")
                if m_tcm:
                    tcm["temperature"] = "hot"
                    tcm["temperature_score"] = float(m_tcm.group(1))
                    tcm["moisture"] = "dry"
                    tcm["moisture_score"] = float(m_tcm.group(2))
                    matched_brief = True

            # §6 Numerology
            if num["life_path"] is None:
                m_lp = _rx(r"Life\s*Path\s*(\d+)")
                if m_lp:
                    num["life_path"] = int(m_lp.group(1))
                    matched_brief = True
            if num["brand_expression"] is None:
                m_ex = _rx(r"\*\*Expresión\s+(\d+):")
                if m_ex:
                    num["brand_expression"] = int(m_ex.group(1))
            if num["brand_personality"] is None:
                m_pe = _rx(r"\*\*Personalidad\s+(\d+):")
                if m_pe:
                    num["brand_personality"] = int(m_pe.group(1))

            # §7.5 Kabbalah solar phase
            if not kab["birth_solar_phase"]:
                if re.search(r"mediodía\s+solar|Chatzos", text, re.IGNORECASE):
                    kab["birth_solar_phase"] = "solar_noon"
                    matched_brief = True

            # §5.2 Kinetic timings
            m_hov = _rx(r"Micro-interacción\s+hover\s*\|\s*\*{0,2}(\d+(?:\.\d+)?)s\*{0,2}\s*\|\s*`(cubic-bezier\([^`]+\))`")
            m_rev = _rx(r"Reveal\s+de\s+sección\s*\|\s*\*{0,2}(\d+(?:\.\d+)?)s\*{0,2}\s*\|\s*`(cubic-bezier\([^`]+\))`")
            m_her = _rx(r"Secuencia\s+hero\s+completa\s*\|\s*\*{0,2}(\d+(?:\.\d+)?)s\*{0,2}\s*\|\s*`(cubic-bezier\([^`]+\))`")
            if m_hov or m_rev or m_her:
                k_def = _derive_kinetic_from_shadbala(astro["shadbala_dominant"], astro["shadbala_rupas"])
                if m_hov:
                    k_def["duration_hover"] = f"{m_hov.group(1)}s"
                    k_def["easing_hover"] = m_hov.group(2)
                if m_rev:
                    k_def["duration_reveal"] = f"{m_rev.group(1)}s"
                    k_def["easing_reveal"] = m_rev.group(2)
                if m_her:
                    k_def["duration_hero"] = f"{m_her.group(1)}s"
                    k_def["easing_hero"] = m_her.group(2)
                sig["kinetic"] = k_def
                matched_brief = True

            if matched_brief:
                sig["has_oraculo"] = True
                sig["sources"].append(f"brief:{brief_path.name}")
        except OSError as exc:
            print(f"[oraculo_morphology] warning reading brief {brief_path}: {exc}", file=sys.stderr)

    # 3. Optional brandbook.json fallback
    if brandbook_path and brandbook_path.is_file() and not sig["has_oraculo"]:
        try:
            bb = json.loads(brandbook_path.read_text(encoding="utf-8"))
            asig = (bb.get("metadata") or {}).get("astrological_signature") or {}
            if asig:
                sig["has_oraculo"] = True
                sig["sources"].append(f"brandbook:{brandbook_path.name}")
                w = asig.get("western") or {}
                if w.get("dominant_element"):
                    astro["dominant_element"] = _norm_element(w["dominant_element"])
                if w.get("sun"):
                    astro["sun_sign"] = _norm_sign(str(w["sun"]).split()[0])
                bz = asig.get("bazi") or {}
                if bz.get("day_master"):
                    bazi["day_master"] = str(bz["day_master"]).split()[0]
                if bz.get("yong_shen"):
                    bazi["yong_shen"] = _norm_element(bz["yong_shen"])
                vd = asig.get("vedic") or {}
                if vd.get("nakshatra"):
                    astro["nakshatra"] = str(vd["nakshatra"]).split()[0]
                if vd.get("shadbala_dominant"):
                    astro["shadbala_dominant"] = str(vd["shadbala_dominant"]).split()[0]
                hd_b = asig.get("human_design") or {}
                if hd_b.get("type"):
                    hd["energy_type"] = str(hd_b["type"])
                if hd_b.get("profile"):
                    hd["profile"] = str(hd_b["profile"])
                nu_b = asig.get("numerology") or {}
                if nu_b.get("life_path"):
                    num["life_path"] = _safe_int(nu_b["life_path"])
        except (OSError, json.JSONDecodeError) as exc:
            print(f"[oraculo_morphology] warning reading brandbook {brandbook_path}: {exc}", file=sys.stderr)

    # Normalize derived fields
    if bazi["day_master"] and not bazi["day_master_element"]:
        dm_low = bazi["day_master"].lower()
        if dm_low in _DAY_MASTER_ELEMENT:
            bazi["day_master_element"], bazi["day_master_polarity"] = _DAY_MASTER_ELEMENT[dm_low]
    if not astro["dominant_element"] and astro["sun_sign"]:
        astro["dominant_element"] = _SIGN_ELEMENT.get(astro["sun_sign"], "")
    if astro["mc_sign"]:
        astro["modality"] = _SIGN_MODALITY.get(astro["mc_sign"], "")
    elif astro["sun_sign"]:
        astro["modality"] = _SIGN_MODALITY.get(astro["sun_sign"], "")

    if geom["primary_angle_deg"] is None:
        if astro["sidereal_mc_deg"] is not None:
            geom["primary_angle_deg"] = round(astro["sidereal_mc_deg"], 2)
        elif astro["sun_lon"] is not None:
            geom["primary_angle_deg"] = round(astro["sun_lon"] % 45.0, 2)
        else:
            geom["primary_angle_deg"] = 22.5

    masters = []
    for nval in (num["life_path"], num["brand_expression"], num["brand_soul_urge"], num["brand_personality"], num["chaldean_compound"]):
        if nval in (11, 22, 33) and nval not in masters:
            masters.append(nval)
    num["master_numbers"] = masters

    if not sig["kinetic"]:
        sig["kinetic"] = _derive_kinetic_from_shadbala(astro["shadbala_dominant"], astro["shadbala_rupas"])

    if not kab["birth_solar_phase"]:
        kab["birth_solar_phase"] = "solar_noon"

    return sig


def compile_design_dna(
    signature: Dict[str, Any],
    vertical_archetype: str = "editorial_brand",
    surface_geometry_override: Optional[Dict[str, Any]] = None,
    brand_seed: str = "",
) -> Dict[str, Any]:
    """
    Compiles the 8-domain Oráculo signature (or clean vertical_archetype when has_oraculo=False)
    into concrete CSS/DTCG morphology tokens across 6 axes:
      corner_geometry, elevation_and_light, gradient_dna, layout_and_spacing,
      typography_bias, kinetic_dna + provenance.
    """
    has_oraculo = bool(signature.get("has_oraculo"))
    base = dict(_DEFAULT_ARCHETYPE_DNA.get(vertical_archetype, _DEFAULT_ARCHETYPE_DNA["editorial_brand"]))
    ov = dict(surface_geometry_override or {})
    provenance: List[Dict[str, str]] = []

    if not has_oraculo:
        corner_shape = str(ov.get("corner_shape") or base["corner_shape"])
        r_card = str(ov.get("radius_card") or base["radius_card"])
        r_ctrl = str(ov.get("radius_control") or base["radius_control"])
        btn_style = str(ov.get("button_style") or base["button_style"])
        elev_style = str(ov.get("elevation_style") or base["elevation_style"])
        shadow_depth = str(ov.get("shadow_depth") or base["shadow_depth"])
        grad_strat = str(ov.get("gradient_strategy") or base["gradient_strategy"])
        layout_arch = str(ov.get("layout_archetype") or base["layout_archetype"])
        density = str(ov.get("density") or base["density"])
        grad_angle = 145
        shadow_off_x, shadow_off_y, shadow_blur = "0px", "18px", "40px"
        light_source = "studio_overhead"
        glow_anchor = "50% 0%"
        hero_cols = "7fr 5fr" if "asymmetric" in layout_arch else ("1fr" if "centered" in layout_arch else "1.618fr 1fr")
        space_section = "clamp(4rem, 7vw, 6.5rem)"
        card_padding = "1.5rem"
        container_max = "78rem"
        prose_measure = "66ch"
        typo_bias = {
            "recommended_scale_ratio": base["scale_ratio"],
            "tracking_em": base["tracking_em"],
            "display_weight": base["display_weight"],
            "line_height_body": 1.60,
            "prose_measure": prose_measure,
            "serif_affinity": 0.5,
            "geometric_affinity": 0.5,
            "humanist_affinity": 0.5,
            "mono_affinity": 0.25,
        }
        kinetic_dna = _derive_kinetic_from_shadbala("Sun")
    else:
        astro = signature.get("astrology") or {}
        geom = signature.get("sacred_geometry") or {}
        hd = signature.get("human_design") or {}
        bazi = signature.get("bazi") or {}
        tcm = signature.get("tcm") or {}
        num = signature.get("numerology") or {}
        kab = signature.get("kabbalah") or {}
        kinetic_dna = dict(signature.get("kinetic") or _derive_kinetic_from_shadbala(astro.get("shadbala_dominant", "Sun")))

        dom_el = astro.get("dominant_element") or "Air"
        dm_el = bazi.get("day_master_element") or dom_el
        yong_shen = bazi.get("yong_shen") or dom_el
        venus = astro.get("venus_sign") or astro.get("sidereal_venus_sign") or ""
        nak = (astro.get("nakshatra") or "").lower()
        lp = num.get("life_path") or 1
        masters = num.get("master_numbers") or []
        sun_lon = astro.get("sun_lon") if astro.get("sun_lon") is not None else 90.0
        angle_deg = geom.get("primary_angle_deg") if geom.get("primary_angle_deg") is not None else 22.5
        phi = geom.get("golden_ratio") or 1.618

        # 1. Corner Geometry & Button Style (Smooth refined defaults; bevel reserved for faceted variant)
        if 22 in masters or dm_el == "Metal" or dom_el == "Earth" or venus in ("Capricorn", "Virgo"):
            corner_shape = "round" if dom_el == "Earth" else "squircle"
            btn_style = "solid_bevel_glow" if "chitra" in nak or 22 in masters else "monolith_slab"
            r_card_num = 14 + (int(sun_lon) % 4)
            r_ctrl_num = 8 + (lp % 4)
        elif dom_el == "Water" or venus in ("Pisces", "Cancer", "Libra", "Taurus"):
            corner_shape = "squircle"
            btn_style = "pill_luminous" if lp in (2, 3, 6, 9) else "squircle_tactile"
            r_card_num = 16 + (int(sun_lon) % 7)
            r_ctrl_num = 999 if btn_style == "pill_luminous" else 12 + (lp % 5)
        elif dom_el == "Air" or 11 in masters or lp == 7:
            corner_shape = "superellipse(1.6)" if lp in (7, 11) else "round"
            btn_style = "split_frame" if lp in (7, 11) else "outlined_magnetic"
            r_card_num = 14 + (int(sun_lon) % 5)
            r_ctrl_num = 8 + (lp % 4)
        else:  # Fire / Mars / Aries / Leo / LP 1,3,5,8
            corner_shape = "superellipse(1.5)" if lp in (1, 8) else "round"
            btn_style = "solid_bevel_glow" if lp in (1, 8) else "pill_luminous"
            r_card_num = 14 + (int(sun_lon) % 6)
            r_ctrl_num = 999 if btn_style == "pill_luminous" else 10 + (lp % 4)

        r_card = str(ov.get("radius_card") or f"{r_card_num}px")
        r_ctrl = str(ov.get("radius_control") or (f"{r_ctrl_num}px" if r_ctrl_num < 900 else "999px"))
        corner_shape = str(ov.get("corner_shape") or corner_shape)
        btn_style = str(ov.get("button_style") or btn_style)

        provenance.append({
            "axis": "Geometría & Botones",
            "domain": "Astrología + BaZi + Numerología",
            "signal": f"Elemento {dom_el} · DM {dm_el} · Venus {venus or 'Natal'} · LP {lp}" + (f" · Maestros {masters}" if masters else ""),
            "token_effect": f"corner-shape: {corner_shape} · radius {r_card}/{r_ctrl} · botón {btn_style}",
        })

        # 2. Elevation & Light Source (Kabbalah Zmanim + Sidereal MC + Shadbala + TCM)
        phase = kab.get("birth_solar_phase") or "solar_noon"
        if phase == "solar_noon":
            light_source = "zenith_noon"
            shadow_off_x, shadow_off_y, shadow_blur = "0px", "12px", "28px"
            shadow_depth = "sculpted"
        elif phase in ("dawn", "morning"):
            light_source = "dawn_east"
            shadow_off_x, shadow_off_y, shadow_blur = "6px", "16px", "36px"
            shadow_depth = "luminous_halo"
        elif phase in ("afternoon", "dusk"):
            light_source = "dusk_west"
            shadow_off_x, shadow_off_y, shadow_blur = "-8px", "22px", "44px"
            shadow_depth = "monolithic"
        else:
            light_source = "nocturnal_aura"
            shadow_off_x, shadow_off_y, shadow_blur = "0px", "4px", "32px"
            shadow_depth = "luminous_halo"

        elev_style = str(ov.get("elevation_style") or ("layered_depth" if shadow_depth in ("sculpted", "luminous_halo") else "soft_shadow"))
        shadow_depth = str(ov.get("shadow_depth") or shadow_depth)

        provenance.append({
            "axis": "Luz, Elevación & Sombra",
            "domain": "Kabbalah Zmanim + Shadbala",
            "signal": f"Fase solar {phase} · Shadbala {astro.get('shadbala_dominant') or 'Sun'}",
            "token_effect": f"luz {light_source} · offset ({shadow_off_x}, {shadow_off_y}) blur {shadow_blur} · {elev_style}",
        })

        # 3. Gradient DNA (Yong Shen + Sacred Geometry Angle + Dasha)
        ys_strat = {
            "Water": "abyssal_mesh",
            "Wood": "editorial_horizon",
            "Fire": "solar_crown",
            "Earth": "mineral_sheen",
            "Metal": "architectural_beam",
            "Air": "prism_kinetic",
        }
        grad_strat = str(ov.get("gradient_strategy") or ys_strat.get(yong_shen, "editorial_horizon"))
        grad_angle = int(round((112.0 + float(angle_deg)) % 360))
        glow_x = 28 if light_source == "dawn_east" else (72 if light_source == "dusk_west" else 50)
        glow_y = 0 if phase in ("solar_noon", "morning", "dawn") else 18
        glow_anchor = f"{glow_x}% {glow_y}%"

        provenance.append({
            "axis": "Estrategia de Degradados",
            "domain": "BaZi Yong Shen + Geometría Sagrada §4",
            "signal": f"Yong Shen {yong_shen} · Ángulo {angle_deg}° · Dasha {astro.get('dasha_mahadasha') or 'Activo'}",
            "token_effect": f"{grad_strat} · {grad_angle}deg in oklch · glow at {glow_anchor}",
        })

        # 4. Layout & Spacing (Human Design + TCM + Golden Ratio)
        hd_type = (hd.get("energy_type") or "").lower()
        hd_prof = hd.get("profile") or ""
        temp_score = float(tcm.get("temperature_score") or 0.0)
        moist_score = float(tcm.get("moisture_score") or 0.0)

        if "projector" in hd_type:
            layout_arch = "editorial_split_sticky"
            hero_cols = f"{phi:.3f}fr 1fr"
        elif "manifestor" in hd_type:
            layout_arch = "manifesto_swiss_grid"
            hero_cols = "8fr 4fr"
        elif "reflector" in hd_type:
            layout_arch = "gallery_horizontal_flow"
            hero_cols = "5fr 7fr"
        elif "manifesting" in hd_type:
            layout_arch = "bento_modular_hub"
            hero_cols = "7fr 5fr"
        elif "3/5" in hd_prof or "5/1" in hd_prof:
            layout_arch = "asymmetric_editorial_7_5"
            hero_cols = "7fr 5fr"
        else:
            layout_arch = "monolith_centered_pillar"
            hero_cols = "1fr"

        layout_arch = str(ov.get("layout_archetype") or layout_arch)
        # Hot/dry constitutions need expansive breathing space; cold/damp need closer grounding
        if temp_score >= 0.25 or moist_score <= -0.15:
            density = "expansive"
            space_section = "clamp(4.5rem, 8vw, 7.5rem)"
            card_padding = "1.75rem"
            container_max = "80rem"
            prose_measure = "64ch"
        elif temp_score <= -0.20 or moist_score >= 0.20:
            density = "editorial_compact"
            space_section = "clamp(3.25rem, 5.5vw, 5.25rem)"
            card_padding = "1.25rem"
            container_max = "74rem"
            prose_measure = "68ch"
        else:
            density = "balanced"
            space_section = "clamp(4rem, 6.8vw, 6.5rem)"
            card_padding = "1.5rem"
            container_max = "78rem"
            prose_measure = "66ch"

        provenance.append({
            "axis": "Layout & Espaciado",
            "domain": "Human Design + TCM Constitucional",
            "signal": f"HD {hd.get('energy_type') or 'Generator'} {hd_prof} · TCM temp {temp_score:+.2f} / hum {moist_score:+.2f}",
            "token_effect": f"{layout_arch} ({hero_cols}) · densidad {density} · sección {space_section}",
        })

        # 5. Typography Bias (Venus + Numerology + Modality + Nakshatra)
        modality = astro.get("modality") or "Mutable"
        scale_map = {"Cardinal": 1.414, "Fixed": 1.333, "Mutable": 1.250}
        rec_scale = scale_map.get(modality, 1.333)
        if 22 in masters or 11 in masters:
            rec_scale = max(rec_scale, 1.333)
        is_yang_dm = (bazi.get("day_master_polarity") or "Yang").lower() == "yang"
        disp_weight = 700 if (is_yang_dm or astro.get("shadbala_dominant") in ("Sun", "Mars", "Saturn")) else 600
        track_em = -0.026 if rec_scale >= 1.333 else -0.018
        lh_body = 1.64 if density == "expansive" else (1.56 if density == "editorial_compact" else 1.60)
        serif_aff = 0.85 if venus in ("Taurus", "Libra", "Pisces", "Leo") or "chitra" in nak else 0.45
        geom_aff = 0.85 if dom_el in ("Air", "Metal") or 22 in masters else 0.45

        typo_bias = {
            "recommended_scale_ratio": rec_scale,
            "tracking_em": track_em,
            "display_weight": disp_weight,
            "line_height_body": lh_body,
            "prose_measure": prose_measure,
            "serif_affinity": serif_aff,
            "geometric_affinity": geom_aff,
            "humanist_affinity": 0.70,
            "mono_affinity": 0.65 if 22 in masters or dom_el == "Air" else 0.30,
        }

        provenance.append({
            "axis": "Tipografía & Ritmo",
            "domain": "Venus + Modalidad + Nakshatra",
            "signal": f"Venus {venus or 'Natal'} · Modalidad {modality} · Nakshatra {astro.get('nakshatra') or 'Core'}",
            "token_effect": f"escala {rec_scale:.3f} · tracking {track_em:.3f}em · peso {disp_weight} · medida {prose_measure}",
        })

        # 6. Kinetic Cadence
        provenance.append({
            "axis": "Cadencia Cinética (60fps)",
            "domain": "Shadbala & Escala Áurea §5",
            "signal": f"Dominante {astro.get('shadbala_dominant') or 'Sun'} · {kinetic_dna.get('motion_archetype')}",
            "token_effect": f"hover {kinetic_dna['duration_hover']} · reveal {kinetic_dna['duration_reveal']} · hero {kinetic_dna['duration_hero']}",
        })

    # Build concrete 2026 anti-banding 7-stop vivid OKLCH atmospheric gradients & tonal specular CTAs
    def _smooth_glow(color_var: str, peak: float, anchor: str, shape: str = "ellipse 115% 75%") -> str:
        stops = [
            (peak, "0%"),
            (round(peak * 0.74, 2), "14%"),
            (round(peak * 0.48, 2), "30%"),
            (round(peak * 0.26, 2), "48%"),
            (round(peak * 0.11, 2), "66%"),
            (round(peak * 0.03, 2), "84%"),
        ]
        parts = [f"color-mix(in oklch, {color_var} {pct}%, transparent) {pos}" for pct, pos in stops]
        parts.append("transparent 100%")
        return f"radial-gradient({shape} at {anchor}, {', '.join(parts)})"

    def _smooth_hero(color_var: str, peak: float, angle: int) -> str:
        s1 = f"color-mix(in oklch, {color_var} {round(peak, 2)}%, var(--brand-surface)) 0%"
        s2 = f"color-mix(in oklch, {color_var} {round(peak * 0.60, 2)}%, var(--brand-surface)) 26%"
        s3 = f"color-mix(in oklch, {color_var} {round(peak * 0.28, 2)}%, var(--brand-surface)) 54%"
        s4 = "color-mix(in oklch, var(--brand-surface) 45%, var(--brand-bg)) 82%"
        s5 = "var(--brand-bg) 100%"
        return f"linear-gradient({angle}deg in oklch, {s1}, {s2}, {s3}, {s4}, {s5})"

    def _grad_set(is_dark: bool) -> Dict[str, str]:
        hp = 14.0 if is_dark else 9.0
        gp = 30.0 if is_dark else 18.0
        if is_dark:
            cta_g = "linear-gradient(180deg in oklch, color-mix(in oklch, var(--brand-primary) 86%, white 14%) 0%, var(--brand-primary) 46%, color-mix(in oklch, var(--brand-primary) 88%, black 12%) 100%)"
        else:
            cta_g = "linear-gradient(180deg in oklch, color-mix(in oklch, var(--brand-primary) 92%, white 8%) 0%, var(--brand-primary) 50%, color-mix(in oklch, var(--brand-primary) 88%, black 12%) 100%)"

        if grad_strat in ("architectural_beam", "volumetric_beam"):
            hero_g = _smooth_hero("var(--brand-primary)", hp * 0.90, grad_angle)
            glow_g = f"{_smooth_glow('var(--brand-primary)', gp * 0.95, glow_anchor)}, {_smooth_glow('var(--brand-accent)', gp * 0.45, '88% 18%')}"
        elif grad_strat in ("abyssal_mesh", "aurora_mesh"):
            hero_g = _smooth_hero("var(--brand-primary)", hp, grad_angle)
            glow_g = f"{_smooth_glow('var(--brand-primary)', gp, '18% 12%')}, {_smooth_glow('var(--brand-accent)', gp * 0.72, '84% 78%')}"
        elif grad_strat in ("solar_crown", "solar_horizon"):
            hero_g = _smooth_hero("var(--brand-accent)", hp * 0.92, grad_angle)
            glow_g = f"{_smooth_glow('var(--brand-accent)', gp * 0.90, '50% 0%')}, {_smooth_glow('var(--brand-primary)', gp * 0.65, '50% 42%')}"
        elif grad_strat in ("mineral_sheen", "orbital_halo"):
            hero_g = _smooth_hero("var(--brand-primary)", hp * 0.80, grad_angle)
            glow_g = f"{_smooth_glow('var(--brand-primary)', gp * 0.95, '50% 24%', 'circle')}, {_smooth_glow('var(--brand-accent)', gp * 0.55, '50% 24%', 'ellipse 120% 70%')}"
        elif grad_strat in ("prism_kinetic", "prism_ribbon"):
            hero_g = _smooth_hero("var(--brand-primary)", hp * 0.95, grad_angle)
            glow_g = f"{_smooth_glow('var(--brand-accent)', gp * 0.88, '22% 20%')}, {_smooth_glow('var(--brand-primary)', gp * 0.78, '78% 15%')}, {_smooth_glow('var(--brand-secondary)', gp * 0.48, '50% 85%')}"
        else:  # editorial_horizon / obsidian_architect
            hero_g = _smooth_hero("var(--brand-primary)", hp * 0.88, grad_angle)
            glow_g = f"{_smooth_glow('var(--brand-primary)', gp * 0.90, glow_anchor)}, {_smooth_glow('var(--brand-accent)', gp * 0.35, '85% 90%')}"
        return {"hero": hero_g, "cta": cta_g, "glow": glow_g}

    def _shadow_set(is_dark: bool) -> Dict[str, str]:
        if is_dark:
            base_s = f"0 1px 2px color-mix(in oklch, #000000 50%, transparent), {shadow_off_x} {shadow_off_y} {shadow_blur} -14px color-mix(in oklch, var(--brand-primary) 26%, #000000)"
            cta_s = f"0 8px 22px -6px color-mix(in oklch, var(--brand-primary) 52%, transparent)"
            hi_s = "inset 0 1px 0 color-mix(in oklch, var(--brand-text) 16%, transparent)"
        else:
            base_s = f"0 1px 2px color-mix(in oklch, var(--brand-text) 8%, transparent), {shadow_off_x} {shadow_off_y} {shadow_blur} -16px color-mix(in oklch, var(--brand-primary) 17%, transparent)"
            cta_s = f"0 8px 20px -6px color-mix(in oklch, var(--brand-primary) 42%, transparent)"
            hi_s = "inset 0 1px 0 color-mix(in oklch, #ffffff 85%, transparent)"
        return {"card": base_s, "cta": cta_s, "highlight": hi_s}

    g_dark, g_light = _grad_set(True), _grad_set(False)
    s_dark, s_light = _shadow_set(True), _shadow_set(False)

    return {
        "engine": f"oraculo_morphology.py v{ENGINE_VERSION}",
        "has_oraculo": has_oraculo,
        "vertical_archetype": vertical_archetype,
        "corner_geometry": {
            "corner_shape": corner_shape,
            "radius_card": r_card,
            "radius_control": r_ctrl,
            "radius_badge": "999px" if corner_shape in ("squircle", "round") else "6px",
            "button_style": btn_style,
        },
        "elevation_and_light": {
            "elevation_style": elev_style,
            "light_source": light_source,
            "shadow_depth": shadow_depth,
            "shadow_offset_x": shadow_off_x,
            "shadow_offset_y": shadow_off_y,
            "shadow_blur": shadow_blur,
            "shadow_angle_deg": grad_angle,
            "shadow_card_dark": s_dark["card"],
            "shadow_card_light": s_light["card"],
            "shadow_cta_dark": s_dark["cta"],
            "shadow_cta_light": s_light["cta"],
            "surface_highlight_dark": s_dark["highlight"],
            "surface_highlight_light": s_light["highlight"],
        },
        "gradient_dna": {
            "strategy": grad_strat,
            "angle_deg": grad_angle,
            "glow_anchor": glow_anchor,
            "hero_gradient_dark": g_dark["hero"],
            "hero_gradient_light": g_light["hero"],
            "cta_gradient_dark": g_dark["cta"],
            "cta_gradient_light": g_light["cta"],
            "glow_radial_dark": g_dark["glow"],
            "glow_radial_light": g_light["glow"],
        },
        "layout_and_spacing": {
            "layout_archetype": layout_arch,
            "hero_columns": hero_cols,
            "density": density,
            "space_u": "0.5rem",
            "space_section": space_section,
            "card_padding": card_padding,
            "container_max": container_max,
            "prose_measure": prose_measure,
        },
        "typography_bias": typo_bias,
        "kinetic_dna": kinetic_dna,
        "provenance": provenance,
    }


def compile_design_dna_variants(
    signature: Dict[str, Any],
    vertical_archetype: str = "editorial_brand",
    surface_geometry_override: Optional[Dict[str, Any]] = None,
    brand_seed: str = "",
) -> List[Dict[str, Any]]:
    """
    Returns 6 distinct selectable Morphology DNA variants anchored to the brand's
    Oráculo signature (or vertical_archetype when has_oraculo=False).
    Variant #1 is the primary chart/archetype match; #2..#6 explore complementary geometries.
    """
    base_dna = compile_design_dna(signature, vertical_archetype=vertical_archetype, surface_geometry_override=surface_geometry_override, brand_seed=brand_seed)
    astro = signature.get("astrology") or {}
    bazi = signature.get("bazi") or {}
    hd = signature.get("human_design") or {}
    num = signature.get("numerology") or {}
    tcm = signature.get("tcm") or {}
    has_orac = bool(signature.get("has_oraculo"))

    sun_lbl = astro.get("sun_sign") or vertical_archetype.replace("_", " ").title()
    venus_lbl = astro.get("venus_sign") or "Estética"
    h7_lbl = astro.get("house_7_sign") or "Conversión"
    h8_lbl = astro.get("house_8_sign") or "Autoridad"
    bazi_lbl = bazi.get("yong_shen") or bazi.get("day_master_element") or "Balance"
    hd_lbl = f"{hd.get('energy_type') or 'Cinética'} · {astro.get('nakshatra') or 'Core'}"

    base_rc = int(re.sub(r"[^\d]", "", str(base_dna["corner_geometry"]["radius_card"])) or "14")
    venus_el = _SIGN_ELEMENT.get(astro.get("venus_sign") or "", "Earth")
    h7_el = _SIGN_ELEMENT.get(astro.get("house_7_sign") or "", "Air")
    h8_el = _SIGN_ELEMENT.get(astro.get("house_8_sign") or "", "Fire")
    lp = int(num.get("life_path") or 5)
    tcm_temp = float(tcm.get("temperature_score") or 0.0)

    presets = [
        ("dna_1_solar_core", f"Síntesis Natal ({sun_lbl})" if has_orac else "Principal Editorial", {
            "corner_shape": base_dna["corner_geometry"]["corner_shape"],
            "radius_card": base_dna["corner_geometry"]["radius_card"],
            "radius_control": base_dna["corner_geometry"]["radius_control"],
            "button_style": base_dna["corner_geometry"]["button_style"],
            "layout_archetype": base_dna["layout_and_spacing"]["layout_archetype"],
            "gradient_strategy": base_dna["gradient_dna"]["strategy"],
        }),
        ("dna_2_venus_magnet", f"Imán Venus ({venus_lbl})" if has_orac else "Curva Luminosa & Píldora", {
            "corner_shape": "round" if venus_el in ("Water", "Air") else "superellipse(1.5)",
            "radius_card": f"{min(24, base_rc + 5)}px",
            "radius_control": "999px" if venus_el in ("Water", "Fire") else "12px",
            "button_style": "pill_luminous" if venus_el in ("Water", "Air") else "squircle_tactile",
            "layout_archetype": "inverted_editorial_5_7" if venus_el in ("Air", "Fire") else "monolith_centered_pillar",
            "gradient_strategy": "solar_crown" if venus_el in ("Fire", "Earth") else "abyssal_mesh",
            "elevation_style": "layered_depth",
        }),
        ("dna_3_house7_conversion", f"Espejo Casa 7 ({h7_lbl})" if has_orac else "Modular Conversión", {
            "corner_shape": "squircle" if h7_el in ("Earth", "Water") else "superellipse(1.6)",
            "radius_card": f"{max(10, base_rc - 2)}px",
            "radius_control": "10px",
            "button_style": "squircle_tactile" if h7_el in ("Water", "Earth") else "solid_bevel_glow",
            "layout_archetype": "bento_modular_3x2" if (lp % 2 == 0) else "split_balanced_50_50",
            "gradient_strategy": "editorial_horizon",
            "elevation_style": "soft_shadow",
        }),
        ("dna_4_house8_authority", f"Poder Casa 8 ({h8_lbl})" if has_orac else "Autoridad Estructural", {
            "corner_shape": "round",
            "radius_card": f"{max(8, base_rc - 5)}px",
            "radius_control": "6px",
            "button_style": "monolith_slab",
            "layout_archetype": "swiss_manifesto_stack" if h8_el in ("Earth", "Fire") else "asymmetric_editorial_7_5",
            "gradient_strategy": "architectural_beam",
            "elevation_style": "layered_depth",
        }),
        ("dna_5_bazi_balance", f"Balance {bazi_lbl} & TCM" if has_orac else "Equilibrio Mineral", {
            "corner_shape": "bevel" if tcm_temp > 0.15 else "squircle",
            "radius_card": f"{max(10, base_rc - 3)}px",
            "radius_control": "8px",
            "button_style": "split_frame" if tcm_temp > 0.15 else "outlined_magnetic",
            "layout_archetype": "monolith_centered_pillar" if tcm_temp < 0 else "split_balanced_50_50",
            "gradient_strategy": "mineral_sheen",
            "elevation_style": "layered_depth",
        }),
        ("dna_6_hd_nakshatra", f"{hd_lbl}" if has_orac else "Suizo Minimalista", {
            "corner_shape": "round",
            "radius_card": "6px" if (hd.get("defined_centers_count") or 0) >= 4 else "14px",
            "radius_control": "6px",
            "button_style": "outlined_magnetic",
            "layout_archetype": "bento_modular_3x2" if has_orac else "swiss_manifesto_stack",
            "gradient_strategy": "prism_kinetic",
            "elevation_style": "border_1px",
        }),
    ]
    all_layouts = [
        "asymmetric_editorial_7_5", "inverted_editorial_5_7", "monolith_centered_pillar",
        "split_balanced_50_50", "bento_modular_3x2", "swiss_manifesto_stack",
    ]
    all_buttons = [
        "solid_bevel_glow", "pill_luminous", "squircle_tactile",
        "monolith_slab", "split_frame", "outlined_magnetic",
    ]
    used_layouts: set[str] = set()
    used_buttons: set[str] = set()
    variants: List[Dict[str, Any]] = []
    for vid, vname, ov_patch in presets:
        cand_ly = str(ov_patch.get("layout_archetype") or base_dna["layout_and_spacing"]["layout_archetype"])
        if cand_ly not in all_layouts or cand_ly in used_layouts:
            cand_ly = next((ly_i for ly_i in all_layouts if ly_i not in used_layouts), cand_ly)
        used_layouts.add(cand_ly)
        cand_btn = str(ov_patch.get("button_style") or base_dna["corner_geometry"]["button_style"])
        if cand_btn not in all_buttons or cand_btn in used_buttons:
            cand_btn = next((b_i for b_i in all_buttons if b_i not in used_buttons), cand_btn)
        used_buttons.add(cand_btn)
        merged_ov = {**(surface_geometry_override or {}), **ov_patch, "layout_archetype": cand_ly, "button_style": cand_btn}
        dna = compile_design_dna(signature, vertical_archetype=vertical_archetype, surface_geometry_override=merged_ov, brand_seed=brand_seed)
        dna["id"] = vid
        dna["name"] = vname
        dna["summary"] = (
            f"{dna['corner_geometry']['corner_shape']} · {dna['corner_geometry']['radius_card']}/{dna['corner_geometry']['radius_control']} · "
            f"{dna['corner_geometry']['button_style']} · {dna['layout_and_spacing']['layout_archetype']}"
        )
        variants.append(dna)
    return variants


def build_morphology_css_vars(design_dna: Dict[str, Any], is_dark: bool = True) -> str:
    cg = design_dna.get("corner_geometry") or {}
    el = design_dna.get("elevation_and_light") or {}
    gr = design_dna.get("gradient_dna") or {}
    ly = design_dna.get("layout_and_spacing") or {}
    ki = design_dna.get("kinetic_dna") or {}
    mode = "dark" if is_dark else "light"
    lines = [
        f"  --brand-radius-card: {cg.get('radius_card', '12px')};",
        f"  --brand-radius-control: {cg.get('radius_control', '8px')};",
        f"  --brand-radius-badge: {cg.get('radius_badge', '999px')};",
        f"  --brand-corner-shape-card: {cg.get('corner_shape', 'round')};",
        f"  --brand-corner-shape-control: {cg.get('corner_shape', 'round')};",
        f"  --brand-space-section: {ly.get('space_section', 'clamp(4rem, 7vw, 6.5rem)')};",
        f"  --brand-card-padding: {ly.get('card_padding', '1.5rem')};",
        f"  --brand-container-max: {ly.get('container_max', '78rem')};",
        f"  --brand-prose-measure: {ly.get('prose_measure', '66ch')};",
        f"  --brand-motion-hover: {ki.get('duration_hover', '0.236s')};",
        f"  --brand-motion-reveal: {ki.get('duration_reveal', '0.618s')};",
        f"  --brand-ease-primary: {ki.get('easing_reveal', 'cubic-bezier(0.16, 1, 0.3, 1)')};",
        f"  --brand-gradient-hero: {gr.get(f'hero_gradient_{mode}', 'none')};",
        f"  --brand-gradient-cta: {gr.get(f'cta_gradient_{mode}', 'var(--brand-primary)')};",
        f"  --brand-glow-radial: {gr.get(f'glow_radial_{mode}', 'none')};",
        f"  --brand-surface-highlight: {el.get(f'surface_highlight_{mode}', 'none')};",
        f"  --brand-shadow-card: {el.get(f'shadow_card_{mode}', 'none')};",
        f"  --brand-shadow-cta: {el.get(f'shadow_cta_{mode}', 'none')};",
    ]
    return "\n".join(lines)


def build_corner_shape_supports_css(design_dna: Dict[str, Any]) -> str:
    cs = (design_dna.get("corner_geometry") or {}).get("corner_shape") or "squircle"
    return (
        "@supports (corner-shape: round) {\n"
        f"  .brand-card, .surface-card {{ corner-shape: var(--brand-corner-shape-card, {cs}); }}\n"
        f"  .brand-btn, .btn-primary, .btn-ghost {{ corner-shape: var(--brand-corner-shape-control, {cs}); }}\n"
        "}"
    )


def build_dtcg_morphology_tokens(design_dna: Dict[str, Any]) -> Dict[str, Any]:
    """Builds W3C DTCG 2025.10 composite tokens for shadow, border, dimension, and transition."""
    cg = design_dna.get("corner_geometry") or {}
    el = design_dna.get("elevation_and_light") or {}
    ki = design_dna.get("kinetic_dna") or {}
    ly = design_dna.get("layout_and_spacing") or {}

    def _px(val: str, fallback: int = 12) -> Dict[str, Any]:
        m = re.search(r"(-?\d+(?:\.\d+)?)", str(val))
        return {"value": float(m.group(1)) if m else fallback, "unit": "px"}

    return {
        "geometry": {
            "radiusCard": {"$type": "dimension", "$value": _px(cg.get("radius_card", "12px"), 12)},
            "radiusControl": {"$type": "dimension", "$value": _px(cg.get("radius_control", "8px"), 8)},
            "cornerShape": {"$type": "string", "$value": cg.get("corner_shape", "round")},
            "buttonStyle": {"$type": "string", "$value": cg.get("button_style", "solid_bevel_glow")},
            "layoutArchetype": {"$type": "string", "$value": ly.get("layout_archetype", "asymmetric_editorial_7_5")},
        },
        "shadow": {
            "card": {
                "$type": "shadow",
                "$value": {
                    "color": "{color.semantic.primary}",
                    "offsetX": _px(el.get("shadow_offset_x", "0px"), 0),
                    "offsetY": _px(el.get("shadow_offset_y", "16px"), 16),
                    "blur": _px(el.get("shadow_blur", "36px"), 36),
                    "spread": {"value": -14, "unit": "px"},
                },
            }
        },
        "border": {
            "card": {
                "$type": "border",
                "$value": {
                    "color": "{color.semantic.border_subtle}",
                    "width": {"value": 1, "unit": "px"},
                    "style": "solid",
                },
            }
        },
        "motion": {
            "hover": {
                "$type": "transition",
                "$value": {
                    "duration": ki.get("duration_hover", "0.236s"),
                    "delay": "0s",
                    "timingFunction": [0.4, 0, 0.2, 1],
                },
            },
            "reveal": {
                "$type": "transition",
                "$value": {
                    "duration": ki.get("duration_reveal", "0.618s"),
                    "delay": "0s",
                    "timingFunction": [0.16, 1, 0.3, 1],
                },
            },
        },
    }


def run_unit_tests() -> int:
    print(f"Running oraculo_morphology v{ENGINE_VERSION} 8-domain unit tests...")
    # 1. Clean non-Oráculo check (must remain 100% brand-agnostic)
    clean_sig = extract_metaphysical_signature()
    assert clean_sig["has_oraculo"] is False
    clean_dna = compile_design_dna(clean_sig, vertical_archetype="architectural_b2b")
    assert clean_dna["has_oraculo"] is False
    assert clean_dna["corner_geometry"]["corner_shape"] == "bevel"
    assert clean_dna["provenance"] == []

    # 2. Four contrasting synthetic natal charts
    charts = [
        {
            "name": "ChartA_Air_Chitra_Generator35_Noon",
            "sig": {
                "has_oraculo": True,
                "astrology": {"sun_sign": "Gemini", "sun_lon": 79.01, "mc_sign": "Gemini", "sidereal_mc_deg": 22.01, "venus_sign": "Gemini", "dominant_element": "Air", "modality": "Mutable", "nakshatra": "Chitra", "shadbala_dominant": "Sun", "dasha_mahadasha": "Saturn"},
                "sacred_geometry": {"golden_ratio": 1.618, "primary_angle_deg": 22.01, "harmonic_count": 7},
                "human_design": {"energy_type": "Generator", "profile": "3/5", "defined_centers_count": 2},
                "bazi": {"day_master": "Jia", "day_master_element": "Wood", "day_master_polarity": "Yang", "yong_shen": "Water"},
                "tcm": {"temperature": "hot", "temperature_score": 0.40, "moisture": "dry", "moisture_score": -0.22},
                "numerology": {"life_path": 1, "brand_expression": 11, "brand_personality": 22, "master_numbers": [11, 22]},
                "kabbalah": {"birth_solar_phase": "solar_noon"},
                "kinetic": _derive_kinetic_from_shadbala("Sun"),
            },
        },
        {
            "name": "ChartB_Earth_Projector13_Dusk",
            "sig": {
                "has_oraculo": True,
                "astrology": {"sun_sign": "Capricorn", "sun_lon": 284.5, "mc_sign": "Libra", "sidereal_mc_deg": 14.2, "venus_sign": "Capricorn", "dominant_element": "Earth", "modality": "Cardinal", "nakshatra": "Shravana", "shadbala_dominant": "Saturn", "dasha_mahadasha": "Venus"},
                "sacred_geometry": {"golden_ratio": 1.618, "primary_angle_deg": 14.2, "harmonic_count": 4},
                "human_design": {"energy_type": "Projector", "profile": "1/3", "defined_centers_count": 3},
                "bazi": {"day_master": "Xin", "day_master_element": "Metal", "day_master_polarity": "Yin", "yong_shen": "Earth"},
                "tcm": {"temperature": "cold", "temperature_score": -0.35, "moisture": "damp", "moisture_score": 0.30},
                "numerology": {"life_path": 4, "brand_expression": 8, "brand_personality": 4, "master_numbers": []},
                "kabbalah": {"birth_solar_phase": "dusk"},
                "kinetic": _derive_kinetic_from_shadbala("Saturn"),
            },
        },
        {
            "name": "ChartC_Water_Reflector24_Night",
            "sig": {
                "has_oraculo": True,
                "astrology": {"sun_sign": "Pisces", "sun_lon": 342.1, "mc_sign": "Scorpio", "sidereal_mc_deg": 37.8, "venus_sign": "Pisces", "dominant_element": "Water", "modality": "Mutable", "nakshatra": "Revati", "shadbala_dominant": "Moon", "dasha_mahadasha": "Jupiter"},
                "sacred_geometry": {"golden_ratio": 1.618, "primary_angle_deg": 37.8, "harmonic_count": 9},
                "human_design": {"energy_type": "Reflector", "profile": "2/4", "defined_centers_count": 0},
                "bazi": {"day_master": "Gui", "day_master_element": "Water", "day_master_polarity": "Yin", "yong_shen": "Wood"},
                "tcm": {"temperature": "cool", "temperature_score": -0.15, "moisture": "neutral", "moisture_score": 0.05},
                "numerology": {"life_path": 6, "brand_expression": 9, "brand_personality": 6, "master_numbers": []},
                "kabbalah": {"birth_solar_phase": "night"},
                "kinetic": _derive_kinetic_from_shadbala("Moon"),
            },
        },
        {
            "name": "ChartD_Fire_Manifestor51_Dawn",
            "sig": {
                "has_oraculo": True,
                "astrology": {"sun_sign": "Aries", "sun_lon": 12.4, "mc_sign": "Leo", "sidereal_mc_deg": 5.5, "venus_sign": "Aries", "dominant_element": "Fire", "modality": "Cardinal", "nakshatra": "Ashwini", "shadbala_dominant": "Mars", "dasha_mahadasha": "Mars"},
                "sacred_geometry": {"golden_ratio": 1.618, "primary_angle_deg": 5.5, "harmonic_count": 5},
                "human_design": {"energy_type": "Manifestor", "profile": "5/1", "defined_centers_count": 5},
                "bazi": {"day_master": "Bing", "day_master_element": "Fire", "day_master_polarity": "Yang", "yong_shen": "Fire"},
                "tcm": {"temperature": "neutral", "temperature_score": 0.05, "moisture": "neutral", "moisture_score": 0.0},
                "numerology": {"life_path": 8, "brand_expression": 1, "brand_personality": 8, "master_numbers": []},
                "kabbalah": {"birth_solar_phase": "dawn"},
                "kinetic": _derive_kinetic_from_shadbala("Mars"),
            },
        },
    ]

    dnas = [compile_design_dna(c["sig"], brand_seed=c["name"]) for c in charts]
    corner_shapes = {d["corner_geometry"]["corner_shape"] for d in dnas}
    btn_styles = {d["corner_geometry"]["button_style"] for d in dnas}
    grad_strats = {d["gradient_dna"]["strategy"] for d in dnas}
    layouts = {d["layout_and_spacing"]["layout_archetype"] for d in dnas}
    light_srcs = {d["elevation_and_light"]["light_source"] for d in dnas}
    assert len(corner_shapes) >= 3, f"Expected >=3 distinct corner shapes, got {corner_shapes}"
    assert len(btn_styles) >= 3, f"Expected >=3 distinct button styles, got {btn_styles}"
    assert len(grad_strats) == 4, f"Expected 4 distinct gradient strategies, got {grad_strats}"
    assert len(layouts) == 4, f"Expected 4 distinct layout archetypes, got {layouts}"
    assert len(light_srcs) == 4, f"Expected 4 distinct light sources, got {light_srcs}"
    assert dnas[0]["layout_and_spacing"]["density"] == "expansive"
    assert dnas[1]["layout_and_spacing"]["density"] == "editorial_compact"
    dtcg = build_dtcg_morphology_tokens(dnas[0])
    assert dtcg["shadow"]["card"]["$type"] == "shadow"
    assert "@supports (corner-shape: round)" in build_corner_shape_supports_css(dnas[0])
    assert dnas[0]["corner_geometry"]["corner_shape"] != "bevel", "Default #1 must use smooth corner geometry"
    variants = compile_design_dna_variants(charts[0]["sig"], brand_seed="VAR_TEST")
    assert len(variants) == 6
    assert len({v["id"] for v in variants}) == 6
    assert len({v["layout_and_spacing"]["layout_archetype"] for v in variants}) == 6
    assert len({v["corner_geometry"]["button_style"] for v in variants}) == 6
    print(f"✅ ORACULO_MORPHOLOGY v{ENGINE_VERSION} UNIT TESTS PASSED (8-domain DNA, 6 variants, DTCG 2025.10 + corner-shape)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Oráculo 8-Domain Morphology Engine v{ENGINE_VERSION}")
    parser.add_argument("--brief", type=Path, default=None)
    parser.add_argument("--shards", type=Path, default=None)
    parser.add_argument("--brandbook", type=Path, default=None)
    parser.add_argument("--archetype", default="editorial_brand")
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()

    if args.test:
        return run_unit_tests()

    sig = extract_metaphysical_signature(args.brief, args.shards, args.brandbook)
    dna = compile_design_dna(sig, vertical_archetype=args.archetype)
    print(json.dumps({"signature": sig, "design_dna": dna}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
