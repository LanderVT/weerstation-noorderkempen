#!/usr/bin/env python3
"""Neemt wijzigingen uit het Excel-jarenbestand over op de website (Excel gaat altijd voor).

    python scripts/sync_excel.py /pad/naar/Weerdata [--altijd] [--proef]

Gebruikt het nieuwste WeerKempen_jaren_<jaar>.xlsx in die map. Staat het bestand open in
Excel, dan wordt er niets gedaan (de volgende run, na het sluiten, neemt het over).
Zonder --altijd gebeurt er enkel iets als het Excel-bestand gewijzigd is sinds de vorige
geslaagde synchronisatie. Wijzigingen in data/dagwaarden.csv worden gecommit en gepusht.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import export_excel  # noqa: E402
import weerdata as w  # noqa: E402

DATA = "data/dagwaarden.csv"
STAMP = w.ROOT / ".git" / "excel-sync.json"   # niet in de repository zelf


def git(*args, check=True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(w.ROOT), *args], check=check,
                          capture_output=True, text=True)


def newest_workbook(folder: Path) -> Path | None:
    found = [(int(m.group(1)), f) for f in folder.glob("WeerKempen_jaren_*.xlsx")
             if (m := re.fullmatch(r"WeerKempen_jaren_(\d{4})\.xlsx", f.name))]
    return max(found)[1] if found else None


def is_open_in_excel(path: Path) -> bool:
    return any((path.parent / n).exists() for n in ("~$" + path.name, "~$" + path.name[2:]))


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("map", type=Path, help="map met WeerKempen_jaren_<jaar>.xlsx")
    p.add_argument("--altijd", action="store_true", help="ook als Excel niet gewijzigd is")
    p.add_argument("--proef", action="store_true", help="niets wegschrijven of pushen")
    args = p.parse_args()
    print(f"=== {dt.datetime.now():%Y-%m-%d %H:%M:%S} ===")

    xlsx = newest_workbook(args.map)
    if xlsx is None:
        print(f"Geen WeerKempen_jaren_<jaar>.xlsx gevonden in {args.map}")
        return 1
    if is_open_in_excel(xlsx):
        print(f"{xlsx.name} staat open in Excel — later opnieuw.")
        return 0
    stamp = {"bestand": xlsx.name, "mtime": xlsx.stat().st_mtime}
    if not args.altijd and STAMP.exists() and json.loads(STAMP.read_text()) == stamp:
        print(f"{xlsx.name} niet gewijzigd sinds de vorige synchronisatie.")
        return 0

    if git("status", "--porcelain", "--", DATA).stdout.strip():
        print(f"{DATA} heeft lokale, niet-gecommitte wijzigingen — eerst opkuisen.")
        return 1
    excel = export_excel.read_excel(xlsx)

    for poging in range(1, 4):
        git("fetch", "-q", "origin", "main")
        ff = git("merge", "-q", "--ff-only", "origin/main", check=False)
        if ff.returncode != 0:
            print(f"Kan niet bijwerken met GitHub (fast-forward mislukt):\n{ff.stderr.strip()}")
            return 1
        csv = w.load()
        new = export_excel.merge(csv, excel)
        diff = export_excel.changes(csv, new)
        if not diff:
            print(f"Website-data is gelijk aan {xlsx.name}.")
            break
        for d, txt in diff[:20]:
            print(f"  {d:%d/%m/%Y}: {txt}")
        if args.proef:
            print(f"[proef] {len(diff)} dag(en) zouden overgenomen worden.")
            return 0
        w.save(new)
        dagen = ", ".join(f"{d:%d/%m}" for d, _ in diff[:6]) + (" …" if len(diff) > 6 else "")
        git("commit", "-q", "-m", f"Overgenomen uit Excel: {dagen} ({len(diff)} dag(en))", "--", DATA)
        push = git("push", "-q", "origin", "HEAD:main", check=False)
        if push.returncode == 0:
            print(f"✓ {len(diff)} dag(en) overgenomen uit {xlsx.name} en naar GitHub gepusht.")
            break
        # iemand (de GitHub-bot) was ons voor: commit ongedaan maken en opnieuw proberen
        print(f"Push geweigerd (poging {poging}), opnieuw met de nieuwste versie ...")
        git("reset", "-q", "--soft", "HEAD~1")
        git("restore", "-q", "--staged", "--worktree", "--", DATA)
    else:
        print("Pushen is 3 keer mislukt — volgende keer opnieuw.")
        return 1

    if not args.proef:
        STAMP.write_text(json.dumps(stamp))
    return 0


if __name__ == "__main__":
    sys.exit(main())
