"""
services/avatar.py - Generates an illustrated SVG portrait for doctors who
have no uploaded photo, so the site never shows broken images and needs no
stock photos. Colours are picked deterministically from the doctor's id.
"""
from markupsafe import escape

PALETTES = [  # (background, coat accent, skin, hair)
    ("#dbeafe", "#0d6efd", "#f2c9a0", "#2b2118"),
    ("#d1fae5", "#059669", "#e0ac83", "#1f160f"),
    ("#ede9fe", "#6d28d9", "#c68b65", "#3a2a1f"),
    ("#fee2e2", "#dc2626", "#f1c27d", "#4a3426"),
    ("#e0f2fe", "#0284c7", "#d39b72", "#121212"),
    ("#fef3c7", "#d97706", "#e8b48c", "#2e1f14"),
]


def doctor_svg(doctor_id, name, gender=None):
    bg, accent, skin, hair = PALETTES[doctor_id % len(PALETTES)]
    initials = "".join(p[0] for p in name.replace("Dr.", "").split()[:2]).upper()
    long_hair = gender == "female"
    hair_back = (f'<path d="M62 92c-6-40 14-62 38-62s44 22 38 62c-4 22-8 40-8 40H70s-4-18-8-40z" fill="{hair}"/>'
                 if long_hair else "")
    hair_top = (f'<path d="M70 78c0-24 13-36 30-36s30 12 30 36c-8-12-18-16-30-16s-22 4-30 16z" fill="{hair}"/>')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200" role="img" aria-label="{escape(name)}">
  <rect width="200" height="200" fill="{bg}"/>
  <circle cx="160" cy="38" r="26" fill="#ffffff" opacity=".45"/>
  {hair_back}
  <path d="M30 200c4-38 30-58 70-58s66 20 70 58z" fill="#ffffff"/>
  <path d="M86 142h28l-14 26z" fill="{accent}" opacity=".85"/>
  <path d="M70 146l30 54 30-54" fill="none" stroke="#e5e7eb" stroke-width="3"/>
  <rect x="90" y="118" width="20" height="26" rx="8" fill="{skin}"/>
  <ellipse cx="100" cy="92" rx="30" ry="34" fill="{skin}"/>
  {hair_top}
  <circle cx="89" cy="94" r="3" fill="#1f2937"/><circle cx="111" cy="94" r="3" fill="#1f2937"/>
  <path d="M91 108q9 7 18 0" fill="none" stroke="#7c2d12" stroke-width="2.5" stroke-linecap="round"/>
  <path d="M72 150c-6 18 2 34 14 34" fill="none" stroke="#334155" stroke-width="4" stroke-linecap="round"/>
  <circle cx="88" cy="185" r="6" fill="#334155"/>
  <rect x="122" y="164" width="34" height="18" rx="9" fill="{accent}"/>
  <text x="139" y="177" font-family="Segoe UI, Arial, sans-serif" font-size="11" font-weight="700"
        fill="#ffffff" text-anchor="middle">{escape(initials)}</text>
</svg>"""
