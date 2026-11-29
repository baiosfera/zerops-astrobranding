#!/usr/bin/env python3
"""
pb19_craft_gate.py — Zero-Token Deterministic Playbook 19 Craft, SEO-AEO-GEO & Ads-First Gate (v1.0).
Validates Astro 5 SSR repositories against Playbook 19 invariants without spending LLM tokens:
- PRODUCT.md & DESIGN.md (refusals + 1440/390 viewport criteria)
- Zero transition-all / transition: all
- Zero decorative 01/02/03 counters or uppercase eyebrows above H1/H2
- Zero gradient text or stacked border + heavy shadow-xl/2xl ghost cards
- Zero banned overused AI font families or phantom CSS fonts not bundled in package.json / public/fonts
- At most 1 choreographed motion focal block per .astro page
- Symmetric privacy consent buttons (zero dark-pattern nudging)
- SEO-AEO-GEO (<link rel="describedby" href="/llms.txt">, JSON-LD, robots.txt, llms.txt) & aria-busy on async forms
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import json
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, List


ENGINE_VERSION = "1.1"

BANNED_AI_FONTS = (
    "inter",
    "plus jakarta sans",
    "space grotesk",
    "fraunces",
    "instrument serif",
    "dm sans",
    "outfit",
    "syne",
)

GENERIC_SYSTEM_FONTS = {
    "system-ui",
    "sans-serif",
    "serif",
    "monospace",
    "ui-sans-serif",
    "ui-serif",
    "ui-monospace",
    "arial",
    "helvetica",
    "helvetica neue",
    "times new roman",
    "georgia",
    "courier new",
    "inherit",
    "initial",
    "unset",
}

SCAN_EXTENSIONS = {".astro", ".tsx", ".ts", ".css"}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"[pb19_craft_gate] warning reading {path}: {exc}", file=sys.stderr)
        return ""


def _iter_src_files(root: Path) -> List[Path]:
    src = root / "src"
    if not src.is_dir():
        return []
    files: List[Path] = []
    for p in sorted(src.rglob("*")):
        if p.is_file() and p.suffix in SCAN_EXTENSIONS and "node_modules" not in p.parts:
            files.append(p)
    return files


def _check_docs(root: Path, failures: List[Dict[str, str]]) -> None:
    prod = root / "PRODUCT.md"
    des = root / "DESIGN.md"
    if not prod.is_file():
        failures.append({"rule": "product_md_required", "file": "PRODUCT.md", "detail": "Missing PRODUCT.md at repo root."})
    if not des.is_file():
        failures.append({"rule": "design_md_required", "file": "DESIGN.md", "detail": "Missing DESIGN.md at repo root."})
        return
    txt = _read_text(des).lower()
    if "refusal" not in txt and "rechazo" not in txt and "prohibid" not in txt:
        failures.append({"rule": "design_md_refusals", "file": "DESIGN.md", "detail": "DESIGN.md must explicitly declare refusals / prohibited patterns."})
    if "1440" not in txt or "390" not in txt:
        failures.append({"rule": "design_md_viewports", "file": "DESIGN.md", "detail": "DESIGN.md must declare desktop (1440) and mobile (390) viewport criteria."})


def _check_fonts(root: Path, failures: List[Dict[str, str]], warnings: List[Dict[str, str]]) -> None:
    pkg_path = root / "package.json"
    installed_pkgs: set[str] = set()
    if pkg_path.is_file():
        try:
            pkg_data = json.loads(_read_text(pkg_path))
            for section in ("dependencies", "devDependencies"):
                installed_pkgs.update((pkg_data.get(section) or {}).keys())
        except json.JSONDecodeError as exc:
            print(f"[pb19_craft_gate] warning parsing {pkg_path}: {exc}", file=sys.stderr)

    public_fonts_dir = root / "public" / "fonts"
    local_woff2 = [p.stem.lower() for p in public_fonts_dir.glob("*.woff2")] if public_fonts_dir.is_dir() else []

    styles_dir = root / "src" / "styles"
    if not styles_dir.is_dir():
        return

    for css_file in sorted(styles_dir.rglob("*.css")):
        content = _read_text(css_file)
        rel = str(css_file.relative_to(root))

        for banned in BANNED_AI_FONTS:
            if re.search(rf"""["']\s*{re.escape(banned)}\s*["']""", content, flags=re.IGNORECASE):
                failures.append({
                    "rule": "banned_ai_font",
                    "file": rel,
                    "detail": f"Overused AI font '{banned}' referenced in stylesheet.",
                })

        for match in re.finditer(r"--font-(?:display|body)(?:-stack)?\s*:\s*([^;]+);", content):
            rhs = match.group(1)
            for q in re.findall(r"""["']([^"']+)["']""", rhs):
                fam_norm = q.strip().lower()
                if fam_norm in GENERIC_SYSTEM_FONTS or fam_norm.endswith("fallback"):
                    continue
                slug_base = re.sub(r"\s+variable$", "", fam_norm).replace(" ", "-")
                has_pkg = any(
                    slug_base in p.lower()
                    for p in installed_pkgs
                    if p.startswith("@fontsource")
                )
                has_local = any(slug_base in wf for wf in local_woff2)
                if not has_pkg and not has_local:
                    failures.append({
                        "rule": "phantom_font_family",
                        "file": rel,
                        "detail": f"Font '{q}' declared in CSS variable without matching @fontsource* package or public/fonts/*.woff2.",
                    })

        if "prefers-reduced-motion" not in content:
            warnings.append({
                "rule": "reduced_motion_css",
                "file": rel,
                "detail": "Stylesheet lacks @media (prefers-reduced-motion: reduce) guard.",
            })


def _strip_at_layer_blocks(css_text: str) -> str:
    """Returns CSS with top-level `@layer <name> { ... }` blocks removed."""
    out: List[str] = []
    i = 0
    n = len(css_text)
    for m in re.finditer(r"@layer\b[^{;]*\{", css_text):
        if m.start() < i:
            continue
        out.append(css_text[i:m.start()])
        depth = 1
        j = m.end()
        while j < n and depth > 0:
            ch = css_text[j]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            j += 1
        i = j
    out.append(css_text[i:])
    return "".join(out)


def _check_ui_files(root: Path, failures: List[Dict[str, str]], warnings: List[Dict[str, str]]) -> None:
    files = _iter_src_files(root)
    has_describedby = False
    has_json_ld = False

    styles_dir = root / "src" / "styles"
    if styles_dir.is_dir():
        for css_file in sorted(styles_dir.glob("*.css")):
            css_txt = _read_text(css_file)
            if '@import "tailwindcss"' in css_txt or "@import 'tailwindcss'" in css_txt:
                unlayered = _strip_at_layer_blocks(css_txt)
                # Ignore comments and @media/@keyframes wrappers while catching bare HTML element selectors
                cleaned = re.sub(r"/\*.*?\*/", "", unlayered, flags=re.S)
                if re.search(r"(?m)^\s*(?:html|body|h[1-6]|a|p)\b(?:\s*,\s*(?:html|body|h[1-6]|a|p)\b)*\s*\{", cleaned):
                    failures.append({
                        "rule": "no_unlayered_css_element_rules",
                        "file": str(css_file.relative_to(root)),
                        "detail": "Tailwind v4 unlayered element selectors (html/body/h1..h6/a/p) override @layer utilities; wrap them inside @layer base { ... }.",
                    })

    for path in files:
        rel = str(path.relative_to(root))
        txt = _read_text(path)

        if re.search(r"\btransition-all\b|transition\s*:\s*all\b", txt):
            failures.append({
                "rule": "no_transition_all",
                "file": rel,
                "detail": "Found forbidden 'transition-all' / 'transition: all'. Use explicit properties (transition-colors, transition-transform).",
            })

        if re.search(r"bg-clip-text[^>]*text-transparent|text-transparent[^>]*bg-clip-text", txt):
            failures.append({
                "rule": "no_gradient_text",
                "file": rel,
                "detail": "Found forbidden gradient text ('bg-clip-text' + 'text-transparent').",
            })

        if re.search(r'\bborder\b[^"\n]*\bshadow-(?:xl|2xl)\b|\bshadow-(?:xl|2xl)\b[^"\n]*\bborder\b', txt):
            failures.append({
                "rule": "single_elevation_rule",
                "file": rel,
                "detail": "Stacked border + heavy shadow-xl/2xl detected. Declare elevation once (1px border OR soft offset shadow).",
            })

        # Decorative 01 / 02 / 03 labels in markup or index arrays
        if re.search(r"""index\s*:\s*["']0[1-9]["']|>\s*0[1-9]\s*/\s*""", txt):
            failures.append({
                "rule": "no_decorative_numbering",
                "file": rel,
                "detail": "Decorative sequential numbering ('01', '01 /') detected.",
            })

        # Uppercase wide-tracked eyebrows right before h1/h2
        if re.search(r"uppercase[^>\n]*tracking-(?:wide|wider|widest|\[)[^<]*</(?:span|p|div)>\s*<h[12]\b", txt, flags=re.S):
            failures.append({
                "rule": "no_uppercase_eyebrow",
                "file": rel,
                "detail": "Uppercase tracked eyebrow found directly above <h1> or <h2>.",
            })

        if path.suffix == ".astro":
            focal_hits = len(re.findall(r"\bdata-(?:reveal|motion-focal)\b", txt))
            if focal_hits > 1:
                failures.append({
                    "rule": "single_choreographed_moment",
                    "file": rel,
                    "detail": f"Found {focal_hits} data-reveal/data-motion-focal markers; PB19 allows at most 1 focal choreographed moment per page.",
                })
            muted_prose_hits = len(re.findall(r"<p\b[^>]*class=\"[^\"]*text-(?:xs|sm)[^\"]*text-\[var\(--brand-muted\)", txt))
            if muted_prose_hits >= 4:
                warnings.append({
                    "rule": "muted_prose_overuse",
                    "file": rel,
                    "detail": f"Found {muted_prose_hits} <p> prose blocks using --brand-muted; reserve --brand-muted for metadata and use --brand-text-body (>=12:1 AAA) for readable body copy.",
                })

        if "cookie" in path.name.lower() or "consent" in path.name.lower():
            btn_classes = re.findall(r"<button\b[^>]*class=\"([^\"]+)\"", txt, flags=re.S)
            if len(btn_classes) >= 2:
                primary_filled = [c for c in btn_classes if "bg-[var(--brand-primary" in c or "bg-indigo-" in c]
                if 0 < len(primary_filled) < len(btn_classes):
                    failures.append({
                        "rule": "symmetric_privacy_buttons",
                        "file": rel,
                        "detail": "Privacy consent buttons must share symmetric visual weight (avoid filled primary accept vs outline-only reject).",
                    })

        if "<form" in txt and ("submitting" in txt or "loading" in txt or "disabled=" in txt):
            if "aria-busy" not in txt:
                warnings.append({
                    "rule": "form_aria_busy",
                    "file": rel,
                    "detail": "Async form with loading/disabled state should expose aria-busy.",
                })

        if 'rel="describedby"' in txt and "/llms.txt" in txt:
            has_describedby = True
        if "application/ld+json" in txt:
            has_json_ld = True

    if (root / "src" / "layouts").is_dir():
        if not has_describedby:
            failures.append({
                "rule": "seo_describedby_llms",
                "file": "src/layouts/",
                "detail": 'Missing <link rel="describedby" href="/llms.txt" /> in layout.',
            })
        if not has_json_ld:
            warnings.append({
                "rule": "seo_json_ld",
                "file": "src/layouts/",
                "detail": "No application/ld+json Schema.org script detected in src/.",
            })

    pages_dir = root / "src" / "pages"
    if pages_dir.is_dir():
        for req_route in ("robots.txt.ts", "llms.txt.ts"):
            if not (pages_dir / req_route).is_file():
                warnings.append({
                    "rule": f"missing_{req_route}",
                    "file": f"src/pages/{req_route}",
                    "detail": f"Expected host-aware {req_route} endpoint.",
                })


def audit_repo(root: Path, strict: bool = False) -> Dict[str, Any]:
    failures: List[Dict[str, str]] = []
    warnings: List[Dict[str, str]] = []

    _check_docs(root, failures)
    _check_fonts(root, failures, warnings)
    _check_ui_files(root, failures, warnings)

    passed = len(failures) == 0 and (not strict or len(warnings) == 0)
    return {
        "engine": f"pb19_craft_gate.py v{ENGINE_VERSION}",
        "root": str(root),
        "passed": passed,
        "failure_count": len(failures),
        "warning_count": len(warnings),
        "failures": failures,
        "warnings": warnings,
    }


def run_self_tests() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        troot = Path(tmp)
        (troot / "src" / "styles").mkdir(parents=True)
        (troot / "src" / "layouts").mkdir(parents=True)
        (troot / "src" / "pages").mkdir(parents=True)
        (troot / "src" / "components").mkdir(parents=True)

        (troot / "package.json").write_text(
            json.dumps({"dependencies": {"@fontsource-variable/source-serif-4": "^5.0.0"}}),
            encoding="utf-8",
        )
        (troot / "PRODUCT.md").write_text("# PRODUCT\nReal truth.\n", encoding="utf-8")
        (troot / "DESIGN.md").write_text("# DESIGN\nRefusals: none. Viewports: 1440x900 and 390x844.\n", encoding="utf-8")
        (troot / "src" / "styles" / "theme.css").write_text(
            '@import "tailwindcss";\n:root { --font-display: "Source Serif 4 Variable", serif; }\n@layer base { body { color: var(--brand-text-body); } }\n@media (prefers-reduced-motion: reduce) {}\n',
            encoding="utf-8",
        )
        (troot / "src" / "layouts" / "BaseLayout.astro").write_text(
            '<link rel="describedby" href="/llms.txt" /><script type="application/ld+json">{}</script>',
            encoding="utf-8",
        )
        (troot / "src" / "pages" / "robots.txt.ts").write_text("export const GET = () => new Response('ok');", encoding="utf-8")
        (troot / "src" / "pages" / "llms.txt.ts").write_text("export const GET = () => new Response('ok');", encoding="utf-8")
        (troot / "src" / "pages" / "index.astro").write_text(
            '<section data-motion-focal><a class="transition-colors">Go</a></section>',
            encoding="utf-8",
        )
        (troot / "src" / "components" / "CookieConsent.astro").write_text(
            '<button class="border">Aceptar</button><button class="border">Esenciales</button>',
            encoding="utf-8",
        )

        clean_res = audit_repo(troot, strict=True)
        assert clean_res["passed"], f"Expected clean fixture to pass, got: {clean_res}"

        # Introduce deliberate PB19 violations and verify detection
        (troot / "src" / "styles" / "theme.css").write_text(
            '@import "tailwindcss";\nbody { color: #999; }\n@media (prefers-reduced-motion: reduce) {}\n',
            encoding="utf-8",
        )
        (troot / "src" / "pages" / "index.astro").write_text(
            '<section data-reveal><span class="uppercase tracking-wider">Label</span><h1>Hi</h1>'
            '<div class="border shadow-xl transition-all bg-clip-text text-transparent">01</div></section>'
            '<section data-reveal><span>01 /</span></section>'
            + "".join('<p class="text-sm text-[var(--brand-muted)]">Muted prose block.</p>' for _ in range(4)),
            encoding="utf-8",
        )
        bad_res = audit_repo(troot, strict=True)
        rules_hit = {f["rule"] for f in bad_res["failures"]}
        warn_hit = {w["rule"] for w in bad_res["warnings"]}
        assert not bad_res["passed"]
        for expected in ("no_transition_all", "no_gradient_text", "single_elevation_rule", "single_choreographed_moment", "no_uppercase_eyebrow", "no_unlayered_css_element_rules"):
            assert expected in rules_hit, f"Expected rule {expected} in {rules_hit}"
        assert "muted_prose_overuse" in warn_hit, f"Expected muted_prose_overuse warning in {warn_hit}"

    print(f"✅ PB19_CRAFT_GATE v{ENGINE_VERSION} SELF-TESTS PASSED")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="pb19-craft-gate", description=f"Zero-Token PB19 Craft Gate (v{ENGINE_VERSION})")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Astro repo root directory")
    parser.add_argument("--strict", action="store_true", help="Fail on warnings as well as errors")
    parser.add_argument("--json", action="store_true", help="Print JSON report")
    parser.add_argument("--test", action="store_true", help="Run self-contained tests")
    args = parser.parse_args()

    if args.test:
        return run_self_tests()

    res = audit_repo(args.root.resolve(), strict=args.strict)
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        status = "PASSED" if res["passed"] else "FAILED"
        print(f"PB19 Craft Gate ({status}): {res['failure_count']} failure(s), {res['warning_count']} warning(s)")
        for item in res["failures"]:
            print(f"  ❌ [{item['rule']}] {item['file']}: {item['detail']}")
        for item in res["warnings"]:
            print(f"  ⚠️ [{item['rule']}] {item['file']}: {item['detail']}")
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
