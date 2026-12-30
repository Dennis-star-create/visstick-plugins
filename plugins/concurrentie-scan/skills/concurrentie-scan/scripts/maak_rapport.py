#!/usr/bin/env python3
"""Maakt van één scan.json een concurrentierapport: rapport.html en, als
Chrome, Chromium of Edge aanwezig is, ook rapport.pdf.

Gebruik:
    python3 maak_rapport.py <scan.json> <uitvoermap>

Alleen de standaardbibliotheek van Python, niets te installeren.
Het script verzint niets: wat in de JSON ontbreekt, komt als "niet gevonden"
in het rapport. Alle tekst uit de JSON wordt ge-escaped (hij komt van het web).
"""
import base64
import html
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile

NIET = '<span class="nv">niet gevonden</span>'
CRITERIA_STANDAARD = ["Vindbaarheid", "Website", "Reviews", "Prijs helder", "Adverteren", "Groei"]


def e(waarde):
    # Vaste spatie na het euroteken, zodat een bedrag niet over twee regels valt.
    return re.sub(r"€ (?=\d)", "€\u00a0", html.escape(str(waarde), quote=True))


def leeg(waarde):
    return waarde is None or (isinstance(waarde, (str, list, dict)) and len(waarde) == 0)


def t(waarde):
    """Tekst of 'niet gevonden'."""
    return NIET if leeg(waarde) else e(waarde)


def url_ok(u):
    return isinstance(u, str) and re.match(r"^https?://", u.strip(), re.I) is not None


def link(u, label=None):
    if not url_ok(u):
        return t(label or u)
    return f'<a href="{e(u.strip())}">{e(label or kort_url(u))}</a>'


def kort_url(u):
    u = re.sub(r"^https?://(www\.)?", "", str(u).strip(), flags=re.I)
    return u if len(u) <= 48 else u[:45] + "…"


def bronnen_van(u):
    """Een bron mag één URL zijn of een lijst met URL's."""
    return [x for x in (u if isinstance(u, list) else [u]) if url_ok(x)]


def bron(u):
    return "".join(f' <span class="bron">[{link(x, "bron")}]</span>' for x in bronnen_van(u))


def domein(u):
    if not url_ok(u):
        return ""
    host = re.sub(r"^https?://", "", u.strip(), flags=re.I).split("/")[0].split(":")[0].lower()
    return ".".join(host.split(".")[-2:])


def van_derde(b, p):
    """Komt deze prijs van een andere site dan die van het bedrijf zelf?"""
    eigen = {domein(b.get("website"))} | {domein(w) for w in b.get("ook_eigen_sites") or []}
    bronnen = [domein(u) for u in bronnen_van(p.get("bron"))]
    return bool(bronnen) and not any(d in eigen for d in bronnen)


def prijs_cel(b, p):
    via = ""
    if van_derde(b, p):
        via = f' <span class="via">via {e(domein(bronnen_van(p.get("bron"))[0]))}</span>'
    return t(p.get("prijs")) + via + bron(p.get("bron"))


def lijst(items, cls=""):
    if leeg(items):
        return f"<p>{NIET}</p>"
    return f'<ul class="{cls}">' + "".join(f"<li>{e(i)}</li>" for i in items) + "</ul>"


def kleur(waarde, standaard):
    w = str(waarde or "").strip()
    return w if re.fullmatch(r"#[0-9a-fA-F]{6}", w) else standaard


def logo_data(pad):
    if leeg(pad):
        return ""
    pad = os.path.expanduser(str(pad))
    if not os.path.isfile(pad):
        print(f"Let op: logo niet gevonden: {pad}")
        return ""
    soort = mimetypes.guess_type(pad)[0] or "image/png"
    if soort not in ("image/png", "image/jpeg", "image/svg+xml", "image/webp"):
        return ""
    with open(pad, "rb") as f:
        return f'<img class="logo" alt="" src="data:{soort};base64,{base64.b64encode(f.read()).decode()}">'


def score_cel(s):
    try:
        s = float(s)
    except (TypeError, ValueError):
        return '<td class="sc"><span class="nv">–</span></td>'
    s = max(0.0, min(5.0, s))
    stippen = "".join(
        f'<i class="{"aan" if s >= n else ("half" if s >= n - 0.5 else "")}"></i>' for n in range(1, 6)
    )
    return f'<td class="sc"><span class="stip">{stippen}</span><b>{nl(s)}</b></td>'


def nl(x):
    """4.5 -> 4,5"""
    return f"{x:g}".replace(".", ",")


TELWOORD = {1: "Eén kans", 2: "Twee kansen", 3: "Drie kansen", 4: "Vier kansen", 5: "Vijf kansen"}


def getal(waarde):
    try:
        return float(str(waarde).replace(",", "."))
    except (TypeError, ValueError):
        return None


def cijfer(waarde):
    """Getal in Nederlandse notatie, anders de tekst zoals hij is."""
    g = getal(waarde)
    if g is None:
        return t(waarde)
    return f"{int(g):,}".replace(",", ".") if g == int(g) and g >= 1000 else nl(g)


def reviewscore(waarde):
    """Reviewscore altijd met één decimaal: 5 -> 5,0."""
    g = getal(waarde)
    return t(waarde) if g is None else f"{g:.1f}".replace(".", ",")


def bedrijven(scan):
    rijen = []
    if isinstance(scan.get("eigen_bedrijf"), dict) and scan["eigen_bedrijf"].get("naam"):
        rijen.append(dict(scan["eigen_bedrijf"], _eigen=True))
    rijen += [c for c in scan.get("concurrenten", []) if isinstance(c, dict) and c.get("naam")]
    return rijen


def sectie_kansen(scan):
    kansen = scan.get("kansen") or []
    if not kansen:
        return ""
    blokken = []
    for i, k in enumerate(kansen[:5], 1):
        blokken.append(
            f"""<div class="kans"><div class="nr">{i}</div><div>
<h3>{t(k.get("titel"))}</h3>
<p>{t(k.get("waarom"))}{bron(k.get("bron"))}</p>
<p class="actie"><b>Doe dit:</b> {t(k.get("actie"))}</p></div></div>"""
        )
    return f'<section><h2>{TELWOORD[len(blokken)]} voor jou</h2><div class="kansen">' + "".join(blokken) + "</div></section>"


def sectie_match(scan):
    rijen = [c for c in scan.get("concurrenten") or [] if isinstance(c, dict) and c.get("naam") and not leeg(c.get("match"))]
    if not rijen:
        return ""
    regels = "".join(
        f'<tr><th>{e(c["naam"])}</th><td><b>{e(c["match"])}</b></td><td>{e(c.get("match_uitleg") or "")}</td></tr>' for c in rijen
    )
    return f'<section><h2>Passen deze concurrenten?</h2><table class="match"><tbody>{regels}</tbody></table></section>'


def ontbrekend(scan):
    """Per bedrijf wat er in de scan ontbreekt, plus wat de scan zelf meldt."""
    regels = []
    for b in bedrijven(scan):
        reviews, wat = b.get("reviews") or {}, []
        if leeg(reviews.get("score")) and getal(reviews.get("aantal")) != 0:
            wat.append("reviews")
        if not any(not leeg(p.get("prijs")) for p in b.get("prijzen") or []):
            wat.append("prijzen")
        if leeg((b.get("advertenties") or {}).get("actief")):
            wat.append("advertenties")
        if not b.get("_eigen"):
            if leeg(b.get("positionering")):
                wat.append("positionering")
            if leeg((b.get("vacatures") or {}).get("aantal")):
                wat.append("vacatures")
            kvk = b.get("kvk") or {}
            if leeg(kvk.get("plaats")) and leeg(kvk.get("opgericht")):
                wat.append("plaats en oprichtingsjaar")
        if wat:
            regels.append((b["naam"], ", ".join(wat)))
    extra = scan.get("ontbreekt") or []
    return regels, [extra] if isinstance(extra, str) else [x for x in extra if not leeg(x)]


def sectie_ontbreekt(scan):
    regels, extra = ontbrekend(scan)
    if not regels and not extra:
        return ""
    punten = "".join(f"<li><b>{e(naam)}:</b> {e(wat)}</li>" for naam, wat in regels) + "".join(f"<li>{e(x)}</li>" for x in extra)
    return f"""<section><h2>Wat ontbreekt</h2><ul>{punten}</ul>
<p class="klein">Niet gevonden betekent niet dat het er niet is. Trek hier geen conclusies uit.</p></section>"""


def sectie_scores(scan, rijen):
    criteria = scan.get("criteria") or CRITERIA_STANDAARD
    kop = "".join(f"<th>{e(c)}</th>" for c in criteria)
    body = []
    for b in rijen:
        scores = b.get("scores") or {}
        cellen = "".join(score_cel(scores.get(c)) for c in criteria)
        naam = e(b["naam"]) + (' <span class="tag">jij</span>' if b.get("_eigen") else "")
        body.append(f'<tr class="{"eigen" if b.get("_eigen") else ""}"><th>{naam}</th>{cellen}</tr>')
    toel = scan.get("score_toelichting")
    toel_html = f"<p class=\"klein\">{e(toel)}</p>" if toel else ""
    return f"""<section><h2>Scorekaart</h2>
<table class="matrix"><thead><tr><th></th>{kop}</tr></thead><tbody>{"".join(body)}</tbody></table>
{toel_html}<p class="klein">Scores 1–5 zijn een inschatting van Claude op basis van de bronnen in dit rapport, geen meting.</p></section>"""


def sectie_reviews(rijen):
    data = []
    for b in rijen:
        r = b.get("reviews") or {}
        data.append((b, getal(r.get("score")), getal(r.get("aantal"))))
    if all(s is None for _, s, _ in data):
        return ""
    platforms = {str((b.get("reviews") or {}).get("platform", "")).strip().lower() for b, s, _ in data if s is not None}
    let_op = ""
    if len(platforms) > 1:
        let_op = '<p class="klein">Let op: deze scores komen van verschillende platforms en zijn dus niet één op één te vergelijken.</p>'
    max_aantal = max([a for _, _, a in data if a] or [1])
    regels = []
    for b, s, a in data:
        breedte_s = 0 if s is None else s / 5 * 100
        breedte_a = 0 if not a else a / max_aantal * 100
        cls = "eigen" if b.get("_eigen") else ""
        regels.append(
            f"""<div class="balk {cls}"><span class="bn">{e(b["naam"])}<small>{platform(b)}</small></span>
<span class="bk"><span class="bv" style="width:{breedte_s:.0f}%"></span></span><span class="bw">{"–" if s is None else reviewscore(s)}</span>
<span class="bk dun"><span class="bv a" style="width:{breedte_a:.0f}%"></span></span><span class="bw">{"–" if a is None else cijfer(a)}</span></div>"""
        )
    return f"""<section><h2>Reviews</h2>
<div class="balken"><div class="balk kopr"><span class="bn"></span><span class="bk-kop">Gemiddelde score (van 5)</span><span class="bw"></span><span class="bk-kop">Aantal reviews</span><span class="bw"></span></div>{"".join(regels)}</div>{let_op}</section>"""


def platform(b):
    r = b.get("reviews") or {}
    return (e(r["platform"]) if r.get("platform") else "") + bron(r.get("bron"))


def sectie_prijzen(rijen):
    producten = []
    for b in rijen:
        for p in b.get("prijzen") or []:
            naam = str(p.get("product", "")).strip()
            if naam and naam.lower() not in [x.lower() for x in producten]:
                producten.append(naam)
    if not producten:
        return ""
    kop = "".join(f"<th>{e(b['naam'])}</th>" for b in rijen)
    body = []
    for prod in producten:
        cellen = []
        for b in rijen:
            hit = next(
                (p for p in b.get("prijzen") or [] if str(p.get("product", "")).strip().lower() == prod.lower()),
                None,
            )
            cellen.append(f"<td>{prijs_cel(b, hit) if hit else NIET}</td>")
        body.append(f"<tr><th>{e(prod)}</th>{''.join(cellen)}</tr>")
    return f"""<section><h2>Prijzen</h2>
<table class="prijzen"><thead><tr><th></th>{kop}</tr></thead><tbody>{"".join(body)}</tbody></table>
<p class="klein">Openbare prijzen op de dag van de scan. Staat er "via", dan komt de prijs van een andere site dan die van het bedrijf zelf: controleer hem voordat je erop rekent.</p></section>"""


def kaart(b):
    r = b.get("reviews") or {}
    v = b.get("vacatures") or {}
    a = b.get("advertenties") or {}
    w = b.get("website_analyse") or {}
    kvk = b.get("kvk") or {}
    feiten = []
    if not leeg(kvk.get("opgericht")) or not leeg(kvk.get("plaats")):
        label = "KvK" if any(domein(u) == "kvk.nl" for u in bronnen_van(kvk.get("bron"))) else "Bedrijf (niet uit het KvK-register)"
        delen = [e(kvk["plaats"])] if not leeg(kvk.get("plaats")) else []
        delen += [f"sinds {e(kvk['opgericht'])}"] if not leeg(kvk.get("opgericht")) else []
        feiten.append(f"{label}: {', '.join(delen)}{bron(kvk.get('bron'))}")
    if leeg(r.get("score")) and leeg(r.get("aantal")):
        feiten.append(f"Reviews: {NIET}")
    elif leeg(r.get("score")) and getal(r.get("aantal")) == 0:
        feiten.append(f"Reviews: nog geen{(' op ' + e(r['platform'])) if r.get('platform') else ''}{bron(r.get('bron'))}")
    else:
        feiten.append(
            f"Reviews: {reviewscore(r.get('score'))} uit {cijfer(r.get('aantal'))}{(' (' + e(r['platform']) + ')') if r.get('platform') else ''}{bron(r.get('bron'))}"
        )
    feiten.append(
        f"Advertenties actief: {t(a.get('actief'))}{(', sinds ' + e(a['sinds'])) if a.get('sinds') else ''}{bron(a.get('bron'))}"
    )
    feiten.append(f"Vacatures: {t(v.get('aantal'))}{(' (' + e(', '.join(v['functies'])) + ')') if v.get('functies') else ''}{bron(v.get('bron'))}")
    return f"""<article class="kaart">
<header><h3>{e(b["naam"])}</h3><span>{link(b.get("website"))}</span></header>
{f'<p class="opm"><b>Let op:</b> {e(b["opmerking"])}</p>' if b.get("opmerking") else ""}
<p class="pos">{t(b.get("positionering"))}</p>
<div class="kol">
<div><h4>Voor wie</h4><p>{t(b.get("doelgroep"))}</p>
<h4>Wat ze beloven</h4>{lijst(b.get("usps"))}
<h4>Feiten</h4><ul class="feiten">{"".join(f"<li>{f}</li>" for f in feiten)}</ul></div>
<div><h4>Website: sterk</h4>{lijst(w.get("sterk"), "plus")}
<h4>Website: zwak</h4>{lijst(w.get("zwak"), "min")}
<h4>Klanten prijzen</h4>{lijst(r.get("plus"), "plus")}
<h4>Klanten klagen over</h4>{lijst(r.get("min"), "min")}
<h4>In hun advertenties</h4>{lijst(a.get("boodschappen"))}</div>
</div>
<p class="leer"><b>Wat jij hiervan leert:</b> {t(b.get("les"))}</p>
</article>"""


def sectie_veranderingen(scan):
    v = scan.get("veranderingen") or []
    if not v:
        return ""
    regels = "".join(f"<li><b>{e(x.get('wie', ''))}</b> {e(x.get('wat', ''))}{bron(x.get('bron'))}</li>" for x in v)
    return f'<section><h2>Veranderd sinds {e(scan.get("vorige_scan", "de vorige scan"))}</h2><ul>{regels}</ul></section>'


def sectie_bronnen(scan):
    bronnen = [b for b in scan.get("bronnen") or [] if url_ok(b.get("url"))]
    if not bronnen:
        return ""
    regels = "".join(f"<li>{link(b['url'], b['url'])} <span class='klein'>({e(b.get('gelezen', ''))})</span></li>" for b in bronnen)
    return f'<section class="bronnen"><h2>Bronnen</h2><ol>{regels}</ol></section>'


CSS = """
@page{size:A4;margin:14mm 13mm}
*{box-sizing:border-box}
body{margin:0;font:10.5pt/1.45 -apple-system,"Segoe UI",Helvetica,Arial,sans-serif;color:#1d2433;background:#fff}
.wrap{max-width:900px;margin:0 auto;padding:28px 22px}
a{color:var(--p)}
h1{font-size:25pt;line-height:1.1;margin:0 0 6px;color:var(--p)}
h2{font-size:14pt;color:var(--p);margin:0 0 10px;padding-bottom:5px;border-bottom:2px solid var(--a)}
h3{font-size:11.5pt;margin:0 0 4px}
h4{font-size:8.5pt;text-transform:uppercase;letter-spacing:.06em;color:#667085;margin:10px 0 3px}
section{margin:0 0 24px}
h2,h3,h4{break-after:avoid}tr,.balken,.samen,.leer,.opm{break-inside:avoid}thead{display:table-header-group}
.kop{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;padding:22px 24px;border-radius:14px;background:var(--p);color:#fff;margin-bottom:22px}
.kop h1{color:#fff}.kop p{margin:0;opacity:.85}
.kop .logo{max-height:46px;max-width:150px;background:#fff;padding:6px;border-radius:8px}
.eyebrow{font-size:8.5pt;letter-spacing:.12em;text-transform:uppercase;color:#fff;font-weight:700;margin-bottom:6px!important}
.samen{font-size:11.5pt;margin:0 0 20px;padding:12px 16px;border-left:4px solid var(--a);background:#f6f7fb;border-radius:0 8px 8px 0}
.kansen{display:grid;gap:10px}
.kans{display:flex;gap:12px;padding:11px 13px;border:1px solid #e4e7ec;border-radius:10px;break-inside:avoid}
.kans .nr{flex:0 0 28px;height:28px;border-radius:50%;background:var(--a);color:#fff;font-weight:700;display:flex;align-items:center;justify-content:center}
.kans p{margin:2px 0}.actie{color:var(--p)}
table{width:100%;border-collapse:collapse;font-size:9.5pt}
th,td{padding:6px 7px;border-bottom:1px solid #e4e7ec;text-align:left;vertical-align:top}
thead th{font-size:8.5pt;color:#667085;font-weight:600}
tr.eigen{background:#f1f4f9}
.match td:nth-child(2){white-space:nowrap}
.tag{font-size:7.5pt;background:var(--a);color:#fff;border-radius:4px;padding:1px 5px;margin-left:4px;vertical-align:1px}
.sc{white-space:nowrap}.sc b{font-size:8.5pt;margin-left:4px;color:#475467}
.stip i{display:inline-block;width:8px;height:8px;border-radius:50%;background:#e4e7ec;margin-right:2px}
.stip i.aan{background:var(--p)}.stip i.half{background:linear-gradient(90deg,var(--p) 50%,#e4e7ec 50%)}
.balken{display:grid;gap:6px}
.balk{display:grid;grid-template-columns:170px 1fr 34px 1fr 44px;gap:8px;align-items:center;font-size:9.5pt}
.balk.eigen .bn{font-weight:700}
.bk{height:12px;background:#eef0f4;border-radius:6px;overflow:hidden}.bk.dun{height:8px}
.bv{display:block;height:100%;background:var(--p);border-radius:6px}.bv.a{background:var(--a)}
.bk-kop{font-size:8pt;color:#667085}.bw{font-weight:600;text-align:right}
.kaart{border:1px solid #e4e7ec;border-radius:12px;padding:14px 16px;margin-bottom:14px;break-inside:avoid}
.kaart header{display:flex;justify-content:space-between;gap:10px;align-items:baseline}
.pos{font-style:italic;color:#475467;margin:2px 0 4px}
.kol{display:grid;grid-template-columns:1fr 1fr;gap:18px}
ul{margin:0;padding-left:17px}li{margin:1px 0}
ul.plus li::marker{content:"+  ";color:#12805c}ul.min li::marker{content:"–  ";color:#c4320a}
ul.feiten{padding-left:0;list-style:none}
.leer{margin:10px 0 0;padding:8px 11px;background:#f6f7fb;border-radius:8px}
.opm{margin:4px 0;padding:6px 10px;background:#f1f4f9;border-left:3px solid var(--a);border-radius:0 6px 6px 0}
.via{font-size:8pt;color:#c4320a;white-space:nowrap}
.bn small{display:block;font-size:7.5pt;color:#667085;font-weight:400}
.nv{color:#98a2b3;font-style:italic}
.bron{font-size:8pt;color:#667085}
.klein{font-size:8.5pt;color:#667085}
.bronnen ol{font-size:8.5pt;padding-left:20px;word-break:break-all}
footer{margin-top:26px;padding-top:10px;border-top:1px solid #e4e7ec;font-size:8.5pt;color:#667085}
@media (max-width:640px){.kol{grid-template-columns:1fr}.balk{grid-template-columns:100px 1fr 30px 1fr 40px}.kop{flex-direction:column}}
@media print{.wrap{padding:0;max-width:none}a{text-decoration:none}}
"""


def aantal_concurrenten(rijen):
    n = len([r for r in rijen if not r.get("_eigen")])
    return f"{n} concurrent" + ("" if n == 1 else "en")


def maak_html(scan):
    stijl = scan.get("huisstijl") or {}
    p = kleur(stijl.get("primair"), "#1B2A4A")
    a = kleur(stijl.get("accent"), "#F28C28")
    rijen = bedrijven(scan)
    eigen = (scan.get("eigen_bedrijf") or {}).get("naam", "")
    titel = f"Concurrentie-scan {scan.get('markt', '')}".strip()
    samen = scan.get("samenvatting")
    return f"""<!doctype html>
<html lang="nl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(titel)}</title><style>:root{{--p:{p};--a:{a}}}{CSS}</style></head>
<body><div class="wrap">
<div class="kop"><div><p class="eyebrow">Concurrentie-scan</p><h1>{t(scan.get("markt"))}</h1>
<p>{e(eigen)}{" · " if eigen else ""}{aantal_concurrenten(rijen)} · {e(scan.get("datum", ""))}</p></div>{logo_data(stijl.get("logo"))}</div>
{f'<p class="samen">{e(samen)}</p>' if samen else ""}
{sectie_match(scan)}
{sectie_kansen(scan)}
{sectie_ontbreekt(scan)}
{sectie_veranderingen(scan)}
{sectie_scores(scan, rijen)}
{sectie_reviews(rijen)}
{sectie_prijzen(rijen)}
<section><h2>Per concurrent</h2>{"".join(kaart(b) for b in rijen if not b.get("_eigen"))}</section>
{sectie_bronnen(scan)}
<footer>Gemaakt met Claude op {e(scan.get("datum", ""))}. Alleen openbare bronnen. Controleer cijfers voordat je erop beslist.</footer>
</div></body></html>"""


def vind_browser():
    kandidaten = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ]
    for naam in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "msedge"):
        pad = shutil.which(naam)
        if pad:
            kandidaten.insert(0, pad)
    return next((k for k in kandidaten if os.path.isfile(k)), None)


def maak_pdf(html_pad, pdf_pad):
    browser = vind_browser()
    if not browser:
        return "geen Chrome, Chromium of Edge gevonden"
    profiel = tempfile.mkdtemp(prefix="concurrentie-scan-")
    try:
        subprocess.run(
            [browser, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={profiel}",
             "--no-pdf-header-footer", f"--print-to-pdf={pdf_pad}", "file://" + os.path.abspath(html_pad)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as fout:
        return f"pdf mislukt: {fout}"
    finally:
        shutil.rmtree(profiel, ignore_errors=True)
    return None if os.path.isfile(pdf_pad) and os.path.getsize(pdf_pad) > 0 else "pdf mislukt"


def controle(scan):
    meldingen = []
    concurrenten = [c for c in scan.get("concurrenten", []) if isinstance(c, dict)]
    if not concurrenten:
        meldingen.append("geen concurrenten in de scan")
    for k in scan.get("kansen") or []:
        if not bronnen_van(k.get("bron")):
            meldingen.append(f"kans zonder bron: {k.get('titel', '?')}")
    for c in concurrenten:
        mist = [veld for veld in ("positionering", "reviews", "advertenties", "vacatures") if leeg(c.get(veld))]
        if mist:
            meldingen.append(f"{c.get('naam', '?')}: niet gevonden: {', '.join(mist)}")
    # Telefoonnummers en mailadressen horen niet in het rapport (vaak van een eenmanszaak).
    tekst = re.sub(r"https?://\S+", "", json.dumps(scan, ensure_ascii=False))
    if re.search(r"(?<![\d.,])(?:\+31|0031|0)[\s-]?[1-9](?:[\s-]?\d){7,8}(?!\d)", tekst) or re.search(r"[\w.+-]+@[\w-]+\.\w{2,}", tekst):
        meldingen.append("telefoonnummer of mailadres in de tekst; haal het weg")
    # Een score zonder gegevens is een gok; een prijs van een derde hoort nagekeken.
    nodig = {"Reviews": ("reviews", "score"), "Adverteren": ("advertenties", "actief"), "Groei": ("vacatures", "aantal")}
    for b in bedrijven(scan):
        for criterium, (veld, sleutel) in nodig.items():
            if not leeg((b.get("scores") or {}).get(criterium)) and leeg((b.get(veld) or {}).get(sleutel)):
                meldingen.append(f"{b['naam']}: score voor {criterium} zonder gegevens; haal de score weg")
        for p in b.get("prijzen") or []:
            if not leeg(p.get("prijs")) and not bronnen_van(p.get("bron")):
                meldingen.append(f"{b['naam']}: prijs zonder bron: {p.get('product', '?')}")
            elif van_derde(b, p):
                meldingen.append(f"{b['naam']}: prijs van een andere site: {p.get('product', '?')} ({domein(bronnen_van(p['bron'])[0])})")
    return meldingen


def main():
    if len(sys.argv) != 3:
        sys.exit("Gebruik: python3 maak_rapport.py <scan.json> <uitvoermap>")
    with open(sys.argv[1], encoding="utf-8") as f:
        scan = json.load(f)
    map_ = os.path.expanduser(sys.argv[2])
    os.makedirs(map_, exist_ok=True)
    html_pad = os.path.join(map_, "rapport.html")
    with open(html_pad, "w", encoding="utf-8") as f:
        f.write(maak_html(scan))
    print(f"HTML: {html_pad}")
    fout = maak_pdf(html_pad, os.path.join(map_, "rapport.pdf"))
    print(f"PDF:  {os.path.join(map_, 'rapport.pdf')}" if not fout else f"PDF:  niet gemaakt ({fout}); open de HTML en kies Afdrukken → PDF")
    for m in controle(scan):
        print(f"Let op: {m}")


if __name__ == "__main__":
    main()
