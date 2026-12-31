"""Dependency-free procedural SVG artwork for original production placeholders.

This provider creates simple 2D concept art locally. It does not imitate existing
franchises or use external assets, but procedural output is not a guarantee of
global uniqueness or legal clearance.
"""
from __future__ import annotations

from hashlib import sha256
from html import escape


class ProceduralSVGProvider:
    """Create deterministic, stylised SVG environment and character artwork."""

    def _palette(self, seed: str) -> tuple[str, str, str]:
        digest = sha256(seed.encode("utf-8")).digest()
        hue = int.from_bytes(digest[:2], "big") % 360
        accent = (hue + 42 + digest[2] % 70) % 360
        return (
            f"hsl({hue}, 32%, 13%)",
            f"hsl({accent}, 58%, 52%)",
            f"hsl({(hue + 180) % 360}, 42%, 76%)",
        )

    def create_environment(self, title: str, description: str) -> str:
        """Return a self-contained, original 16:9 environment illustration."""
        if not title.strip() or not description.strip():
            raise ValueError("Environment title and description are required.")
        background, accent, light = self._palette(title + description)
        safe_title = escape(title)
        safe_description = escape(description[:150])
        digest = sha256(description.encode("utf-8")).digest()
        hill = 330 + digest[0] % 100
        moon_x = 760 + digest[1] % 170
        return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720">
<defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="{background}"/><stop offset="1" stop-color="#28394a"/></linearGradient><radialGradient id="glow"><stop stop-color="{light}" stop-opacity=".8"/><stop offset="1" stop-color="{light}" stop-opacity="0"/></radialGradient></defs>
<rect width="1280" height="720" fill="url(#sky)"/>
<circle cx="{moon_x}" cy="160" r="145" fill="url(#glow)"/><circle cx="{moon_x}" cy="160" r="54" fill="{light}" opacity=".85"/>
<path d="M0 {hill+90} Q250 {hill-70} 520 {hill+65} T1280 {hill+10} V720 H0Z" fill="#182b32"/>
<path d="M0 {hill+175} Q280 {hill+20} 610 {hill+165} T1280 {hill+115} V720 H0Z" fill="{accent}" opacity=".32"/>
<path d="M0 610 Q340 550 650 625 T1280 590 V720 H0Z" fill="#101a24"/>
<g fill="{accent}" opacity=".72"><rect x="150" y="390" width="90" height="220"/><path d="M130 390 L195 310 L260 390Z"/><rect x="180" y="470" width="24" height="52" fill="{light}"/><rect x="1000" y="430" width="110" height="180"/><path d="M980 430 L1055 350 L1130 430Z"/></g>
<g fill="{light}" opacity=".7"><circle cx="120" cy="115" r="2"/><circle cx="360" cy="190" r="3"/><circle cx="560" cy="90" r="2"/><circle cx="1110" cy="260" r="2"/><circle cx="900" cy="340" r="2"/></g>
<text x="48" y="650" fill="{light}" font-family="sans-serif" font-size="24" opacity=".8">{safe_title}</text>
<desc>{safe_description}</desc></svg>"""

    def create_animated_character(
        self,
        name: str,
        visual_identity: str,
        *,
        expression: str = "curious",
        motion: str = "idle",
        transparent_background: bool = False,
    ) -> str:
        """Return a self-animating SVG character using lightweight SVG SMIL.

        Animation is supported by modern SVG viewers/browsers. It is not an MP4
        and must be rasterised frame-by-frame by a later video-rendering stage.
        """
        if not name.strip() or not visual_identity.strip():
            raise ValueError("Character name and visual identity are required.")
        expressions = {"curious", "happy", "afraid", "sad", "neutral"}
        motions = {"idle", "wave", "surprised"}
        if expression not in expressions:
            raise ValueError(f"Unsupported expression: {expression}")
        if motion not in motions:
            raise ValueError(f"Unsupported motion: {motion}")
        background, accent, light = self._palette(name + visual_identity)
        safe_name = escape(name)
        safe_identity = escape(visual_identity[:180])
        digest = sha256((name + visual_identity).encode("utf-8")).digest()
        hair = "#171923" if digest[0] % 2 else "#34251f"
        eye_gap = 12 + digest[1] % 9
        mouth = {
            "curious": "M285 405 Q320 425 355 405",
            "happy": "M280 398 Q320 455 360 398",
            "afraid": "M292 420 Q320 380 348 420",
            "sad": "M280 425 Q320 390 360 425",
            "neutral": "M290 410 L350 410",
        }[expression]
        arm_animation = (
            '<animateTransform attributeName="transform" type="rotate" '
            'values="0 430 535;-24 430 535;0 430 535" dur="1.4s" repeatCount="indefinite"/>'
            if motion == "wave" else
            '<animateTransform attributeName="transform" type="rotate" '
            'values="0 430 535;5 430 535;0 430 535" dur="2.8s" repeatCount="indefinite"/>'
        )
        bob = "0;-7;0" if motion != "surprised" else "0;-22;0"
        backdrop = "" if transparent_background else (
            f'<rect width="640" height="800" fill="url(#back)"/>'
            f'<circle cx="320" cy="275" r="190" fill="{accent}" opacity=".16"/>'
        )
        return f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="640" height="800" viewBox="0 0 640 800">
<title>{safe_name} — animated character concept</title><desc>{safe_identity}</desc>
<defs><linearGradient id="back" x2="1" y2="1"><stop stop-color="{background}"/><stop offset="1" stop-color="#39495a"/></linearGradient></defs>
{backdrop}
<g>
<animateTransform attributeName="transform" type="translate" values="0 0;0 {bob};0 0" dur="2.4s" repeatCount="indefinite"/>
<path d="M105 800 Q120 535 245 500 L395 500 Q520 535 535 800Z" fill="{accent}"/>
<path d="M245 490 L245 560 L320 625 L395 560 L395 490Z" fill="{light}" opacity=".85"/>
<g transform="translate(0 0)">
<ellipse cx="320" cy="330" rx="130" ry="165" fill="#a9785d"/>
<path d="M190 320 Q165 120 320 125 Q475 120 450 330 Q420 220 365 210 Q285 260 190 235Z" fill="{hair}"/>
<path d="M205 330 Q190 250 220 205 Q195 350 215 390Z M435 330 Q450 250 420 205 Q445 350 425 390Z" fill="{hair}"/>
<g fill="#201b1b"><ellipse cx="{320-eye_gap*2}" cy="335" rx="12" ry="8"/><ellipse cx="{320+eye_gap*2}" cy="335" rx="12" ry="8"/></g>
<path d="{mouth}" fill="none" stroke="#512e2c" stroke-width="7" stroke-linecap="round"/>
<path d="M250 540 L320 625 L390 540" fill="none" stroke="{light}" stroke-width="8" opacity=".7"/>
</g>
<g transform="translate(0 0)"><path d="M420 540 Q485 560 475 650" fill="none" stroke="{accent}" stroke-width="48" stroke-linecap="round">{arm_animation}</path></g>
</g>
<text x="32" y="748" fill="{light}" font-family="sans-serif" font-size="30">{safe_name}</text>
</svg>"""

    def create_character_frame(
        self,
        name: str,
        visual_identity: str,
        *,
        frame_index: int,
        frame_count: int,
        expression: str = "curious",
        motion: str = "idle",
        transparent_background: bool = False,
    ) -> str:
        """Return one deterministic, static SVG frame from a procedural motion cycle."""
        import math
        import re

        if frame_count < 2 or not 0 <= frame_index < frame_count:
            raise ValueError("Frame index must be within a sequence of at least two frames.")
        svg = self.create_animated_character(
            name, visual_identity, expression=expression, motion=motion,
            transparent_background=transparent_background,
        )
        phase = 2 * math.pi * frame_index / frame_count
        bob = -7 * math.sin(phase) if motion != "surprised" else -22 * math.sin(phase)
        rotation = -24 * max(0.0, math.sin(phase)) if motion == "wave" else 5 * math.sin(phase)
        animations = list(re.finditer(r"<animateTransform\b[^>]*/>", svg))
        for match in reversed(animations):
            tag_match = list(re.finditer(r"<([A-Za-z][\w:-]*)\b[^>]*>", svg[:match.start()]))[-1]
            tag = tag_match.group(0)
            if 'type="translate"' in match.group(0):
                transform = f'transform="translate(0 {bob:.3f})"'
            else:
                transform = f'transform="rotate({rotation:.3f} 430 535)"'
            updated_tag = tag[:-1] + " " + transform + ">"
            svg = svg[:tag_match.start()] + updated_tag + svg[tag_match.end():match.start()] + svg[match.end():]
        return svg

    def create_character(self, name: str, visual_identity: str) -> str:
        """Return a stylised, original character concept portrait."""
        if not name.strip() or not visual_identity.strip():
            raise ValueError("Character name and visual identity are required.")
        background, accent, light = self._palette(name + visual_identity)
        safe_name = escape(name)
        safe_identity = escape(visual_identity[:180])
        digest = sha256((name + visual_identity).encode("utf-8")).digest()
        hair = "#171923" if digest[0] % 2 else "#34251f"
        eye_gap = 12 + digest[1] % 9
        return f"""<svg xmlns="http://www.w3.org/2000/svg" width="640" height="800" viewBox="0 0 640 800">
<defs><linearGradient id="back" x2="1" y2="1"><stop stop-color="{background}"/><stop offset="1" stop-color="#39495a"/></linearGradient></defs>
<rect width="640" height="800" fill="url(#back)"/><circle cx="320" cy="275" r="190" fill="{accent}" opacity=".16"/>
<path d="M105 800 Q120 535 245 500 L395 500 Q520 535 535 800Z" fill="{accent}"/>
<path d="M245 490 L245 560 L320 625 L395 560 L395 490Z" fill="{light}" opacity=".85"/>
<ellipse cx="320" cy="330" rx="130" ry="165" fill="#a9785d"/>
<path d="M190 320 Q165 120 320 125 Q475 120 450 330 Q420 220 365 210 Q285 260 190 235Z" fill="{hair}"/>
<path d="M205 330 Q190 250 220 205 Q195 350 215 390Z M435 330 Q450 250 420 205 Q445 350 425 390Z" fill="{hair}"/>
<g fill="#201b1b"><ellipse cx="{320-eye_gap*2}" cy="335" rx="12" ry="8"/><ellipse cx="{320+eye_gap*2}" cy="335" rx="12" ry="8"/></g>
<path d="M285 405 Q320 425 355 405" fill="none" stroke="#512e2c" stroke-width="7" stroke-linecap="round"/>
<path d="M250 540 L320 625 L390 540" fill="none" stroke="{light}" stroke-width="8" opacity=".7"/>
<text x="32" y="748" fill="{light}" font-family="sans-serif" font-size="30">{safe_name}</text>
<desc>{safe_identity}</desc></svg>"""
