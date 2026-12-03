# Weerstation Noorderkempen

Dagelijkse temperatuur, neerslag en wind van Weerstation Noorderkempen
(Weather Underground-station **IMERKS1**), met figuren die elke ochtend automatisch
worden bijgewerkt en gepubliceerd via GitHub Pages.

## Hoe het werkt

Elke ochtend draait [`.github/workflows/dagelijks.yml`](.github/workflows/dagelijks.yml):

1. `scripts/update_data.py` haalt de dagsamenvatting van gisteren (en eventuele gaten
   van de laatste 10 dagen) op via de officiële PWS-API van Weather Underground en voegt
   ze toe aan [`data/dagwaarden.csv`](data/dagwaarden.csv).
2. De nieuwe dagen worden teruggeschreven naar de repository.
3. `scripts/make_site.py` maakt de figuren (licht en donker) en de webpagina.
4. De website wordt gepubliceerd via GitHub Pages.

## Data

`data/dagwaarden.csv` bevat één rij per dag sinds 1 januari 2010:

| kolom | betekenis |
|---|---|
| `datum` | JJJJ-MM-DD |
| `tmin`, `tmax` | minimum- en maximumtemperatuur (°C) |
| `neerslag` | neerslagsom (mm); waarden t.e.m. 0,2 mm tellen als 0 (één tik van de regenmeter is meestal dauw of rijp) |
| `windstoot` | hoogste windstoot (km/u); niet beschikbaar voor de oudste jaren |

**Normalen** zijn het gemiddelde over 2010 t.e.m. het vorige jaar. Dagen worden uitgelijnd
op hun dagnummer in het jaar, net zoals in het oorspronkelijke Excel-werkboek.

## Instellen

- Repository secret **`WU_API_KEY`**: de API-sleutel van de stationseigenaar
  (https://www.wunderground.com/member/api-keys).
- *Settings → Pages → Source*: **GitHub Actions**.
- De workflow kan ook manueel gestart worden via het tabblad *Actions* → *Dagelijkse update* → *Run workflow*.

## Lokaal draaien

```bash
pip install -r requirements.txt
WU_API_KEY=... python scripts/update_data.py   # nieuwe dagen ophalen
python scripts/make_site.py --out _site        # figuren + website in _site/
```

Na correcties in het Excel-werkboek kan de volledige historiek opnieuw geëxporteerd worden
(vereist `openpyxl`):

```bash
python scripts/export_excel.py /pad/naar/WeerKempen_jaren_2026.xlsx
```
