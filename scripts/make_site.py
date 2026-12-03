#!/usr/bin/env python3
"""Maakt de figuren en de website uit data/dagwaarden.csv.

    python scripts/make_site.py --out _site
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import os
import shutil
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import weerdata as w  # noqa: E402

TZ = ZoneInfo("Europe/Brussels")
MAANDEN = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus",
           "september", "oktober", "november", "december"]
MAAND_KORT = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]
MAAND_INIT = ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"]
DAGEN = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]

# Kleuren: rood/blauw = warm/koud (gevalideerd op kleurenblindheid, licht en donker),
# grijze banden voor normalen en records, tekst altijd in neutrale inkt.
THEMES = {
    "licht": dict(surface="#ffffff", ink="#191919", ink2="#666666", grid="#e7e7e7", axis="#c2c2c2",
                  red="#ec4647", blue="#257de0", band1="#f0f0f0", band2="#d9d9d9",
                  past="#d4d4d4", prev="#666666"),
    "donker": dict(surface="#191919", ink="#efefef", ink2="#9c9c9c", grid="#303030", axis="#474747",
                   red="#eb6263", blue="#338ced", band1="#2b2b2b", band2="#414141",
                   past="#3f3f3f", prev="#9c9c9c"),
}

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.titlesize": 11,
    "axes.titleweight": "bold", "axes.titlelocation": "left", "legend.frameon": False,
    "lines.solid_capstyle": "round", "lines.solid_joinstyle": "round",
})


# --------------------------------------------------------------------------
# Opmaak
# --------------------------------------------------------------------------

def nl(x, dec=1, sign=False, unit=""):
    """Getal in Belgische notatie: komma als decimaalteken, echt minteken."""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "–"
    s = f"{x:+.{dec}f}" if sign else f"{x:.{dec}f}"
    s = s.replace(".", ",").replace("-", "−")
    return f"{s}{unit}"


def datum_nl(d: dt.date, weekdag=False, jaar=False) -> str:
    s = f"{d.day} {MAANDEN[d.month - 1]}"
    if jaar:
        s += f" {d.year}"
    return f"{DAGEN[d.weekday()]} {s}" if weekdag else s


def style_axes(ax, t):
    ax.set_facecolor(t["surface"])
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(t["axis"])
    ax.spines["bottom"].set_linewidth(0.8)
    ax.tick_params(colors=t["ink2"], length=0, labelsize=9)
    ax.grid(True, which="major", color=t["grid"], linewidth=0.6)
    ax.set_axisbelow(True)
    ax.title.set_color(t["ink"])
    ax.yaxis.label.set_color(t["ink2"])


def month_axis(ax, t, initialen=False):
    """Maandgrenzen als rasterlijnen, maandnamen in het midden (x = dagnummer)."""
    starts = [pd.Timestamp(2001, m, 1).dayofyear for m in range(1, 13)] + [366]
    ax.set_xticks(starts)
    ax.set_xticklabels([])
    ax.set_xticks([(a + b) / 2 for a, b in zip(starts[:-1], starts[1:])], minor=True)
    labels = MAAND_INIT if initialen else MAAND_KORT
    ax.set_xticklabels(labels, minor=True)
    ax.tick_params(axis="x", which="both", length=0, colors=t["ink2"])
    ax.set_xlim(1, 366)


def legend(ax, t, handles, **kw):
    leg = ax.legend(handles=handles, loc=kw.pop("loc", "upper left"), fontsize=8.5,
                    handlelength=1.6, borderaxespad=0.2, **kw)
    for txt in leg.get_texts():
        txt.set_color(t["ink2"])
    return leg


def end_label(ax, t, x, y, text, color, dy=0.0):
    """Eindpunt (≥8px, met ring in de achtergrondkleur) + waarde rechts ervan."""
    ax.plot([x], [y], "o", ms=5, color=color, mec=t["surface"], mew=1.5, zorder=5, clip_on=False)
    ax.annotate(text, (x, y), xytext=(7, dy), textcoords="offset points", va="center",
                fontsize=8.5, color=t["ink"], annotation_clip=False)


def header(fig, t, titel, sub):
    h = fig.get_figheight()  # vaste afstanden in inch, ongeacht de figuurhoogte
    fig.text(0.012, 1 - 0.08 / h, titel, ha="left", va="top", fontsize=12.5, weight="bold", color=t["ink"])
    fig.text(0.012, 1 - 0.36 / h, sub, ha="left", va="top", fontsize=9, color=t["ink2"])


def plot_top(fig):
    """Bovenrand van de grafiek, net onder titel en ondertitel."""
    return 1 - 0.68 / fig.get_figheight()


def save(fig, out: Path, naam: str, theme: str, t):
    fig.savefig(out / f"{naam}-{theme}.png", dpi=200, facecolor=t["surface"])
    plt.close(fig)


# --------------------------------------------------------------------------
# Figuren
# --------------------------------------------------------------------------

def fig_temperatuur(y, clim, jaar, ref, t):
    fig = plt.figure(figsize=(10, 4.6))
    ax = fig.add_axes([0.05, 0.08, 0.89, plot_top(fig) - 0.08])
    style_axes(ax, t)
    warm, koud = w.records(y, clim)
    clim = clim.loc[1:365]  # dag 366 bestaat enkel in schrikkeljaren
    x = clim.index.values
    ax.fill_between(x, clim["tmin_record"], clim["tmax_record"], color=t["band1"], lw=0)
    ax.fill_between(x, clim["tmin"], clim["tmax"], color=t["band2"], lw=0)
    ax.axhline(0, color=t["axis"], lw=0.8)
    full = y.reindex(range(1, y.index.max() + 1))
    ax.plot(full.index, full["tmax"], color=t["red"], lw=1.3)
    ax.plot(full.index, full["tmin"], color=t["blue"], lw=1.3)
    # bolletjes: dagrecord geëvenaard of gebroken (ring in achtergrondkleur)
    dot = dict(ls="", marker="o", ms=6, mec=t["surface"], mew=1.2, zorder=4)
    ax.plot(warm, y.loc[warm, "tmax"], color=t["red"], **dot)
    ax.plot(koud, y.loc[koud, "tmin"], color=t["blue"], **dot)
    last = y.index.max()
    hi, lo = y.loc[last, "tmax"], y.loc[last, "tmin"]
    gap = 7 if (hi - lo) < 3 else 0          # labels uit elkaar als de lijnen samenkomen
    end_label(ax, t, last, hi, nl(hi, unit="°"), t["red"], dy=gap)
    end_label(ax, t, last, lo, nl(lo, unit="°"), t["blue"], dy=-gap)
    month_axis(ax, t)
    ax.set_ylim(np.floor(clim["tmin_record"].min() / 5) * 5 - 2, np.ceil(clim["tmax_record"].max() / 5) * 5 + 2)
    ax.yaxis.set_major_formatter(lambda v, _: nl(v, 0, unit="°"))
    legend(ax, t, [
        Line2D([], [], color=t["red"], lw=1.6, label=f"Tmax {jaar}"),
        Line2D([], [], color=t["blue"], lw=1.6, label=f"Tmin {jaar}"),
        Line2D([], [], color=t["red"], **dot, label=f"Dagrecord warm ({len(warm)}×)"),
        Line2D([], [], color=t["blue"], **dot, label=f"Dagrecord koud ({len(koud)}×)"),
        Patch(color=t["band2"], label=f"Normaal (gem. Tmin – Tmax {ref})"),
        Patch(color=t["band1"], label=f"Records ({ref})"),
    ], ncol=3)
    header(fig, t, f"Temperatuur {jaar}",
           f"Dagelijkse minimum- en maximumtemperatuur, met normaal en records over {ref}")
    return fig


def fig_afwijking(y, jaar, ref, t):
    fig = plt.figure(figsize=(10, 3.6))
    ax = fig.add_axes([0.05, 0.10, 0.89, plot_top(fig) - 0.10])
    style_axes(ax, t)
    s = y["tano_s"].reindex(range(1, y.index.max() + 1))
    x = s.index.values
    ax.fill_between(x, s, 0, where=s >= 0, interpolate=True, color=t["red"], alpha=0.35, lw=0)
    ax.fill_between(x, s, 0, where=s < 0, interpolate=True, color=t["blue"], alpha=0.35, lw=0)
    ax.axhline(0, color=t["axis"], lw=0.8)
    ax.plot(x, s, color=t["ink"], lw=1.2)
    gem = y["tano"].mean()
    ax.axhline(gem, color=t["ink2"], lw=0.7, xmax=0.995)
    ax.annotate(f"gemiddeld {jaar}: {nl(gem, 2, sign=True)} °C", (366, gem), xytext=(0, 4),
                textcoords="offset points", ha="right", va="bottom", fontsize=8.5, color=t["ink2"])
    month_axis(ax, t)
    lim = max(6, np.ceil(np.nanmax(np.abs(s)) + 0.5))
    ax.set_ylim(-lim, lim)
    ax.yaxis.set_major_formatter(lambda v, _: nl(v, 0, sign=v != 0, unit="°"))
    legend(ax, t, [Patch(color=t["red"], alpha=0.35, label="warmer dan normaal"),
                   Patch(color=t["blue"], alpha=0.35, label="kouder dan normaal")],
           loc="lower left", ncol=2)
    header(fig, t, f"Temperatuurafwijking {jaar}",
           f"Daggemiddelde t.o.v. de normaal {ref}, 7-daags voortschrijdend gemiddelde")
    return fig


def fig_neerslag(y, clim, jaar, ref, t):
    fig = plt.figure(figsize=(10, 4.0))
    ax = fig.add_axes([0.06, 0.09, 0.86, plot_top(fig) - 0.09])
    style_axes(ax, t)
    clim = clim.loc[1:365]
    x = clim.index.values
    ax.fill_between(x, clim["pcum_min"], clim["pcum_max"], color=t["band1"], lw=0)
    ax.plot(x, clim["pcum"], color=t["ink2"], lw=1.2)
    full = y["pcum"].reindex(range(1, y.index.max() + 1)).ffill()
    ax.plot(full.index, full, color=t["blue"], lw=2)
    last = y.index.max()
    end_label(ax, t, last, full.loc[last], f"{full.loc[last]:.0f} mm", t["blue"])
    end_label(ax, t, 365, clim["pcum"].dropna().iloc[-1],
              f"{clim['pcum'].dropna().iloc[-1]:.0f} mm", t["ink2"])
    month_axis(ax, t)
    ax.set_ylim(0, np.ceil(clim["pcum_max"].max() / 200) * 200)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}")
    ax.set_ylabel("mm")
    legend(ax, t, [
        Line2D([], [], color=t["blue"], lw=2, label=f"{jaar}"),
        Line2D([], [], color=t["ink2"], lw=1.2, label=f"Normaal {ref}"),
        Patch(color=t["band1"], label=f"Droogste – natste stand {ref}"),
    ])
    header(fig, t, f"Neerslag {jaar}", "Cumulatieve neerslag sinds 1 januari")
    return fig


def fig_maanden(df, jaar, ref, laatste, t):
    m = w.monthly(df)
    jaren = sorted(j for j in m.index.get_level_values(0).unique() if w.EERSTE_JAAR <= j <= jaar)
    refj = [j for j in jaren if j < jaar]
    # enkel volledige maanden van het lopende jaar
    volledig = [mm for mm in range(1, 13)
                if (pd.Timestamp(jaar, mm, 1) + pd.offsets.MonthEnd(0)).date() <= laatste]
    x = np.arange(1, 13)

    def reeks(j, kol):
        s = m.loc[j, kol] if j in m.index.get_level_values(0) else pd.Series(dtype=float)
        return s.reindex(x)

    fig, axs = plt.subplots(2, 2, figsize=(10, 7.4))
    fig.subplots_adjust(left=0.06, right=0.96, top=1 - 0.95 / 7.4, bottom=0.05, hspace=0.38, wspace=0.16)
    specs = [("temp", "Maandtemperatuur", "°C", t["red"]),
             ("pcum", "Cumulatieve neerslag", "mm", t["blue"])]
    for rij, (kol, naam, unit, kleur) in enumerate(specs):
        nu = reeks(jaar, kol).where(x <= max(volledig, default=0))
        vorig = reeks(jaar - 1, kol)
        alle = pd.DataFrame({j: reeks(j, kol) for j in refj})
        mu, sd = alle.mean(axis=1), alle.std(axis=1, ddof=1)
        fmt = (lambda v, _: nl(v, 0, unit="°")) if kol == "temp" else (lambda v, _: f"{v:.0f}")

        ax = axs[rij, 0]
        style_axes(ax, t)
        for j in refj[:-1]:
            ax.plot(x, alle[j], color=t["past"], lw=0.9)
        ax.plot(x, vorig, color=t["prev"], lw=1.2)
        ax.plot(x, nu, color=kleur, lw=2.2)
        ax.set_title(f"{naam}, alle jaren", pad=8, color=t["ink"])
        legend(ax, t, [Line2D([], [], color=t["past"], lw=1.2, label=f"{refj[0]}–{refj[-2]}"),
                       Line2D([], [], color=t["prev"], lw=1.2, label=f"{jaar - 1}"),
                       Line2D([], [], color=kleur, lw=2.2, label=f"{jaar}")],
               loc="upper left" if kol == "pcum" else "lower center", ncol=3 if kol == "temp" else 1)

        ax2 = axs[rij, 1]
        style_axes(ax2, t)
        ax2.fill_between(x, mu - 2 * sd, mu + 2 * sd, color=t["band1"], lw=0)
        ax2.fill_between(x, mu - sd, mu + sd, color=t["band2"], lw=0)
        ax2.plot(x, mu, color=t["ink2"], lw=1.2)
        ax2.plot(x, vorig, color=t["prev"], lw=1, alpha=0.6)
        ax2.plot(x, nu, color=kleur, lw=2.2)
        ax2.set_title(f"{naam} {jaar} t.o.v. {ref}", pad=8, color=t["ink"])
        legend(ax2, t, [Line2D([], [], color=kleur, lw=2.2, label=f"{jaar}"),
                        Line2D([], [], color=t["prev"], lw=1, alpha=0.6, label=f"{jaar - 1}"),
                        Line2D([], [], color=t["ink2"], lw=1.2, label="Gemiddelde"),
                        Patch(color=t["band2"], label="± 1σ"), Patch(color=t["band1"], label="± 2σ")],
               loc="upper left" if kol == "pcum" else "lower center", ncol=3 if kol == "temp" else 1)

        lo = min(alle.min().min(), (mu - 2 * sd).min(), nu.min())
        hi = max(alle.max().max(), (mu + 2 * sd).max(), nu.max())
        for a in (ax, ax2):
            a.set_xticks(x)
            a.set_xticklabels(MAAND_INIT)
            a.set_xlim(0.7, 12.3)
            a.yaxis.set_major_formatter(fmt)
            if kol == "temp":
                a.set_ylim(np.floor(lo / 5) * 5 - 5, np.ceil(hi / 5) * 5)
            else:
                a.set_ylim(0, np.ceil(hi / 200) * 200)
    tot = f"t.e.m. {MAANDEN[max(volledig) - 1]}" if volledig else "nog geen volledige maand"
    header(fig, t, f"Maandoverzicht {jaar}",
           f"Volledige maanden ({tot}); temperatuur = (gem. Tmin + gem. Tmax) / 2")
    return fig


# --------------------------------------------------------------------------
# Website
# --------------------------------------------------------------------------

def tile(label, value, sub=""):
    sub_html = f'<div class="sub">{html.escape(sub)}</div>' if sub else ""
    return (f'<div class="tile"><div class="label">{html.escape(label)}</div>'
            f'<div class="value">{html.escape(value)}</div>{sub_html}</div>')


def figure(naam, alt, caption):
    return f"""
    <figure class="card">
      <picture>
        <source srcset="{naam}-donker.png" media="(prefers-color-scheme: dark)">
        <img src="{naam}-licht.png" alt="{html.escape(alt)}" loading="lazy">
      </picture>
      <figcaption>{html.escape(caption)}</figcaption>
    </figure>"""


def build(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    df = w.load()
    laatste = df.index.max().date()
    jaar = laatste.year
    ref = f"{w.EERSTE_JAAR}–{jaar - 1}"
    clim = w.climatology(df, jaar)
    y = w.year_series(df, jaar, clim)

    # maandoverzicht: zolang het nieuwe jaar nog geen volledige maand heeft (januari),
    # blijft het vorige, volledige jaar staan
    eerste_maand_af = (pd.Timestamp(jaar, 1, 31)).date() <= laatste
    maand_jaar = jaar if eerste_maand_af else jaar - 1
    maand_ref = f"{w.EERSTE_JAAR}–{maand_jaar - 1}"
    rec_warm, rec_koud = w.records(y, clim)

    for theme, t in THEMES.items():
        save(fig_temperatuur(y, clim, jaar, ref, t), out, "temperatuur", theme, t)
        save(fig_afwijking(y, jaar, ref, t), out, "afwijking", theme, t)
        save(fig_neerslag(y, clim, jaar, ref, t), out, "neerslag", theme, t)
        save(fig_maanden(df, maand_jaar, maand_ref, laatste, t), out, "maanden", theme, t)
    shutil.copy(w.CSV_PATH, out / "dagwaarden.csv")

    # --- kerncijfers
    dag = y.index.max()
    g = y.loc[dag]
    n = clim.loc[dag]
    gisteren = [
        tile("Minimumtemperatuur", nl(g.tmin, unit=" °C"), f"{nl(g.tmin - n.tmin, sign=True)}° t.o.v. normaal"),
        tile("Maximumtemperatuur", nl(g.tmax, unit=" °C"), f"{nl(g.tmax - n.tmax, sign=True)}° t.o.v. normaal"),
        tile("Neerslag", "0 mm" if g.neerslag == 0 else nl(g.neerslag, unit=" mm")),
        tile("Max. windstoot", nl(g.windstoot, unit=" km/u")),
    ]
    p_norm = clim.loc[dag, "pcum"]
    warm, koud = y["tmax"].idxmax(), y["tmin"].idxmin()
    datum = lambda d: datum_nl(dt.date(jaar, 1, 1) + dt.timedelta(days=int(d) - 1))  # noqa: E731
    jaarcijfers = [
        tile("Gem. afwijking", nl(y["tano"].mean(), 2, sign=True, unit=" °C"), f"temperatuur t.o.v. {ref}"),
        tile("Neerslag", f"{y['pcum'].iloc[-1]:.0f} mm",
             f"{y['pcum'].iloc[-1] / p_norm * 100:.0f} % van normaal ({p_norm:.0f} mm)"),
        tile("Warmste dag", nl(y.loc[warm, "tmax"], unit=" °C"), datum(warm)),
        tile("Koudste nacht", nl(y.loc[koud, "tmin"], unit=" °C"), datum(koud)),
        tile("Zomerse dagen", f"{(y['tmax'] >= 25).sum()}", "Tmax ≥ 25 °C"),
        tile("Vorstdagen", f"{(y['tmin'] <= 0).sum()}", "Tmin ≤ 0 °C"),
    ]

    rows = []
    for d, r in df.tail(14).iloc[::-1].iterrows():
        rows.append(f"<tr><td>{datum_nl(d.date(), weekdag=True)}</td><td>{nl(r.tmin)}</td>"
                    f"<td>{nl(r.tmax)}</td><td>{nl(r.neerslag)}</td><td>{nl(r.windstoot)}</td></tr>")

    repo = os.environ.get("GITHUB_REPOSITORY")
    bron = (f' · <a href="https://github.com/{html.escape(repo)}">broncode</a>' if repo else "")
    nu = dt.datetime.now(TZ)
    pcum_nu = y["pcum"].iloc[-1]

    page = f"""<!DOCTYPE html>
<html lang="nl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Weerstation Noorderkempen</title>
<meta name="description" content="Dagelijkse temperatuur, neerslag en wind van Weerstation Noorderkempen, met vergelijking t.o.v. {ref}.">
<style>
  :root {{
    color-scheme: light dark;
    --page: #f9f9f9; --surface: #ffffff; --ink: #191919; --ink2: #666666;
    --hairline: rgba(11,11,11,0.10); --grid: #e7e7e7;
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --page: #0b0b0b; --surface: #191919; --ink: #efefef; --ink2: #9c9c9c;
             --hairline: rgba(255,255,255,0.10); --grid: #303030; }}
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: var(--page); color: var(--ink);
          font: 16px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }}
  main {{ max-width: 1040px; margin: 0 auto; padding: 32px 20px 48px; }}
  header h1 {{ font-size: 28px; line-height: 1.2; margin: 0 0 4px; }}
  header p {{ margin: 0; color: var(--ink2); }}
  h2 {{ font-size: 18px; margin: 36px 0 12px; }}
  .tiles {{ display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); }}
  .tile, .card {{ background: var(--surface); border: 1px solid var(--hairline); border-radius: 12px; }}
  .tile {{ padding: 14px 16px; }}
  .tile .label {{ color: var(--ink2); font-size: 14px; }}
  .tile .value {{ font-size: 26px; font-weight: 600; line-height: 1.3; }}
  .tile .sub {{ color: var(--ink2); font-size: 13px; }}
  .card {{ margin: 0 0 16px; padding: 12px; overflow: hidden; }}
  .card img {{ display: block; width: 100%; height: auto; }}
  figcaption {{ color: var(--ink2); font-size: 14px; padding: 8px 4px 0; }}
  table {{ width: 100%; border-collapse: collapse; background: var(--surface);
           border: 1px solid var(--hairline); border-radius: 12px; overflow: hidden; }}
  th, td {{ padding: 8px 12px; text-align: right; font-variant-numeric: tabular-nums;
            border-bottom: 1px solid var(--grid); }}
  th:first-child, td:first-child {{ text-align: left; }}
  th {{ color: var(--ink2); font-weight: 600; font-size: 14px; }}
  tr:last-child td {{ border-bottom: 0; }}
  footer {{ margin-top: 36px; color: var(--ink2); font-size: 14px; }}
  a {{ color: inherit; }}
</style>
</head>
<body>
<main>
  <header>
    <h1>Weerstation Noorderkempen</h1>
    <p>Gegevens t.e.m. {datum_nl(laatste, weekdag=True, jaar=True)} · elke ochtend automatisch bijgewerkt</p>
  </header>

  <h2>{datum_nl(laatste, weekdag=True).capitalize()}</h2>
  <div class="tiles">{''.join(gisteren)}</div>

  <h2>{jaar} tot nu toe</h2>
  <div class="tiles">{''.join(jaarcijfers)}</div>

  <h2>Figuren</h2>
  {figure("temperatuur", f"Dagelijkse Tmax en Tmin in {jaar} tegen de normaal en de records van {ref}.",
          f"Rood en blauw: maximum- en minimumtemperatuur {jaar}. Donkergrijze band: normaal; lichtgrijze band: records {ref}. "
          f"Bolletjes: dag waarop het record van die dag geëvenaard of gebroken werd ({len(rec_warm)}× warm, {len(rec_koud)}× koud).")}
  {figure("afwijking", f"Temperatuurafwijking {jaar} t.o.v. {ref}, gemiddeld {nl(y['tano'].mean(), 2, sign=True)} °C.",
          "Rood: warmer dan normaal; blauw: kouder dan normaal.")}
  {figure("neerslag", f"Cumulatieve neerslag {jaar}: {pcum_nu:.0f} mm, normaal tot deze datum {p_norm:.0f} mm.",
          f"Blauw: {jaar}. Grijze lijn: normaal; grijze band: droogste tot natste stand op die dag in {ref}.")}
  {figure("maanden", f"Maandtemperatuur en cumulatieve maandneerslag {maand_jaar} tegen alle jaren sinds {w.EERSTE_JAAR}.",
          "Links alle jaren, rechts het gemiddelde met spreiding (± 1σ en ± 2σ).")}

  <h2>Laatste 14 dagen</h2>
  <table>
    <thead><tr><th>Datum</th><th>Tmin (°C)</th><th>Tmax (°C)</th><th>Neerslag (mm)</th><th>Windstoot (km/u)</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>

  <footer>
    Data: Weather Underground-station {w.STATION} · normalen {ref} ·
    <a href="dagwaarden.csv">alle dagwaarden (CSV)</a>{bron} ·
    gemaakt op {nu:%d/%m/%Y %H:%M}
  </footer>
</main>
</body>
</html>
"""
    (out / "index.html").write_text(page, encoding="utf-8")
    print(f"Website gemaakt in {out} (data t.e.m. {laatste:%d/%m/%Y})")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=w.ROOT / "_site")
    build(ap.parse_args().out)
