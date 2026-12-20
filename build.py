"""Generates assets/*.svg for the profile README.

GitHub shows README SVGs as <img>: no scripts and no external files, so each SVG
carries its own subset of the fonts and its own screenshot.

Run: uv run --with fonttools --with brotli --with pillow build.py <portfolio>/public
"""
import base64, functools, io, math, pathlib, sys, urllib.request
from html import escape
from xml.dom.minidom import parseString

from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from PIL import Image, ImageOps

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "assets"
CACHE = ROOT / ".cache"
SHOTS = pathlib.Path(sys.argv[1])
GF = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
FONTS = {
    "Playfair": ("playfairdisplay/PlayfairDisplay%5Bwght%5D.ttf", {"wght": 800}),
    "Asap": ("asap/Asap%5Bwdth,wght%5D.ttf", {"wght": 400, "wdth": 100}),
}


@functools.cache
def load(name):
    path, axes = FONTS[name]
    src = CACHE / f"{name}.ttf"
    if not src.exists():
        CACHE.mkdir(exist_ok=True)
        src.write_bytes(urllib.request.urlopen(GF + path, timeout=60).read())
    buf = io.BytesIO()
    instantiateVariableFont(TTFont(src), axes).save(buf)
    return buf.getvalue()


def text_width(name, text, size):
    font = TTFont(io.BytesIO(load(name)))
    cmap, hmtx = font.getBestCmap(), font["hmtx"]
    return sum(hmtx[cmap[ord(c)]][0] for c in text) * size / font["head"].unitsPerEm


def font_css(name, text):
    font = TTFont(io.BytesIO(load(name)))
    opts = Options()
    opts.flavor = "woff2"
    opts.layout_features += ["lnum"]
    sub = Subsetter(opts)
    sub.populate(text=text)
    sub.subset(font)
    missing = set(text) - {chr(c) for c in font.getBestCmap()}
    assert not missing, f"{name} has no glyph for {missing}"
    font.flavor = "woff2"
    buf = io.BytesIO()
    font.save(buf)
    b64 = base64.b64encode(buf.getvalue()).decode()
    return f"@font-face{{font-family:{name};src:url(data:font/woff2;base64,{b64})}}"


def t(x, y, size, text, fill="#fff", font="Asap", extra="", fit=None):
    assert fit is None or text_width(font, text, size) <= fit, f"too wide: {text}"
    return (font, text, f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" fill="{fill}" {extra}>{escape(text)}</text>')


def write(name, w, h, parts, css=""):
    texts = {}
    for p in parts:
        if isinstance(p, tuple):
            texts[p[0]] = texts.get(p[0], "") + p[1]
    css = "".join(font_css(f, s) for f, s in texts.items()) + css
    body = "".join(p[2] if isinstance(p, tuple) else p for p in parts)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><style>{css}</style>{body}</svg>'
    parseString(svg)  # fails here instead of as a broken image on GitHub
    (OUT / name).write_text(svg)
    print(f"{name}: {len(svg) // 1024} KB")


def contour(cx, cy, r, phase):
    pts = []
    for i in range(48):
        a = i / 48 * math.tau
        k = r * (1 + 0.20 * math.sin(2 * a + phase) + 0.10 * math.sin(3 * a - 1.7 * phase) + 0.04 * math.sin(5 * a + 2 * phase))
        pts.append((cx + 1.25 * k * math.cos(a), cy + k * math.sin(a)))
    d = ""
    for i in range(48):
        p0, p1, p2, p3 = (pts[(i + j) % 48] for j in (-1, 0, 1, 2))
        if not d:
            d = f"M{p1[0]:.1f} {p1[1]:.1f}"
        c = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6, p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += "C" + " ".join(f"{v:.1f}" for v in (*c, *p2))
    return d + "Z"


def banner(name, w, h, cx, cy, r, text):
    n = 22
    lines = "".join(
        f'<path d="{contour(cx, cy, r * (0.16 + 0.84 * i / (n - 1)), 0.6 + i * 0.045)}" stroke-opacity="{0.25 + 0.6 * i / (n - 1):.2f}" style="animation-delay:-{i * 0.45:.2f}s"/>'
        for i in range(n)
    )
    css = (
        f"path{{transform-origin:{cx}px {cy}px;animation:drift 18s ease-in-out infinite alternate}}"
        "@keyframes drift{from{transform:rotate(-7deg) scale(.97)}to{transform:rotate(7deg) scale(1.04)}}"
        "@media(prefers-reduced-motion:reduce){path{animation:none}}"
    )
    write(name, w, h, [
        f'<clipPath id="c"><rect width="{w}" height="{h}" rx="14"/></clipPath><g clip-path="url(#c)"><rect width="{w}" height="{h}" fill="#000"/>'
        f'<g fill="none" stroke="#fff" stroke-width="1">{lines}</g></g>'
        f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="13.5" fill="none" stroke="#262626"/>',
        *text,
    ], css)


def card(slug, shot, title, desc, tech):
    w, h, iw, ih = 420, 376, 380, 200
    im = Image.open(SHOTS / shot).convert("RGB")
    im = ImageOps.fit(im, (iw * 2, ih * 2), Image.LANCZOS, centering=(0, 0))
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=82)
    img = base64.b64encode(buf.getvalue()).decode()
    write(f"project-{slug}.svg", w, h, [
        f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="13.5" fill="#0a0a0a" stroke="#262626"/>'
        f'<clipPath id="s"><rect x="20" y="20" width="{iw}" height="{ih}" rx="6"/></clipPath>'
        f'<image x="20" y="20" width="{iw}" height="{ih}" clip-path="url(#s)" href="data:image/webp;base64,{img}"/>'
        f'<path d="M{w - 31} 250l9-9m-7 0h7v7" fill="none" stroke="#a3a3a3" stroke-width="1.5"/>',
        t(20, 256, 23, title, font="Playfair", extra='style="font-variant-numeric:lining-nums"'),
        *(t(20, 286 + i * 21, 15, line, "#d4d4d4", fit=iw) for i, line in enumerate(desc)),
        t(20, 353, 13, tech, "#a3a3a3"),
    ])


STACK = [
    ("AI", "Claude API, OpenAI API, Gemini, MCP, pgvector, Claude Code"),
    ("Backend", "Node.js, TypeScript, Python, FastAPI, GraphQL"),
    ("Data", "PostgreSQL, MongoDB, Redis, Prisma, BullMQ"),
    ("Frontend", "React, Next.js, Tailwind CSS, Sass"),
    ("Commerce", "VTEX FastStore, VTEX IO"),
    ("Delivery", "Docker, GitHub Actions, Grafana, Playwright, Lighthouse CI"),
]


def node(x, y, w, h, title, lines):
    return [
        f'<rect x="{x}.5" y="{y}.5" width="{w}" height="{h}" rx="8" fill="#141414" stroke="#333"/>',
        t(x + 16, y + 29, 16, title, fit=w - 32),
        *(t(x + 16, y + 51 + i * 19, 14, line, "#a3a3a3", fit=w - 32) for i, line in enumerate(lines)),
    ]


def system(name, w, h, nodes, links):
    css = (
        "path{fill:none;stroke:#fff;stroke-opacity:.75;stroke-dasharray:3 7;animation:flow 1.6s linear infinite}"
        "@keyframes flow{to{stroke-dashoffset:-20}}"
        "@media(prefers-reduced-motion:reduce){path{animation:none}}"
    )
    write(name, w, h, [
        f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="13.5" fill="#0a0a0a" stroke="#262626"/>',
        *(f'<path d="{d}"/>' for d in links),
        *(p for n in nodes for p in node(*n)),
    ], css)


def stack(name, w, row, label_x, item_x, label_dy, item_dy, item_size):
    h = row * len(STACK) + 16
    parts = [f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="13.5" fill="#0a0a0a" stroke="#262626"/>']
    for i, (label, items) in enumerate(STACK):
        y = 8 + i * row
        if i:
            parts.append(f'<path d="M{label_x} {y}.5H{w - label_x}" stroke="#1f1f1f"/>')
        parts += [t(label_x, y + label_dy, 14, label, "#a3a3a3"), t(item_x, y + item_dy, item_size, items, "#f5f5f5", fit=w - label_x - item_x)]
    write(name, w, h, parts)


OUT.mkdir(exist_ok=True)
NAME, ROLE = "Felipe Marcelino", "Software Engineer, AI & Architecture"
banner("banner.svg", 846, 300, 765, 150, 152, [
    t(44, 144, 56, NAME, font="Playfair"),
    t(46, 186, 21, ROLE, "#f5f5f5"),
    t(46, 215, 16, "Forward Deployed | AI Engineer | LLM Agents, RAG, MCP", "#b3b3b3", fit=440),
])
banner("banner-mobile.svg", 390, 340, 300, 70, 150, [
    t(24, 196, 50, "Felipe", font="Playfair"),
    t(24, 246, 50, "Marcelino", font="Playfair"),
    t(25, 277, 18, ROLE, "#f5f5f5", fit=345),
    t(25, 300, 15, "Forward Deployed | AI Engineer", "#b3b3b3", fit=345),
    t(25, 320, 15, "LLM Agents, RAG, MCP", "#b3b3b3", fit=345),
])
for slug, text in (("ai", "AI systems I ship"), ("experience", "Experience"), ("stack", "Stack"), ("work", "Selected work")):
    for theme, fill in (("light", "#1f2328"), ("dark", "#f0f6fc")):
        write(f"heading-{slug}-{theme}.svg", math.ceil(text_width("Playfair", text, 26)) + 4, 36, [t(0, 27, 26, text, fill, "Playfair")])

CHANNELS = ("Channels", ["WhatsApp, web app,", "Claude, ChatGPT"])
AGENT = ("Agent orchestrator", ["Agent loop, tool calling,", "human handoff"])
RAG = ("RAG", ["Embeddings, pgvector, PostgreSQL"])
MCP = ("MCP tools", ["OAuth, confirmed write actions"])
MODELS = ("Models", ["Claude, GPT, Gemini, with fallback"])
EVALS = ("Evals and observability", ["Golden test sets, LLM-as-judge, traces, cost per model"])
system("ai-system.svg", 846, 372, [
    (28, 104, 166, 84, *CHANNELS), (276, 104, 200, 84, *AGENT),
    (558, 28, 260, 68, *RAG), (558, 112, 260, 68, *MCP), (558, 196, 260, 68, *MODELS),
    (28, 284, 790, 68, *EVALS),
], [
    "M194 146H276", "M476 146C520 146 514 62 558 62", "M476 146H558", "M476 146C520 146 514 230 558 230", "M376 188V284",
])
system("ai-system-mobile.svg", 390, 596, [
    (20, 20, 350, 68, "Channels", ["WhatsApp, web app, Claude, ChatGPT"]),
    (20, 116, 350, 68, "Agent orchestrator", ["Agent loop, tool calling, human handoff"]),
    (20, 212, 350, 68, *RAG), (20, 308, 350, 68, *MCP), (20, 404, 350, 68, *MODELS),
    (20, 500, 350, 76, "Evals and observability", ["Golden test sets, LLM-as-judge,", "traces, cost per model"]),
], [f"M195 {y}V{y + 28}" for y in (88, 184, 280, 376, 472)])
card("fasterchat", "fasterchat/fluxo-light.webp", "FasterChat",
     ["AI agents for WhatsApp with RAG, tool calling,", "LLM evals and handoff to a human."],
     "Next.js, Express, PostgreSQL, pgvector, BullMQ")
card("snappcheckout", "snapp/dashboard-light.webp", "SnappCheckout",
     ["Checkout with $10M+ in sales. Sellers run it", "from Claude or ChatGPT through its MCP server."],
     "React, Node.js, MongoDB, MCP, Claude API")
card("governa360", "governa360/dashboard.webp", "Governa360",
     ["Platform for elected officials to manage", "citizen requests, public works and budget."],
     "Next.js, FastAPI, GraphQL, PostgreSQL")
card("barbeariagendamento", "barbearia/dashboard.webp", "BarbeariAgendamento",
     ["Booking and finance for barbershops, used", "by 500+ people every week."],
     "React, Node.js, MongoDB, Redis")
stack("stack.svg", 846, 46, 28, 168, 28, 28, 16)
stack("stack-mobile.svg", 390, 66, 20, 20, 27, 50, 13)
