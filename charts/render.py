#!/usr/bin/env python3
"""Draws every chart from the result files, in Portuguese, English and Spanish.

usage: python3 charts/render.py [LOCALE[,LOCALE]] [CHART ...]     output: charts/<locale>/*.webp

Needs Google Chrome (headless) and cwebp. Set CHROME if Chrome is somewhere else.
"""
import html
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
API = json.loads((ROOT / "api" / "results.json").read_text())  # both blocks together: api/merge.py
CONTROL = json.loads((ROOT / "api" / "results-rustc.json").read_text())
BUILD = json.loads((ROOT / "api" / "builds.json").read_text())
PROGRAMS = json.loads((ROOT / "programs" / "results.json").read_text())
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

# Only the two new languages get a color. The others are context, in gray, and every bar has its name beside it.
# The pair passes the contrast and color-blindness checks on the #0d1213 background.
GRAY = "#6f7f7a"
COLOR = {"blood": "#e5484d", "blood4": "#e5484d", "rattle": "#d28e05", "rust": GRAY, "go": GRAY, "node": GRAY}
NAME = {"blood": "Blood", "blood4": "Blood x4", "rattle": "Rattle", "rust": "Rust", "go": "Go", "node": "Node"}
FIVE = ["blood", "rattle", "rust", "go", "node"]
SIX = ["blood", "blood4", "rattle", "rust", "go", "node"]
ROUTES = ["health", "stats", "redirect", "create"]
INK, SOFT, FAINT, LINE, CARD = "#edf4ef", "#91a09a", "#74847e", "#1e2829", "#0d1213"
CSS = """
*{box-sizing:border-box;margin:0}
html,body{background:#070b0c}
body{width:800px;height:__H__px;padding:16px;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#edf4ef;overflow:hidden}
.card{background:#0d1213;border:1px solid #1e2829;border-radius:20px;height:100%;padding:28px 32px 22px;display:flex;flex-direction:column}
h1{font-size:25px;font-weight:700;letter-spacing:-.015em;line-height:1.2}
h2{font-size:16px;font-weight:650;letter-spacing:-.005em}
.sub{color:#91a09a;font-size:14.5px;margin-top:5px;line-height:1.45}
.note{margin-top:auto;color:#74847e;font-size:12.5px;padding-top:12px;line-height:1.4}
.two{display:grid;grid-template-columns:1fr 1fr;gap:26px 34px;margin-top:22px}
svg{display:block}
.card>svg{flex-shrink:0;align-self:flex-start}
svg text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
"""

LOCALES = ["pt", "en", "es"]
LANG = "pt"
TEXT = {  # key: (pt, en, es)
    "health": ("Só responder “ok”", "Just answer “ok”", "Solo responder “ok”"),
    "stats": ("Ler do banco", "Read from the database", "Leer de la base de datos"),
    "redirect": ("Redirecionar e somar clique", "Redirect and count the click", "Redirigir y sumar el clic"),
    "create": ("Criar link", "Create a link", "Crear un enlace"),
    "health.s": ("Só responder", "Just answer", "Solo responder"),
    "stats.s": ("Ler do banco", "Database read", "Leer de la base"),
    "redirect.s": ("Redirecionar", "Redirect", "Redirigir"),
    "create.s": ("Criar link", "Create a link", "Crear un enlace"),
    "core1": ("1 núcleo", "1 core", "1 núcleo"),
    "core4": ("4 núcleos", "4 cores", "4 núcleos"),
    "one": ("Um núcleo", "One core", "Un núcleo"),
    "four": ("Quatro núcleos", "Four cores", "Cuatro núcleos"),
    "rps.sub": ("Requisições por segundo. Maior é melhor. Cada quadro tem a própria escala.",
                "Requests per second. Higher is better. Each panel has its own scale.",
                "Solicitudes por segundo. Más alto es mejor. Cada cuadro tiene su propia escala."),
    "um-nucleo.h": ("Com um núcleo", "With one core", "Con un núcleo"),
    "um-nucleo.n": ("64 conexões, mediana de 6 rodadas de 2 s. Em negrito, o primeiro de cada rota.",
                    "64 connections, median of 6 rounds of 2 s. The first in each route is in bold.",
                    "64 conexiones, mediana de 6 rondas de 2 s. En negrita, el primero de cada ruta."),
    "quatro-nucleos.h": ("Com quatro núcleos", "With four cores", "Con cuatro núcleos"),
    "quatro-nucleos.n": ("“Blood x4” é o mesmo código com um servidor por núcleo, dividindo a porta e o banco.",
                         "“Blood x4” is the same code with one server per core, sharing the port and the database.",
                         "“Blood x4” es el mismo código con un servidor por núcleo, que comparten el puerto y la base."),
    "escala.h": ("Quanto cada uma cresce com quatro núcleos", "How much each one gains with four cores", "Cuánto crece cada uno con cuatro núcleos"),
    "escala.s": ("1x é a velocidade com um núcleo. 4x seria aproveitar os quatro por inteiro.",
                 "1x is the speed with one core. 4x would be full use of all four.",
                 "1x es la velocidad con un núcleo. 4x sería aprovechar los cuatro por completo."),
    "escala.n": ("“Blood x4” é comparado com o Blood de um núcleo.", "“Blood x4” is compared with Blood on one core.", "“Blood x4” se compara con Blood en un núcleo."),
    "controle.h": ("O mesmo código, dois compiladores", "Same code, two compilers", "El mismo código, dos compiladores"),
    "controle.s": ("A API que escrevi para o Rattle também compila no rustc. Requisições por segundo, maior é melhor.",
                   "The API I wrote for Rattle also compiles with rustc. Requests per second, higher is better.",
                   "La API que escribí para Rattle también compila con rustc. Solicitudes por segundo, más alto es mejor."),
    "controle.n": ("Mediana de 3 rodadas de 2 s. Mesmo SQLite nos dois. Cada par de barras tem a própria escala.",
                   "Median of 3 rounds of 2 s. Same SQLite in both. Each pair of bars has its own scale.",
                   "Mediana de 3 rondas de 2 s. El mismo SQLite en los dos. Cada par de barras tiene su propia escala."),
    "cauda.h": ("Quanto espera quem dá azar", "How long the unlucky ones wait", "Cuánto espera quien tiene mala suerte"),
    "cauda.s": ("No redirecionamento, 1% das requisições demora mais do que isto. Menor é melhor.",
                "On the redirect route, 1% of requests take longer than this. Lower is better.",
                "En la redirección, el 1% de las solicitudes tarda más que esto. Más bajo es mejor."),
    "cauda.n": ("Percentil 99 da latência, com 64 conexões pedindo sem pausa.",
                "99th percentile latency, with 64 connections sending requests nonstop.",
                "Percentil 99 de la latencia, con 64 conexiones pidiendo sin pausa."),
    "compilacao.h": ("Tempo de compilação da API", "API build time", "Tiempo de compilación de la API"),
    "compilacao.s": ("Versão de produção. Menor é melhor. Cada quadro tem a própria escala.",
                     "Release build. Lower is better. Each panel has its own scale.",
                     "Versión de producción. Más bajo es mejor. Cada cuadro tiene su propia escala."),
    "compilacao.1": ("Primeira vez", "First build", "Primera vez"),
    "compilacao.2": ("Depois de mudar uma linha", "After changing one line", "Después de cambiar una línea"),
    "compilacao.n": ("6 núcleos para cada uma. Em Rust, Go e Rattle, a primeira vez inclui o SQLite, que é em C. O compilador do Rattle já veio pronto.",
                     "6 cores each. For Rust, Go and Rattle, the first build includes SQLite, which is in C. The Rattle compiler came prebuilt.",
                     "6 núcleos para cada uno. En Rust, Go y Rattle, la primera vez incluye SQLite, que está en C. El compilador de Rattle ya venía listo."),
    "memoria.h": ("Memória do servidor", "Server memory", "Memoria del servidor"),
    "memoria.s": ("Círculo vazio: parado. Círculo cheio: pico durante a carga com quatro núcleos.",
                  "Hollow circle: idle. Filled circle: peak under load with four cores.",
                  "Círculo vacío: en reposo. Círculo lleno: pico durante la carga con cuatro núcleos."),
    "memoria.n": ("Memória residente do processo. Menor é melhor.", "Resident memory of the process. Lower is better.", "Memoria residente del proceso. Más bajo es mejor."),
    "to": ("a", "to", "a"),
    "programas.h": ("Sem servidor nem banco", "No server, no database", "Sin servidor ni base de datos"),
    "programas.s": ("Tempo de processador em programas pequenos. Menor é melhor. Cada quadro tem a própria escala.",
                    "CPU time in small programs. Lower is better. Each panel has its own scale.",
                    "Tiempo de procesador en programas pequeños. Más bajo es mejor. Cada cuadro tiene su propia escala."),
    "programas.n": ("Mediana de 7 rodadas. Todas imprimiram exatamente a mesma saída.", "Median of 7 rounds. All of them printed exactly the same output.", "Mediana de 7 rondas. Todos imprimieron exactamente la misma salida."),
    "nbody": ("Simular planetas", "Simulate planets", "Simular planetas"),
    "wordcount": ("Contar 5 milhões de palavras", "Count 5 million words", "Contar 5 millones de palabras"),
    "json": ("Ler 400 mil linhas de JSON", "Read 400,000 lines of JSON", "Leer 400 mil líneas de JSON"),
    "json.n": ("Rattle ficou de fora: ainda não tem biblioteca de JSON.", "Rattle is missing here: it has no JSON library yet.", "Rattle quedó fuera: todavía no tiene biblioteca de JSON."),
    "teste.h": ("Como o teste funciona", "How the test works", "Cómo funciona la prueba"),
    "teste.s": ("A mesma API cinco vezes. O gerador de carga e o servidor nunca dividem núcleo.",
                "The same API five times. The load generator and the server never share a core.",
                "La misma API cinco veces. El generador de carga y el servidor nunca comparten núcleo."),
    "teste.load": ("Gerador de carga", "Load generator", "Generador de carga"),
    "teste.load2": ("oha, 8 núcleos,<br>64 conexões", "oha, 8 cores,<br>64 connections", "oha, 8 núcleos,<br>64 conexiones"),
    "teste.server": ("Servidor", "Server", "Servidor"),
    "teste.server2": ("1 ou 4 núcleos", "1 or 4 cores", "1 o 4 núcleos"),
    "teste.code": ("código", "code", "código"),
    "teste.db": ("10 mil links,<br>modo WAL", "10,000 links,<br>WAL mode", "10 mil enlaces,<br>modo WAL"),
    "kill.h": ("Matar o servidor no meio da escrita", "Killing the server mid-write", "Matar el servidor en plena escritura"),
    "kill.s": ("Cinco vezes em cada linguagem.", "Five times in each language.", "Cinco veces en cada lenguaje."),
    "kill.1": ("Grava", "Write", "Graba"), "kill.1s": ("o cliente cria links sem parar", "the client creates links nonstop", "el cliente crea enlaces sin parar"),
    "kill.2": ("Confirma", "Confirm", "Confirma"), "kill.2s": ("o servidor responde 201 e eu anoto", "the server answers 201 and I note it down", "el servidor responde 201 y yo lo anoto"),
    "kill.3": ("Morre", "Kill", "Muere"), "kill.3s": ("kill -9 no meio das gravações", "kill -9 in the middle of the writes", "kill -9 en medio de las escrituras"),
    "kill.4": ("Volta", "Restart", "Vuelve"), "kill.4s": ("o servidor sobe com o mesmo banco", "the server starts on the same database", "el servidor arranca con la misma base"),
    "kill.5": ("Confere", "Check", "Revisa"), "kill.5s": ("todo link anotado tem que estar lá", "every link I noted has to be there", "todo enlace anotado tiene que estar ahí"),
    "placar.h": ("Quem ganhou cada prova", "Who won each round", "Quién ganó cada prueba"),
    "placar.s": ("Posição de cada linguagem na mesma API. Diferença menor que 10% conta como empate.",
                 "Each language's position on the same API. A gap under 10% counts as a tie.",
                 "Posición de cada lenguaje en la misma API. Una diferencia menor al 10% cuenta como empate."),
    "placar.n": ("Com quatro núcleos, vale o melhor resultado do Blood em cada rota.", "With four cores, Blood's best result on each route counts.", "Con cuatro núcleos, vale el mejor resultado de Blood en cada ruta."),
    "placar.first": ("Primeira compilação", "First build", "Primera compilación"),
    "placar.line": ("Recompilar uma linha", "Rebuild after one line", "Recompilar una línea"),
    "placar.mem": ("Pico de memória", "Peak memory", "Pico de memoria"),
    "placar.none": ("não compila", "not compiled", "no compila"),
}


def t(key):
    return TEXT[key][LOCALES.index(LANG)]


def num(x, places=0):
    s = f"{x:,.{places}f}"
    return s if LANG == "en" else s.replace(",", "_").replace(".", ",").replace("_", ".")


def ordinal(n):
    return {"pt": f"{n}º", "es": f"{n}.º", "en": f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n, 'th') }"}[LANG]


def bar_path(x, y, w, h, r=4):
    """Square at the baseline, rounded only at the end that carries the value."""
    w = max(w, 2)
    r = min(r, w / 2, h / 2)
    return f"M{x},{y}h{w - r}a{r},{r} 0 0 1 {r},{r}v{h - 2 * r}a{r},{r} 0 0 1 -{r},{r}h-{w - r}z"


def label(x, y, name, color, size=13.5):
    new = color != GRAY
    return f'<text x="{x}" y="{y}" fill="{INK if new else SOFT}" font-size="{size}" font-weight="{600 if new else 450}">{html.escape(name)}</text>'


def bars(items, width, fmt, lower=False, left=62, right=70, step=26, thick=15, vmax=None):
    """items: (label, value, color). The best value is in bold."""
    top_value = vmax or max(v for _, v, _ in items)
    best = (min if lower else max)(v for _, v, _ in items)
    p = []
    for i, (name, v, color) in enumerate(items):
        y = i * step
        w = (width - left - right) * v / top_value
        p.append(label(0, y + thick - 2.5, name, color))
        p.append(f'<path d="{bar_path(left, y, w, thick)}" fill="{color}"/>')
        p.append(f'<text x="{left + max(w, 2) + 7}" y="{y + thick - 2.5}" fill="{INK if v == best else SOFT}" font-size="13.5" font-weight="{750 if v == best else 450}">{fmt(v)}</text>')
    h = step * len(items) - (step - thick)
    return f'<svg width="{width}" height="{h}" viewBox="0 0 {width} {h}">{"".join(p)}</svg>'


def head(key):
    return f"<h1>{t(key + '.h')}</h1><p class='sub'>{t(key + '.s')}</p>"


def note(key):
    return f"<p class='note'>{t(key + '.n')}</p>"


def rps(lang, cores, route):
    return API[f"{lang}.{cores}.{route}"]["rps"]["med"]


def by_route(key, cores, langs, left):
    cells = "".join(f"<div><h2 style='margin-bottom:12px'>{t(r)}</h2>{bars([(NAME[l], rps(l, cores, r), COLOR[l]) for l in langs], 335, num, left=left, right=72)}</div>" for r in ROUTES)
    return f"<h1>{t(key + '.h')}</h1><p class='sub'>{t('rps.sub')}</p><div class='two'>{cells}</div>{note(key)}"


def one_core():
    return 540, by_route("um-nucleo", 1, FIVE, 62)


def four_cores():
    return 592, by_route("quatro-nucleos", 4, SIX, 68)


def scaling():
    """From one to four cores: how many times faster each one got."""
    panels = []
    for route in ROUTES:
        rows = [(NAME[l], rps(l, 4, route) / rps("blood" if l == "blood4" else l, 1, route), COLOR[l]) for l in SIX]
        width, left, step, top, vmax = 335, 66, 27, 20, 5.0
        at = lambda v: left + (width - left - 44) * min(v, vmax) / vmax
        h = top + step * len(rows)
        p = []
        for g in (1, 2, 3, 4, 5):
            p.append(f'<line x1="{at(g)}" x2="{at(g)}" y1="{top - 4}" y2="{h - 6}" stroke="{"#3a4646" if g == 1 else LINE}" stroke-width="1"/>')
            p.append(f'<text x="{at(g)}" y="{top - 9}" fill="{FAINT}" font-size="12" text-anchor="middle">{g}x</text>')
        for i, (name, v, color) in enumerate(rows):
            y = top + step * i + 10
            p.append(label(0, y + 4.5, name, color))
            p.append(f'<line x1="{at(1)}" x2="{at(v)}" y1="{y}" y2="{y}" stroke="{color}" stroke-width="3" stroke-linecap="round"/>')
            p.append(f'<circle cx="{at(v)}" cy="{y}" r="6" fill="{color}" stroke="{CARD}" stroke-width="2"/>')
            p.append(f'<text x="{at(max(v, 1)) + 11}" y="{y + 4.5}" fill="{INK}" font-size="13" font-weight="600" paint-order="stroke" stroke="{CARD}" stroke-width="5">{num(v, 1)}x</text>')
        panels.append(f"<div><h2 style='margin-bottom:10px'>{t(route)}</h2><svg width='{width}' height='{h}' viewBox='0 0 {width} {h}'>{''.join(p)}</svg></div>")
    return 626, f"{head('escala')}<div class='two'>{''.join(panels)}</div>{note('escala')}"


def control():
    """The same source file, compiled by both compilers."""
    def panel(cores, title):
        cells = ""
        for r in ROUTES:
            items = [("Rattle", CONTROL[f"rattle.{cores}.{r}"]["rps"]["med"], COLOR["rattle"]), ("rustc", CONTROL[f"rustc.{cores}.{r}"]["rps"]["med"], GRAY)]
            cells += f"<div style='font-size:13.5px;color:{SOFT};margin:14px 0 7px'>{t(r)}</div>{bars(items, 335, num, left=54, right=70, step=23)}"
        return f"<div><h2>{title}</h2>{cells}</div>"
    return 524, f"{head('controle')}<div class='two'>{panel(1, t('one'))}{panel(4, t('four'))}</div>{note('controle')}"


def tail():
    p99 = lambda l, cores: API[f"{l}.{cores}.redirect"]["p99"]["med"]
    vmax = max([p99(l, 1) for l in FIVE] + [p99(l, 4) for l in SIX])
    panel = lambda cores, langs, title: (f"<div><h2 style='margin-bottom:12px'>{title}</h2>"
                                         f"{bars([(NAME[l], p99(l, cores), COLOR[l]) for l in langs], 335, lambda v: num(v, 1) + ' ms', lower=True, left=68, right=62, vmax=vmax)}</div>")
    return 374, f"{head('cauda')}<div class='two'>{panel(1, FIVE, t('one'))}{panel(4, SIX, t('four'))}</div>{note('cauda')}"


def build_time():
    panel = lambda field, places, title: (f"<div><h2 style='margin-bottom:12px'>{title}</h2>"
                                          f"{bars([(NAME[l], BUILD[l][field], COLOR[l]) for l in FIVE if l in BUILD], 335, lambda v: num(v, places) + ' s', lower=True)}</div>")
    return 350, f"{head('compilacao')}<div class='two'>{panel('first_s', 0, t('compilacao.1'))}{panel('one_line_s', 1, t('compilacao.2'))}</div>{note('compilacao')}"


def memory():
    rows = [(NAME[l], API[f"{l}.4"]["idle"]["med"], API[f"{l}.4"]["peak"]["med"], COLOR[l]) for l in FIVE]
    width, left, top, step, vmax = 700, 70, 26, 38, 100
    at = lambda v: left + (width - left - 60) * v / vmax
    h = top + step * len(rows)
    p = []
    for g in range(0, vmax + 1, 25):
        p.append(f'<line x1="{at(g)}" x2="{at(g)}" y1="{top - 6}" y2="{h - 8}" stroke="{LINE}"/>')
        p.append(f'<text x="{at(g)}" y="{top - 12}" fill="{FAINT}" font-size="12.5" text-anchor="middle">{g} MB</text>')
    for i, (name, idle, peak, color) in enumerate(rows):
        y = top + step * i + 13
        p.append(label(0, y + 5, name, color, 14.5))
        p.append(f'<line x1="{at(idle)}" x2="{at(peak)}" y1="{y}" y2="{y}" stroke="{color}" stroke-width="3"/>')
        p.append(f'<circle cx="{at(idle)}" cy="{y}" r="6" fill="{CARD}" stroke="{color}" stroke-width="2.5"/>')
        p.append(f'<circle cx="{at(peak)}" cy="{y}" r="7" fill="{color}" stroke="{CARD}" stroke-width="2"/>')
        p.append(f'<text x="{at(peak) + 13}" y="{y + 5}" fill="{INK}" font-size="13.5" paint-order="stroke" stroke="{CARD}" stroke-width="5"><tspan fill="{SOFT}">{num(idle)}</tspan> {t("to")} <tspan font-weight="700">{num(peak)} MB</tspan></text>')
    svg = f'<svg width="{width}" height="{h}" viewBox="0 0 {width} {h}" style="margin-top:18px">{"".join(p)}</svg>'
    return 404, f"{head('memoria')}{svg}{note('memoria')}"


def programs():
    rows = []
    for prog in ("nbody", "wordcount", "json"):
        items = [(NAME[l], PROGRAMS[f"{prog}.{l}"]["ms"], COLOR[l]) for l in FIVE if f"{prog}.{l}" in PROGRAMS]
        missing = f"<div style='font-size:13px;color:{SOFT};margin-top:10px'>{t('json.n')}</div>" if prog == "json" else ""
        rows.append(f"<div style='display:grid;grid-template-columns:190px 1fr;gap:18px;padding:18px 0;border-top:1px solid {LINE}'><h2 style='line-height:1.35'>{t(prog)}</h2>"
                    f"<div>{bars(items, 492, lambda v: num(v) + ' ms', lower=True, right=78)}{missing}</div></div>")
    return 664, f"{head('programas')}<div style='margin-top:18px'>{''.join(rows)}</div>{note('programas')}"


def setup():
    """Diagram of the experiment: load generator, server, database."""
    def cores(total, color):
        return "<div style='display:grid;grid-template-columns:repeat(4,1fr);gap:5px;width:104px'>" + "".join(
            f"<i style='height:21px;border-radius:5px;background:{color}'></i>" for _ in range(total)) + "</div>"
    arrow = lambda s: (f"<div style='align-self:center;text-align:center;color:{SOFT};font-size:12.5px;line-height:1.35'>{s}<svg width='72' height='14' viewBox='0 0 72 14' style='margin:6px auto 0'>"
                       f"<path d='M2 7h66M62 2l6 5-6 5' fill='none' stroke='#91a09a' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'/></svg></div>")
    box = "background:#111819;border:1px solid #1e2829;border-radius:14px;padding:18px;min-height:178px;display:flex;flex-direction:column;gap:12px"
    code = "{" + t("teste.code") + "}"
    routes = "".join(f"<div style='display:grid;grid-template-columns:46px 1fr;gap:8px;font-size:13px'><b style='color:{SOFT};font-weight:600'>{m}</b><span>{r}</span></div>"
                     for m, r in [("GET", "/health"), ("GET", f"/links/{code}/stats"), ("GET", f"/{code}"), ("POST", "/links")])
    return 378, (f"{head('teste')}<div style='display:grid;grid-template-columns:176px 80px 222px 80px 1fr;align-items:stretch;margin-top:24px'>"
                 f"<div style='{box}'><h2 style='white-space:nowrap;font-size:{14.5 if LANG == 'es' else 16}px'>{t('teste.load')}</h2>{cores(8, GRAY)}<span style='color:{SOFT};font-size:13px;line-height:1.4'>{t('teste.load2')}</span></div>"
                 f"{arrow('HTTP')}"
                 f"<div style='{box}'><h2>{t('teste.server')}</h2>{cores(4, '#ddff6f')}<span style='color:{SOFT};font-size:13px'>{t('teste.server2')}</span><div style='display:grid;gap:4px'>{routes}</div></div>"
                 f"{arrow('SQL')}"
                 f"<div style='{box}'><h2>SQLite</h2><svg width='46' height='50' viewBox='0 0 46 50'><g fill='#1a2324' stroke='#91a09a' stroke-width='1.8'><path d='M3 9v32c0 4 9 7 20 7s20-3 20-7V9'/><path d='M3 20c0 4 9 7 20 7s20-3 20-7M3 31c0 4 9 7 20 7s20-3 20-7' fill='none'/><ellipse cx='23' cy='9' rx='20' ry='7'/></g></svg>"
                 f"<span style='color:{SOFT};font-size:13px;line-height:1.4'>{t('teste.db')}</span></div></div>")


def kill():
    """The durability test, in five steps."""
    icons = ["<path d='M6 24h30M28 16l8 8-8 8'/>", "<path d='M10 25l9 9 18-20'/>", "<path d='M12 12l22 22M34 12L12 34'/>",
             "<path d='M36 16A15 15 0 1 0 38 26M38 9v9h-9'/>", "<circle cx='21' cy='21' r='12'/><path d='M30 30l9 9'/>"]
    cells = ""
    for i, icon in enumerate(icons):
        color, back = ("#e5484d", "#2a1416") if i == 2 else (INK, "#111819")
        cells += (f"<div style='position:relative'><div style='width:64px;height:64px;border-radius:18px;background:{back};display:grid;place-items:center'>"
                  f"<svg width='36' height='36' viewBox='0 0 46 46' fill='none' stroke='{color}' stroke-width='3.6' stroke-linecap='round' stroke-linejoin='round'>{icon}</svg></div>"
                  + ("<i style='position:absolute;left:74px;right:-6px;top:31px;height:2px;background:#2a3536'></i>" if i < 4 else "") +
                  f"<h2 style='margin-top:14px'>{t(f'kill.{i + 1}')}</h2><p style='color:{SOFT};font-size:13px;line-height:1.4;margin-top:4px;padding-right:6px'>{t(f'kill.{i + 1}s')}</p></div>")
    return 330, f"{head('kill')}<div style='display:grid;grid-template-columns:repeat(5,1fr);gap:16px;margin-top:26px'>{cells}</div>"


def positions(values, higher):
    """Position of each one. Less than 10% behind the first of a group ties with it."""
    out, leader, current = {}, None, 0
    for i, l in enumerate(sorted(values, key=lambda k: -values[k] if higher else values[k])):
        v = values[l]
        if leader is None or (v < leader * 0.9 if higher else v > leader * 1.1):
            leader, current = v, i + 1
        out[l] = current
    return out


def scoreboard():
    rounds = []
    for cores in (1, 4):
        for r in ROUTES:
            best = lambda l: max(rps("blood", 4, r), rps("blood4", 4, r)) if l == "blood" and cores == 4 else rps(l, cores, r)
            rounds.append((f"{t(r + '.s')}, {t(f'core{cores}')}", {l: best(l) for l in FIVE}, True))
    rounds.append((t("placar.first"), {l: BUILD[l]["first_s"] for l in FIVE if l in BUILD}, False))
    rounds.append((t("placar.line"), {l: BUILD[l]["one_line_s"] for l in FIVE if l in BUILD}, False))
    rounds.append((t("placar.mem"), {l: API[f"{l}.4"]["peak"]["med"] for l in FIVE}, False))
    body = "<div></div>" + "".join(f"<div style='text-align:center;font-size:14.5px;font-weight:650;color:{INK if COLOR[l] != GRAY else SOFT}'><i style='display:inline-block;width:9px;height:9px;border-radius:50%;background:{COLOR[l]};margin-right:6px'></i>{NAME[l]}</div>" for l in FIVE)
    for name, values, higher in rounds:
        body += f"<div style='font-size:14px;color:#c4cfca'>{name}</div>"
        pos = positions(values, higher)
        for l in FIVE:
            if l not in values:
                body += f"<div style='text-align:center;color:{FAINT};font-size:13px'>{t('placar.none')}</div>"
                continue
            style = "background:#ddff6f;color:#091113;font-weight:750" if pos[l] == 1 else f"background:#111819;color:{INK if pos[l] == 2 else SOFT}"
            body += f"<div style='{style};border-radius:8px;height:30px;display:grid;place-items:center;font-size:14.5px'>{ordinal(pos[l])}</div>"
    return 640, f"{head('placar')}<div style='display:grid;grid-template-columns:200px repeat(5,1fr);gap:8px 8px;align-items:center;margin-top:22px'>{body}</div>{note('placar')}"


CHARTS = {"placar": scoreboard, "teste": setup, "kill": kill, "um-nucleo": one_core, "quatro-nucleos": four_cores, "escala": scaling,
          "controle": control, "cauda": tail, "compilacao": build_time, "memoria": memory, "programas": programs}


def render(job):
    locale, name, height, body = job
    out = HERE / locale / f"{name}.webp"
    out.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        page, png = Path(tmp) / "page.html", Path(tmp) / "page.png"
        page.write_text(f"<!doctype html><html lang='{locale}'><meta charset='utf-8'><style>{CSS.replace('__H__', str(height))}</style><body><div class='card'>{body}</div>")
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", f"--user-data-dir={tmp}/profile",
                        "--force-device-scale-factor=2", f"--window-size=800,{height}", f"--screenshot={png}", page.as_uri()], check=True, capture_output=True, timeout=60)
        subprocess.run(["cwebp", "-quiet", "-q", "85", str(png), "-o", str(out)], check=True)
    return out


if __name__ == "__main__":
    args = sys.argv[1:]
    wanted = args.pop(0).split(",") if args and set(args[0].split(",")) <= set(LOCALES) else LOCALES
    jobs = []
    for LANG in wanted:
        jobs += [(LANG, name, *CHARTS[name]()) for name in args or CHARTS]
    with ThreadPoolExecutor(2) as pool:
        for path in pool.map(render, jobs):
            print(path.relative_to(ROOT))
