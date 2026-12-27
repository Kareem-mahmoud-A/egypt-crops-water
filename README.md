# Egypt's crops: what a feddan earns, and what it drinks

A dashboard built on Egyptian public statistics: for fifteen crops, what one feddan
produces, what that output is worth at farm-gate prices, and how much irrigation water
it takes to grow. It ends in a ranking a farmer or a planner can argue with: **Egyptian
pounds of output per 1,000 m³ of irrigation water.**

Live page: https://kareem-mahmoud-a.github.io/egypt-crops-water/

## The finding

At 2022 yields and prices:

| crop | EGP per feddan | blue m³ per feddan | EGP per 1,000 m³ |
|---|---|---|---|
| Tomatoes | 111,886 | 2,518 | **44,427** |
| Potatoes | 82,081 | 3,559 | 23,062 |
| Onions | 53,438 | 3,491 | 15,305 |
| Rice | 55,954 | 3,753 | 14,909 |
| Maize | 29,768 | 3,401 | 8,752 |
| Wheat | 16,606 | 2,543 | 6,530 |
| Sugar cane | 37,832 | 6,743 | 5,610 |
| Sugar beet | 16,666 | 3,528 | 4,725 |

Wheat and maize cover 5.6 million of Egypt's 16.6 million cropped feddan and return the
least per cubic metre in the set. Tomatoes return 6.8 times what wheat returns for the
same water. Sugar beet, the crop Egypt expanded to cut sugar imports, is last.

## Where the numbers come from

| source | what it gives | period | licence |
|---|---|---|---|
| CAPMAS, crop area and plant production by governorate (open data) | area and production for 15 crops × 27 governorates | 2010–2023 | CAPMAS open data |
| FAOSTAT, Production: crops and livestock products | independent check of national production | 2023 | CC BY 4.0 |
| FAOSTAT, Prices: producer prices | farm-gate price, EGP per tonne | 1991–2023 | CC BY 4.0 |
| Mekonnen & Hoekstra (2011), HESS 15:1577, Appendix II | green and blue water per tonne, Egypt column | 1996–2005 | cited academic source |
| World Bank, WDI | freshwater withdrawal, agricultural share, water stress | 2022–2025 | CC BY 4.0 |
| geoBoundaries, Egypt ADM1 (OSM/Wambacher) | governorate boundaries | 2017 | ODbL 1.0 |

Nothing is scraped from a site that forbids it, and no figure is typed in by hand:
`build.py` downloads each source, records its URL, size and SHA-256 in
`data/raw/MANIFEST.json`, and computes every number on the page.

## Rebuild

```bash
pip install pandas pyarrow
python3 build.py
```

Three stages in one file:

1. `fetch_all()` — downloads the sources into `data/raw/`.
2. `build_dataset()` — cleans them, computes yield = production / area, revenue per
   feddan = yield × producer price, irrigation water per feddan = yield × blue m³ per
   tonne, and EGP per 1,000 m³ = revenue / blue m³; writes `data/processed/*.csv` and
   `site/data/dashboard.json`.
3. `render()` — fills the embedded HTML template and writes `index.html`
   (a single self-contained file: data and geometry are inlined, no requests).

GitHub Pages serves `index.html` from the `main` branch root.

## Decisions that a reader should be able to check

- **Reference year 2022, not 2023.** CAPMAS output is complete to 2023, but the FAOSTAT
  producer-price series breaks in 2023 for several items: oranges move from 3,915 to
  70,041 EGP per tonne in one year, grapes from 11,892 to 65,244. Both are unit errors,
  not markets. 2022 is the last year where production and a usable price exist for every
  crop compared.
- **Watermelon is excluded from the rankings.** Its 2022 price is 2.6× its 2019–2021
  median, which no plausible market explains. It is shown greyed in the table.
- **Grapes and dates have no blue-water figure.** The source records none for Egypt,
  which cannot be right for irrigated orchards. They are left out of the water
  comparison rather than given an invented number.
- **Nubaria, Helwan and 6th of October are folded into Beheira, Cairo and Giza.** CAPMAS
  reports these three areas separately from the governorates they sit inside; without
  folding them the map would miss 55% of Egypt's grape area.
- **CAPMAS was cross-checked against FAOSTAT.** National production agrees to the tonne
  for 13 of 14 crops; mangoes differ by 20% and the page uses the CAPMAS figure.
- **No profit figure.** Revenue per feddan is gross output value. The Ministry of
  Agriculture's costs-and-net-return bulletin (2022) exists but is a scanned Arabic PDF;
  transcribing costs from it by eye would create numbers nobody can verify, so the page
  says what it does not have instead.

## Limits

- Water footprints are modelled for 1996–2005 and multiplied by 2022 yields; if water
  per tonne fell as yields rose, the blue-water figures here are too high.
- Irrigation water is effectively free to Egyptian farmers, so EGP per 1,000 m³ is a
  productivity measure, not a market return.
- Fruit area is bearing area and vegetables are multi-cropped, so feddan counts are not
  like for like across groups.
- Berseem and other fodder, the largest crop in Egypt by area, is absent: no producer
  price and no water footprint exist for it in these sources. The fifteen crops here
  account for 34.4 of the 61.4 billion m³ Egypt withdraws for agriculture.

## Files

```
build.py                  fetch + clean + render, one file, no manual numbers
index.html                the page (generated, self-contained)
data/dashboard.json       every figure the page draws, as built
data/raw/MANIFEST.json    source URLs, sizes and checksums
data/processed/           CSVs: national series, governorate series, prices, water, metrics
```
