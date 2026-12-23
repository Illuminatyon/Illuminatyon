# /// script
# requires-python = ">=3.12"
# dependencies = ["certifi", "fonttools==4.60.1", "pillow==12.0.0"]
# ///
"""Dessine le tableau de bord et les cartes de projets du README, à partir de l'API GitHub.

Lancer : GITHUB_TOKEN=$(gh auth token) uv run scripts/profil.py
Le texte est converti en tracés : une image SVG n'a pas le droit de charger une police sur GitHub.
"""
import base64
import collections
import datetime as dt
import io
import json
import os
import random
import ssl
import urllib.request
from html import escape
from pathlib import Path

import certifi
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from PIL import Image, ImageOps

ICI = Path(__file__).parent
SORTIE = ICI.parent / "images"
LOGIN = "Illuminatyon"
TLS = ssl.create_default_context(cafile=certifi.where())

# --- À modifier à la main -------------------------------------------------
INFOS = [
    ("Role", "Junior developer @ CND"),
    ("Studies", "BUT Informatique, 3rd year"),
    ("Next", "Engineering school, 2027"),
    ("Website", "fabioguerreiromarques.fr"),
]
# depots : sert à afficher le mois de la dernière mise à jour.
PROJETS = [
    dict(id="draftdb", nom="DraftDB", image="draftdb-{theme}", depots=["DraftDB/draftdb-front", "DraftDB/draftdb-back"],
         texte="Design database schemas as a team and compare versions. I work on the front, back, tests and CI/CD.",
         technos="React, TypeScript, FastAPI, PostgreSQL"),
    dict(id="tresi", nom="TRESI", image=None, depots=[], note="In production since July 2026",
         texte="Shows who is on site at the French defence digital agency. Designed and built alone.",
         technos="Expo, React Native, Supabase"),
    dict(id="musicolab", nom="MusicoLab", image="musicolab", depots=["Illuminatyon/musicolab-front", "Illuminatyon/musicolab-back"],
         texte="Tells singers in real time whether they are in tune. Built in a team of five.",
         technos="React, Web Audio API, Flask"),
    dict(id="flutter", nom="Flutter Analyser", image="flutter", depots=["Illuminatyon/flutter_analyser"],
         texte="Measures the vibrations of a wing with an Arduino sensor. 36 tests run without the hardware.",
         technos="Python, NumPy, SciPy, Arduino"),
    dict(id="som", nom="Self-Organizing Map", image="som", depots=["Illuminatyon/SOM-Java"],
         texte="A small neural network written from scratch that groups flowers by species on its own.",
         technos="Java, no library"),
]
# HTML et CSS décrivent des pages, ils fausseraient la répartition des langages.
LANGAGES_IGNORES = {"HTML", "CSS", "SCSS", "Batchfile", "Dockerfile", "Shell", "Makefile"}

THEMES = {
    "clair": dict(fond="#fafafd", carte="#ffffff", bord="#dedee6", texte="#171721", doux="#61626f", pale="#b9bac5", acc="#6e4aff",
                  jours=["#ebebf1", "#d3c8ff", "#a994ff", "#8567ff", "#5a35ee"]),
    "sombre": dict(fond="#0b0b11", carte="#101017", bord="#2c2d37", texte="#f1f1f6", doux="#9697a5", pale="#4b4c58", acc="#9188ff",
                   jours=["#1b1b24", "#332b66", "#5046a0", "#7469d6", "#a79fff"]),
}
NIVEAUX = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]


# --- Données ---------------------------------------------------------------
def api(requete):
    r = urllib.request.Request("https://api.github.com/graphql", json.dumps({"query": requete}).encode(),
                               {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "User-Agent": "profil-readme"})
    with urllib.request.urlopen(r, timeout=30, context=TLS) as rep:
        d = json.load(rep)
    if d.get("errors"):
        raise SystemExit(f"Erreur de l'API GitHub : {d['errors']}")  # on garde alors les images précédentes
    return d["data"]


def donnees():
    noms = [d for p in PROJETS for d in p["depots"]]
    depots = " ".join(f'd{i}:repository(owner:"{n.split("/")[0]}",name:"{n.split("/")[1]}"){{pushedAt}}' for i, n in enumerate(noms))
    d = api(f'''{{user(login:"{LOGIN}"){{createdAt avatarUrl(size:460) followers{{totalCount}} pullRequests(states:MERGED){{totalCount}}
      repositories(first:100,ownerAffiliations:OWNER,privacy:PUBLIC){{totalCount nodes{{isFork stargazerCount
        languages(first:20){{edges{{size node{{name color}}}}}}}}}}
      contributionsCollection{{totalCommitContributions contributionCalendar{{totalContributions
        weeks{{contributionDays{{weekday contributionLevel}}}}}}}}}} {depots}}}''')
    u = d["user"]
    tailles, couleurs = collections.Counter(), {}
    for n in u["repositories"]["nodes"]:
        for e in [] if n["isFork"] else n["languages"]["edges"]:
            nom = e["node"]["name"]
            if nom not in LANGAGES_IGNORES:
                tailles[nom] += e["size"]
                couleurs[nom] = e["node"]["color"] or "#888888"
    haut = tailles.most_common(4)
    total = sum(t for _, t in haut) or 1
    ne = dt.date.fromisoformat(u["createdAt"][:10])
    auj = dt.datetime.now(dt.UTC).date()
    mois = (auj.year - ne.year) * 12 + auj.month - ne.month - (auj.day < ne.day)
    pl = lambda n, m: f"{n} {m}{'s' if n != 1 else ''}"
    c = u["contributionsCollection"]
    return dict(
        anciennete=", ".join(x for x in (pl(mois // 12, "year"), pl(mois % 12, "month") if mois % 12 else "") if x),
        langages=[(n, t / total, couleurs[n]) for n, t in haut],
        stats=[("Commits", c["totalCommitContributions"]), ("Merged PRs", u["pullRequests"]["totalCount"]),
               ("Repos", u["repositories"]["totalCount"]), ("Stars", sum(n["stargazerCount"] for n in u["repositories"]["nodes"])),
               ("Followers", u["followers"]["totalCount"])],
        contributions=c["contributionCalendar"]["totalContributions"], semaines=c["contributionCalendar"]["weeks"],
        maj={n: dt.date.fromisoformat(d[f"d{i}"]["pushedAt"][:10]) for i, n in enumerate(noms)}, avatar=u["avatarUrl"])


def portrait(url, cols=58, rangs=29):
    with urllib.request.urlopen(url, timeout=30, context=TLS) as r:
        im = ImageOps.autocontrast(ImageOps.grayscale(Image.open(io.BytesIO(r.read()))), cutoff=(4, 1))
    im = im.resize((cols, rangs), Image.LANCZOS)
    px, rampe = im.load(), " .,:;-~=+*coxO#%@"
    return ["".join(rampe[min(len(rampe) - 1, int((px[x, y] / 255) ** .72 * len(rampe)))] for x in range(cols)) for y in range(rangs)]


# --- Dessin ----------------------------------------------------------------
POLICES = {n: TTFont(ICI / f"polices/{n}.ttf") for n in ("mono-400", "mono-600", "inter-500", "inter-600")}
CODES = {"mono-400": "m", "mono-600": "n", "inter-500": "i", "inter-600": "j"}


class Dessin:
    def __init__(self, l, h, theme, titre):
        self.l, self.h, self.t, self.titre, self.corps, self.glyphes = l, h, THEMES[theme], titre, [], {}

    def __call__(self, svg):
        self.corps.append(svg)

    @staticmethod
    def largeur(texte, taille, police="mono-400", serre=0.0):
        f = POLICES[police]
        cm, k = f.getBestCmap(), taille / f["head"].unitsPerEm
        return sum(f["hmtx"][cm.get(ord(c), ".notdef")][0] * k + serre * taille for c in texte)

    def texte(self, x, y, texte, taille, couleur, police="mono-400", ancre="debut", serre=0.0, attr=""):
        f = POLICES[police]
        em, cm = f["head"].unitsPerEm, f.getBestCmap()
        if ancre == "fin":
            x -= self.largeur(texte, taille, police, serre)
        pos, usages = 0, []
        for c in texte:
            g = cm.get(ord(c), ".notdef")
            cle = f"{CODES[police]}{ord(c):x}"
            if cle not in self.glyphes:
                gs = f.getGlyphSet()
                stylo = SVGPathPen(gs)
                gs[g].draw(stylo)
                self.glyphes[cle] = stylo.getCommands()
            if self.glyphes[cle]:
                usages.append(f'<use href="#{cle}" x="{pos:.0f}"/>')
            pos += f["hmtx"][g][0] + serre * em
        k = taille / em
        self(f'<g fill="{couleur}" transform="translate({x:.1f} {y:.1f}) scale({k:.5f} {-k:.5f})"{attr}>{"".join(usages)}</g>')
        return x + pos * k

    def rect(self, x, y, l, h, fond="none", bord=None, r=0, attr=""):
        self(f'<rect x="{x:.1f}" y="{y:.1f}" width="{l:.1f}" height="{h:.1f}" rx="{r}" fill="{fond}"'
             + (f' stroke="{bord}" stroke-width="1.5"' if bord else "") + f"{attr}/>")

    def lignes(self, texte, taille, police, maxi):
        sorties, ligne = [], ""
        for mot in texte.split():
            essai = f"{ligne} {mot}".strip()
            if self.largeur(essai, taille, police) > maxi:
                sorties.append(ligne)
                ligne = mot
            else:
                ligne = essai
        return [*sorties, ligne]

    def ecrire(self, nom):
        defs = "".join(f'<path id="{c}" d="{d}"/>' for c, d in self.glyphes.items() if d)
        style = ("@media (prefers-reduced-motion:no-preference){.l{animation:l .3s ease-out backwards}@keyframes l{from{opacity:0}}"
                 ".c{animation:c 7s cubic-bezier(.77,0,.175,1) infinite alternate}@keyframes c{to{transform:translateX(var(--d))}}"
                 ".b{animation:b 1.1s steps(1) infinite}@keyframes b{50%{opacity:0}}}")
        (SORTIE / nom).write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.l} {self.h}" role="img"><title>{escape(self.titre)}</title>'
            f"<style>{style}</style><defs>{defs}</defs>{''.join(self.corps)}</svg>\n", encoding="utf-8")


def titre_section(d, x, y, l, texte, taille):
    fin = d.texte(x, y, texte, taille, d.t["acc"], "mono-600")
    d(f'<path d="M{fin + 14:.1f} {y - taille * .32:.1f}H{x + l:.1f}" stroke="{d.t["bord"]}" stroke-width="1.5"/>')


def ligne_info(d, x, y, l, cle, valeur, taille, fort=False):
    fin = d.texte(x, y, cle, taille, d.t["doux"])
    debut = x + l - d.largeur(valeur, taille, "mono-600" if fort else "mono-400")
    pas = d.largeur(".", taille)
    n = int((debut - fin - 2 * pas) / pas)
    if n > 0:
        d.texte(debut - (n + 1) * pas, y, "." * n, taille, d.t["pale"])
    d.texte(debut, y, valeur, taille, d.t["texte"], "mono-600" if fort else "mono-400")


def terminal(d, x, y, l, h, art):
    """Toujours sombre, même en thème clair : le portrait est fait de lumière sur du noir."""
    s = THEMES["sombre"]
    d.rect(x, y, l, h, s["fond"], s["bord"], 14)
    for i, c in enumerate(("#ff6159", "#ffbd2e", "#28c941")):
        d(f'<circle cx="{x + 24 + i * 20}" cy="{y + 22}" r="6" fill="{c}"/>')
    d.texte(x + 88, y + 27, "~ ./portrait.sh", 15, s["doux"])
    d(f'<path d="M{x} {y + 43}h{l}M{x} {y + h - 43}h{l}" stroke="{s["bord"]}" stroke-width="1.5"/>')
    haut = (h - 86 - 16) / len(art)
    for i, ligne in enumerate(art):
        if ligne.strip():
            contenu = escape(ligne).replace(" ", "\u00a0")
            d(f'<text class="l" style="animation-delay:{i * 35}ms" x="{x + 14}" y="{y + 51 + haut * (i + .8):.1f}" textLength="{l - 28}" '
              f'lengthAdjust="spacingAndGlyphs" font-family="ui-monospace,Menlo,Consolas,monospace" font-size="{haut * 1.02:.1f}" fill="{s["acc"]}">{contenu}</text>')
    fin = d.texte(x + 20, y + h - 16, "$ whoami ", 15, s["doux"])
    fin = d.texte(fin, y + h - 16, "fabio", 15, s["acc"], "mono-600")
    d.rect(fin + 5, y + h - 29, 9, 17, s["acc"], attr=' class="b"')


def fiche(d, x, y, l, h, data, taille, pas):
    d.rect(x, y, l, h, d.t["carte"], d.t["bord"], 14)
    x, l, yy = x + 26, l - 52, y + 42
    titre_section(d, x, yy, l, f"{LOGIN.lower()}@github", taille)
    for cle, val in INFOS:
        yy += pas
        ligne_info(d, x, yy, l, cle, val, taille)
    haut = y + h - 88
    d(f'<path d="M{x} {haut}h{l}" stroke="{d.t["bord"]}" stroke-width="1.5"/>')
    for i, (cle, val) in enumerate(data["stats"][:4]):
        cx = x + i * l / 4
        d.texte(cx, haut + 42, f"{val:,}", 32, d.t["texte"], "inter-600", serre=-.02)
        d.texte(cx, haut + 68, cle, taille * .85, d.t["doux"], "inter-500")


def langages(d, x, y, l, h, data, taille):
    d.rect(x, y, l, h, d.t["carte"], d.t["bord"], 14)
    d.texte(x + 26, y + 38, "Top languages", taille, d.t["texte"], "inter-600")
    bx, bl, by = x + 26, l - 52, y + 56
    d(f'<clipPath id="k"><rect x="{bx}" y="{by}" width="{bl}" height="12" rx="6"/></clipPath><g clip-path="url(#k)">')
    pos = bx
    for _, part, c in data["langages"]:
        d.rect(pos, by, max(bl * part - 3, 1), 12, c)
        pos += bl * part
    d("</g>")
    for i, (nom, part, c) in enumerate(data["langages"]):
        cx, cy = bx + (i % 2) * bl * .53, by + 44 + (i // 2) * 30
        d(f'<circle cx="{cx + 6:.1f}" cy="{cy - taille * .34:.1f}" r="6" fill="{c}"/>')
        fin = d.texte(cx + 21, cy, nom, taille, d.t["texte"], "inter-500")
        d.texte(fin + 8, cy, f"{part:.0%}", taille, d.t["doux"], "inter-500")


def calendrier(d, x, y, l, h, data, taille):
    """Autant de semaines récentes que la largeur le permet."""
    d.rect(x, y, l, h, d.t["carte"], d.t["bord"], 14)
    d.texte(x + 26, y + 38, f"{data['contributions']:,} contributions, last 12 months", taille, d.t["texte"], "inter-600")
    cote = (h - 74) / 7
    n = int((l - 52) / cote)
    pas = (l - 52) / n
    for i, s in enumerate(data["semaines"][-n:]):
        for j in s["contributionDays"]:
            d.rect(x + 26 + i * pas, y + 54 + j["weekday"] * cote, cote * .8, cote * .8,
                   d.t["jours"][NIVEAUX.index(j["contributionLevel"])], r=2.5)


def tableau(theme, mobile, data, art):
    l, m = (640, 20) if mobile else (1000, 24)
    d = Dessin(l, 100, theme, "Fabio Guerreiro Marques")
    t, larg = d.t, l - 2 * m
    fin = d.texte(m + 2, 62, "Fabio ", 50, t["texte"], "inter-600", serre=-.045)
    fin = d.texte(fin, 62, "Guerreiro Marques", 50, t["doux"], "inter-600", serre=-.045)
    d.texte(fin, 62, ".", 50, t["acc"], "inter-600")
    if not mobile:
        d.texte(l - m, 60, "updated daily", 18, t["doux"], ancre="fin")
    y = 88
    d(f'<path d="M0 {y}H{l}" stroke="{t["acc"]}" stroke-width="2"/>')
    d.rect(m, y - 4, 48, 8, t["acc"], r=2, attr=f' class="c" style="--d:{larg - 48}px"')
    y += 24
    if mobile:  # le portrait prendrait tout l'écran d'un téléphone
        fiche(d, m, y, larg, 292, data, 22, 35)
        y += 308
        langages(d, m, y, larg, 156, data, 22)
        y += 172
        calendrier(d, m, y, larg, 190, data, 22)
        y += 190
    else:
        terminal(d, m, y, 300, 300, art)
        fiche(d, m + 316, y, larg - 316, 300, data, 21, 35)
        y += 316
        langages(d, m, y, 400, 156, data, 18)
        calendrier(d, m + 416, y, larg - 416, 156, data, 19)
        y += 156
    d.h = y + m
    d.corps.insert(0, f'<rect x=".75" y=".75" width="{l - 1.5}" height="{d.h - 1.5}" rx="20" fill="{t["fond"]}" stroke="{t["bord"]}" stroke-width="1.5"/>')
    d.ecrire(f"tableau-{'mobile-' if mobile else ''}{theme}.svg")


def carte(p, theme, mobile, data):
    l, h, il = (640, 100, 0) if mobile else (1000, 164, 260)  # pas de vignette sur téléphone : illisible à cette taille
    d = Dessin(l, h, theme, p["nom"])
    t, x = d.t, il + 26
    larg = l - x - 26
    note = p.get("note") or max(data["maj"][n] for n in p["depots"]).strftime("Updated %b %Y")
    d.texte(x, 46, p["nom"], 32 if mobile else 30, t["texte"], "inter-600", serre=-.03)
    if not mobile:
        d.texte(l - 26, 44, note, 17, t["doux"], "inter-500", ancre="fin")
    taille, y = (24, 48) if mobile else (20, 50)
    for ligne in d.lignes(p["texte"], taille, "inter-500", larg):
        y += taille * 1.38
        d.texte(x, y, ligne, taille, t["doux"], "inter-500")
    if mobile:
        y += 38
        d.h = round(y + 26)
    d.texte(x, y if mobile else h - 22, p["technos"], 20 if mobile else 18, t["acc"])
    texte, d.corps = d.corps, [f'<clipPath id="z"><rect width="{l}" height="{d.h}" rx="14"/></clipPath>'
                               f'<rect width="{l}" height="{d.h}" rx="14" fill="{t["carte"]}"/><g clip-path="url(#z)">']
    if p["image"] and not mobile:
        img = base64.b64encode((ICI / f"vignettes/{p['image'].format(theme=theme)}.webp").read_bytes()).decode()
        d(f'<image width="{il}" height="{h}" preserveAspectRatio="xMidYMid slice" href="data:image/webp;base64,{img}"/>')
    elif not mobile:  # projet confidentiel : aucun visuel réel, seulement un motif de caractères
        s, hasard = THEMES["sombre"], random.Random(7)
        d.rect(0, 0, il, h, s["fond"])
        for r in range(8):
            d.texte(6, 18 + r * 21, "".join(hasard.choice("01#/:.+x ") for _ in range(24)), 17, hasard.choice(["#1f1d33", "#2a2650", "#3a3470"]))
        larg_n = d.largeur("private code", 18, "mono-600") + 34
        d.rect((il - larg_n) / 2, h / 2 - 21, larg_n, 42, s["fond"], s["acc"], 21)
        d.texte((il - larg_n) / 2 + 17, h / 2 + 6, "private code", 18, s["texte"], "mono-600")
    d.corps += texte
    d(f'</g><rect x=".75" y=".75" width="{l - 1.5}" height="{d.h - 1.5}" rx="13.5" fill="none" stroke="{t["bord"]}" stroke-width="1.5"/>')
    d.ecrire(f"projet-{p['id']}-{'mobile-' if mobile else ''}{theme}.svg")


if __name__ == "__main__":
    data = donnees()
    art = portrait(data["avatar"])
    for theme in THEMES:
        for mobile in (False, True):
            tableau(theme, mobile, data, art)
            for p in PROJETS:
                carte(p, theme, mobile, data)
    print(data["stats"], data["langages"], data["anciennete"])
