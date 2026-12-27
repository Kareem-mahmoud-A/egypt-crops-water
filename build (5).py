"""
Egypt's crops: what a feddan earns and what it drinks.

One file, three stages, no manual numbers:

    python3 build.py

  fetch_all()      downloads CAPMAS, FAOSTAT, Mekonnen & Hoekstra, geoBoundaries and
                   World Bank series into data/raw/, recording url, size and sha256.
  build_dataset()  cleans them, computes yield, revenue per feddan, irrigation water per
                   feddan and EGP per 1,000 m3, cross-checks CAPMAS against FAOSTAT, and
                   writes data/processed/*.csv plus site/data/dashboard.json.
  render()         fills the embedded template and writes site/index.html.

Sources, years and the reason for each choice are in README.md.
"""
import hashlib, json, os, time, urllib.request, zipfile
import pandas as pd

TEMPLATE = r'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Egypt's crops: what a feddan earns and what it drinks - Kareem Mahmoud</title>
<meta name="description" content="Fifteen Egyptian crops across 27 governorates: what each one earns per feddan and what it takes in irrigation water. Tomatoes return {{RATIO}} times more per cubic metre than wheat.">
<meta name="author" content="Kareem Mahmoud">
<link rel="canonical" href="https://kareem-mahmoud-a.github.io/egypt-crops-water/">
<meta property="og:type" content="article">
<meta property="og:title" content="Egypt's crops: what a feddan earns and what it drinks">
<meta property="og:description" content="Fifteen crops, 27 governorates. Wheat returns {{WHEAT_EGP1000}} EGP per 1,000 m3 of irrigation water; tomatoes return {{TOMATO_EGP1000}}.">
<meta property="og:url" content="https://kareem-mahmoud-a.github.io/egypt-crops-water/">
<meta name="twitter:card" content="summary">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/styles.css">
<style>
  .ag-panel{border:1px solid var(--line);border-radius:var(--r);background:var(--surface);padding:clamp(14px,2.4vw,22px);margin:18px 0 10px}
  .ag-controls{display:flex;flex-wrap:wrap;gap:12px;align-items:flex-end;margin-bottom:16px}
  .ag-field{display:flex;flex-direction:column;gap:5px;min-width:150px}
  .ag-field>span{font-family:var(--mono);font-size:10.5px;letter-spacing:.09em;text-transform:uppercase;color:var(--muted)}
  .ag-field select{
    font:inherit;font-size:14px;color:var(--ink);background:var(--surface-2);
    border:1px solid var(--line);border-radius:9px;padding:9px 11px;min-height:40px
  }
  .ag-field select:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
  .ag-toggle{display:inline-flex;border:1px solid var(--line);border-radius:9px;overflow:hidden;background:var(--surface-2)}
  .ag-toggle button{
    font:inherit;font-size:13px;padding:10px 13px;border:0;background:transparent;color:var(--muted);cursor:pointer;min-height:40px
  }
  .ag-toggle button.on{background:var(--accent-soft);color:var(--accent);font-weight:600}
  .ag-mapwrap{position:relative;display:flex;justify-content:center}
  .ag-mapwrap svg{width:100%;max-width:620px;height:auto;display:block;touch-action:manipulation}
  .ag-mapwrap svg path{stroke:var(--bg);stroke-width:.7;cursor:pointer;transition:opacity .15s ease}
  .ag-mapwrap svg path:hover{opacity:.78}
  .ag-mapwrap svg path.pinned{stroke:var(--ink);stroke-width:1.6}
  .ag-tip{
    position:absolute;pointer-events:none;background:var(--ink);color:var(--bg);border-radius:8px;
    padding:8px 10px;font-size:12.5px;line-height:1.45;max-width:220px;z-index:5;opacity:0;transition:opacity .12s ease
  }
  .ag-tip.show{opacity:1}
  .ag-tip b{display:block;font-size:13px;margin-bottom:2px}
  .ag-legend{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:12px 0 0;font-size:12px;color:var(--muted)}
  .ag-legend .sw{display:inline-flex;align-items:center;gap:6px}
  .ag-legend i{width:22px;height:9px;border-radius:2px;display:inline-block;border:1px solid var(--line)}
  .ag-note{font-size:12.5px;color:var(--muted);margin-top:10px;max-width:52em}
  .ag-pick{font-size:13.5px;color:var(--ink-2);margin-top:8px;min-height:1.5em}
  .ag-pick b{color:var(--ink)}
  .ag-top{list-style:none;margin:14px 0 0;padding:0;display:grid;gap:6px}
  .ag-top li{display:grid;grid-template-columns:1fr auto;gap:10px;font-size:13.5px;color:var(--ink-2);align-items:center}
  .ag-top .val{font-family:var(--mono);font-size:12.5px;color:var(--ink);text-align:right;font-variant-numeric:tabular-nums}
  .ag-top .bar{grid-column:1/-1;height:6px;border-radius:3px;background:var(--surface-2);overflow:hidden}
  .ag-top .bar i{display:block;height:100%;background:var(--accent);border-radius:3px}
  .ag-bars{display:grid;gap:9px;margin:16px 0 6px}
  .ag-row{display:grid;grid-template-columns:150px 1fr 96px;gap:10px;align-items:center;font-size:13.5px}
  .ag-row .lab{color:var(--ink-2);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .ag-row .track{background:var(--surface-2);border-radius:5px;height:20px;display:flex;overflow:hidden}
  .ag-row .track i{display:block;height:100%}
  .ag-row .track i.blue{background:var(--accent)}
  .ag-row .track i.green{background:var(--good);opacity:.55}
  .ag-row .val{font-family:var(--mono);font-size:12.5px;text-align:right;color:var(--ink);font-variant-numeric:tabular-nums}
  .ag-row.na .track{background:repeating-linear-gradient(135deg,var(--surface-2),var(--surface-2) 6px,var(--line-soft) 6px,var(--line-soft) 12px)}
  .ag-key{display:flex;gap:16px;flex-wrap:wrap;font-size:12px;color:var(--muted);margin-top:4px}
  .ag-key i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-2px}
  .ag-tablewrap{margin-top:14px}
  .ag-tablewrap table{font-size:13px;min-width:760px}
  .ag-tablewrap th{cursor:pointer;user-select:none}
  .ag-tablewrap th:hover{color:var(--accent)}
  .ag-tablewrap th[aria-sort]::after{content:" ▾";font-size:9px}
  .ag-tablewrap th[aria-sort="ascending"]::after{content:" ▴";font-size:9px}
  .ag-tablewrap td.n{text-align:right;font-family:var(--mono);font-variant-numeric:tabular-nums}
  .ag-tablewrap tr.flag td{color:var(--muted)}
  @media(max-width:700px){
    .ag-row{grid-template-columns:1fr;gap:4px}
    .ag-row .val{text-align:left}
    .ag-field{flex:1 1 46%;min-width:0}
    .ag-controls{gap:10px}
  }
</style>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>

<header class="site-head">
  <div class="wrap">
    <a class="brand" href="/"><span class="mark">K</span> Kareem Mahmoud</a>
    <nav class="nav" aria-label="Main">
      <a href="/#work">Work</a>
      <a href="/#skills">Skills</a>
      <a href="/#about">About</a>
      <a href="/#contact">Contact</a>
      <a class="ghost-link" href="https://github.com/Kareem-mahmoud-A">GitHub</a>
    </nav>
  </div>
</header>

<main id="main">
<div class="wrap">
  <article class="article">
    <a class="back" href="/#work">&larr; All projects</a>
    <h1>What Egypt's crops earn, and what they drink</h1>
    <p class="deck">Fifteen crops, 27 governorates, one question: which land use turns Egypt's irrigation water into the most money? Every figure comes from CAPMAS crop statistics, FAOSTAT prices and a published water-footprint study, and the page says where each one stops being reliable.</p>

    <div class="meta">
      <div><span class="k">Status</span><span class="v live">Live</span></div>
      <div><span class="k">Category</span><span class="v">Data analysis</span></div>
      <div><span class="k">Year</span><span class="v">2026</span></div>
      <div><span class="k">Data</span><span class="v">CAPMAS, FAOSTAT, World Bank</span></div>
    </div>

    <div class="result">
      <span class="k">Result</span>
      <span class="n">{{RATIO}}&times;</span>
      <p>Tomatoes return {{TOMATO_EGP1000}} EGP per 1,000 m<sup>3</sup> of irrigation water. Wheat, which covers one feddan in five, returns {{WHEAT_EGP1000}}. Sugar beet, the crop Egypt expanded to cut sugar imports, returns {{BEET_EGP1000}} &mdash; the least of the fifteen.</p>
    </div>

    <div class="prose">
      <h2><span class="num">01</span>Where the crops are</h2>
      <p>Egypt farms {{CROPPED_AREA}} million feddan a year on {{CULTIVATED_AREA}} million feddan of land, double-cropped. Almost all of it is irrigated: the World Bank puts agricultural irrigated land at 100% of agricultural land, and water stress at {{WATER_STRESS}}% of available freshwater, which is another way of saying the country uses more than its renewable supply.</p>
      <p>The map below is CAPMAS's own governorate breakdown for the {{REF_YEAR}} season, the year this page uses. Pick a crop and a year and the shading follows the area planted, or the tonnage harvested.</p>
    </div>

    <div class="ag-panel" id="ag-map-panel">
      <div class="ag-controls">
        <label class="ag-field"><span>Crop</span><select id="ag-crop"></select></label>
        <label class="ag-field"><span>Year</span><select id="ag-year"></select></label>
        <div class="ag-toggle" role="group" aria-label="Measure">
          <button type="button" class="on" data-measure="area">Area, feddan</button>
          <button type="button" data-measure="production">Production, tonnes</button>
        </div>
      </div>
      <div class="ag-mapwrap">
        <svg id="ag-map" role="img" aria-label="Egypt map shaded by crop area or production per governorate"></svg>
        <div class="ag-tip" id="ag-tip" aria-hidden="true"></div>
      </div>
      <div class="ag-legend" id="ag-legend"></div>
      <p class="ag-pick" id="ag-pick">Hover a governorate for its figures, or click to pin it.</p>
      <ol class="ag-top" id="ag-top"></ol>
      <p class="ag-note" id="ag-mapnote"></p>
    </div>

    <div class="prose">
      <p>Two data notes belong here rather than at the bottom. CAPMAS reports the Nubaria reclamation area, Helwan and 6th of October separately from the governorates they sit in; they are folded into Beheira, Cairo and Giza so the map adds up to the national total. And the fruit rows are areas <em>in bearing</em>, not newly planted area, so a young orchard does not appear.</p>
      <p>What the map shows is where a crop is grown. It does not show whether that is a good use of the land, which is the next three sections.</p>

      <h2><span class="num">02</span>What a tonne costs in water</h2>
      <p>The water figure is the one that matters in a desert. Mekonnen and Hoekstra's global assessment gives, for each crop and country, how many cubic metres of water a tonne takes: green water from rain, blue water from irrigation. Egypt is almost entirely blue, because almost nothing here grows on rainfall alone.</p>
    </div>

    <div class="ag-panel">
      <div class="ag-key"><span><i style="background:var(--accent)"></i>Blue water: irrigation</span><span>Rain-fed green water is in the tooltip, not the bar</span></div>
      <div class="ag-bars" id="ag-water"></div>
      <p class="ag-note">Cubic metres per tonne of harvested crop. Sorted by irrigation water. Grapes and dates carry no blue-water figure in the source, which cannot be right for irrigated orchards, so they are left out of this comparison instead of being given an invented number.</p>
    </div>

    <div class="prose">
      <p>Per tonne, the sugar crops look cheap: sugar beet {{BEET_BLUE}} m<sup>3</sup> and sugar cane {{CANE_BLUE}} m<sup>3</sup>, against {{WHEAT_BLUE}} for wheat and {{COTTON_BLUE}} for seed cotton. That is an artefact of how much a tonne is: a feddan of cane yields {{CANE_YIELD}} tonnes, a feddan of wheat {{WHEAT_YIELD}}. The honest comparison is per feddan, which is what the next section uses.</p>

      <h2><span class="num">03</span>What a feddan earns</h2>
      <p>Revenue per feddan is yield times the producer price the farmer received. Yields are CAPMAS {{REF_YEAR}} production divided by CAPMAS {{REF_YEAR}} area, computed here rather than copied, and prices are FAOSTAT's Egyptian producer prices for the same year.</p>
    </div>

    <div class="ag-panel">
      <div class="ag-bars" id="ag-revenue"></div>
      <p class="ag-note">Egyptian pounds of output per feddan, {{REF_YEAR}} prices. This is gross output value, not profit: it says nothing about seed, fertiliser, labour, diesel or the cost of pumping.</p>
    </div>

    <div class="prose">
      <p>It is not profit, and that gap is the honest limit of this page. The Ministry of Agriculture does publish a costs-and-net-return bulletin, and its {{REF_YEAR}} edition is linked in the sources below, but it is a scanned Arabic document; reading costs off it by eye and typing them into a spreadsheet is exactly the kind of transcription that produces a wrong number with no way to check it. So the page reports what a feddan produces, not what it leaves.</p>
      <p>Two rows are missing or marked. Watermelon's {{REF_YEAR}} producer price is {{WATERMELON_RATIO}} times its 2019&ndash;2021 median, which no plausible market explains, so it is excluded from the rankings and shown greyed in the table. Mangoes earn well per feddan but are the thirstiest crop here after cotton.</p>

      <h2><span class="num">04</span>Value per drop</h2>
      <p>Divide output value per feddan by the irrigation water that feddan used, and the two halves of the question meet: how much money Egypt's water makes, crop by crop.</p>
    </div>

    <div class="ag-panel">
      <div class="ag-bars" id="ag-value"></div>
      <p class="ag-note">Egyptian pounds of output per 1,000 m<sup>3</sup> of irrigation water, {{REF_YEAR}}. Hover a bar for the three inputs behind it: yield, price and cubic metres per tonne.</p>
    </div>

    <div class="prose">
      <h2><span class="num">05</span>What this means</h2>
      <p><strong>The land and the water go to the crops that earn least per drop.</strong> Wheat, maize and rice hold {{CEREAL_AREA}} million feddan, {{CEREAL_SHARE}}% of Egypt's cropped land, and take {{CEREAL_WATER}} billion m<sup>3</sup> of irrigation water &mdash; a third of the {{AG_WITHDRAWAL}} billion m<sup>3</sup> the country withdraws for agriculture. They return {{CEREAL_MIN}}&ndash;{{CEREAL_MAX}} EGP per 1,000 m<sup>3</sup>.</p>
      <p><strong>The vegetables in this set use a seventh of the land and return several times more.</strong> Potatoes, tomatoes, onions and strawberries cover {{VEG_AREA}} million feddan, {{VEG_SHARE}}% of cropped land, and return {{VEG_MIN}}&ndash;{{VEG_MAX}} EGP per 1,000 m<sup>3</sup>.</p>
      <p><strong>The arithmetic of a swap, stated plainly.</strong> Move a tenth of the wheat area &mdash; {{WHEAT_TENTH}} feddan &mdash; to potatoes, and at {{REF_YEAR}} yields and prices that land's output goes from {{WHEAT_TENTH_VALUE}} to {{POTATO_TENTH_VALUE}} billion EGP a year. It also needs {{SWAP_WATER_EXTRA}} million m<sup>3</sup> more water, {{SWAP_WATER_PCT}}% more, because a potato feddan drinks more than a wheat feddan even though each tonne costs far less. Value per drop and value per feddan are different questions, and Egypt is short of water, land and hard currency at the same time.</p>
      <p><strong>What this is not.</strong> It is not an argument for ploughing up wheat. Wheat is bought by the state at a set price, it is the country's bread, and Egypt imports about half of what it eats; a rotation, a market and a cold chain are what limit a shift to vegetables, not agronomy. The finding is narrower and still useful: the water budget follows land, and land follows a crop that returns {{WHEAT_EGP1000}} EGP per 1,000 m<sup>3</sup> while a crop returning {{TOMATO_EGP1000}} sits on a seventh of the area.</p>
      <p>The one number a reader can act on tomorrow is the last chart: if you farm in the Delta and your constraint is the pump, not the land, the ranking says which crops your water is worth most in. If your constraint is land, the ranking flips, and the table below has both columns.</p>

      <h2><span class="num">06</span>Method and limits</h2>
      <h3>How the numbers are made</h3>
      <ul>
        <li>Area and production come from CAPMAS, the central statistics agency, as published open data for 2010&ndash;2023. Yields are computed here as production divided by area, never copied.</li>
        <li>National totals were compared with FAOSTAT's production series for the same year. They agree to the tonne for thirteen of fourteen crops, which shows the pipeline read CAPMAS correctly rather than that both are right: FAOSTAT's Egypt figures come from the same national reporting. Mangoes differ by {{MANGO_GAP}}%, and the page uses the CAPMAS figure.</li>
        <li>Prices are FAOSTAT producer prices in Egyptian pounds per tonne. {{REF_YEAR}} is the reference year because 2023 prices in the same series break: oranges jump from {{ORANGE_2022}} to {{ORANGE_2023}} EGP a tonne in one year, an {{ORANGE_JUMP}}-fold move that cannot be a market price.</li>
        <li>Water footprints are Mekonnen and Hoekstra (2011), Egypt column, in cubic metres per tonne, modelled for 1996&ndash;2005. They are the best public per-country figures that exist and they are two decades old; the page multiplies them by {{REF_YEAR}} yields, which assumes water per tonne did not fall as yields rose. If it did, the true blue-water numbers are lower than shown.</li>
        <li>Blue-water totals for the fifteen crops come to {{CROPS_WATER}} billion m<sup>3</sup>, against {{AG_WITHDRAWAL}} billion m<sup>3</sup> of agricultural withdrawal reported to the World Bank for {{AG_YEAR}}. The gap is mostly berseem and other fodder, the largest crop in Egypt by area, which has no producer price and no water footprint in these sources and so is not in the comparison at all.</li>
      </ul>
      <h3>What this cannot say</h3>
      <ul>
        <li>It cannot say what a crop profits. Costs, rents and subsidies are not in any machine-readable public source found for this page.</li>
        <li>It cannot price water. Egypt's irrigation water is effectively free to the farmer, so the per-cubic-metre figures are a productivity measure, not a market return.</li>
        <li>It cannot compare crops on equal land. Fruit area is measured in bearing area and vegetables are multi-cropped within a year, so feddan counts across groups are not like for like.</li>
        <li>It cannot forecast. Every number is a season that has already happened.</li>
      </ul>
    </div>

    <div class="tablewrap ag-tablewrap">
      <table id="ag-table">
        <caption class="sr">All fifteen crops, {{REF_YEAR}}: area, yield, price, output value and irrigation water</caption>
        <thead><tr>
          <th data-sort="crop">Crop</th>
          <th class="n" data-sort="area">Area, feddan</th>
          <th class="n" data-sort="yield">Yield, t/feddan</th>
          <th class="n" data-sort="price">Price, EGP/t</th>
          <th class="n" data-sort="revenue">Output, EGP/feddan</th>
          <th class="n" data-sort="blue">Blue m<sup>3</sup>/t</th>
          <th class="n" data-sort="bluefed">Blue m<sup>3</sup>/feddan</th>
          <th class="n" data-sort="per1000">EGP per 1,000 m<sup>3</sup></th>
        </tr></thead>
        <tbody>{{TABLE_ROWS}}</tbody>
      </table>
    </div>
    <p class="ag-note">Greyed rows are excluded from the rankings: watermelon for its price, grapes and dates because the water source carries no blue-water figure for Egypt.</p>

    <div class="prose">
      <h3>Sources</h3>
    </div>
    <div class="tablewrap">
      <table>
        <thead><tr><th>Source</th><th>What it provides</th><th>Year</th><th>Licence</th></tr></thead>
        <tbody>{{SOURCE_ROWS}}</tbody>
      </table>
    </div>
    <p class="ag-note">Code and data: <a href="https://github.com/Kareem-mahmoud-A/egypt-crops-water">github.com/Kareem-mahmoud-A/egypt-crops-water</a>. The pipeline downloads each source, records its checksum, and rebuilds this page; nothing here is typed in by hand.</p>
    <p class="ag-note">This page is a static file. No request leaves your browser and nothing is queried live.</p>
  </article>
</div>
</main>

<footer class="site-foot">
  <div class="wrap">
    <p>Kareem Mahmoud &middot; Cairo, Egypt &middot; <a href="mailto:kareemalzouhary@gmail.com">kareemalzouhary@gmail.com</a></p>
  </div>
</footer>

<script id="ag-data" type="application/json">{{DATA_JSON}}</script>
<script id="ag-geo" type="application/json">{{GEO_JSON}}</script>
<script>
(function(){
  "use strict";
  var DATA = JSON.parse(document.getElementById('ag-data').textContent);
  var GEO  = JSON.parse(document.getElementById('ag-geo').textContent);
  var fmt  = function(n){ return n == null ? "&ndash;" : Math.round(n).toLocaleString('en-GB'); };
  var one  = function(n){ return n == null ? "&ndash;" : (Math.round(n*10)/10).toLocaleString('en-GB'); };
  var M = {}; DATA.metrics.forEach(function(r){ M[r.crop] = r; });

  function cssVar(name){
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }
  function hexToRgb(h){
    h = h.replace('#',''); if (h.length === 3) h = h.split('').map(function(c){return c+c;}).join('');
    return [parseInt(h.slice(0,2),16), parseInt(h.slice(2,4),16), parseInt(h.slice(4,6),16)];
  }
  function mix(a,b,t){
    var A = hexToRgb(a), B = hexToRgb(b);
    return 'rgb(' + A.map(function(v,i){ return Math.round(v + (B[i]-v)*t); }).join(',') + ')';
  }

  /* ---------- map ---------- */
  var mapEl = document.getElementById('ag-map'), tip = document.getElementById('ag-tip');
  var cropSel = document.getElementById('ag-crop'), yearSel = document.getElementById('ag-year');
  var legend = document.getElementById('ag-legend'), topList = document.getElementById('ag-top');
  var noteEl = document.getElementById('ag-mapnote'), pickEl = document.getElementById('ag-pick');
  var measure = 'area', pinned = null;

  var bbox = [Infinity, Infinity, -Infinity, -Infinity];
  GEO.features.forEach(function(f){
    var polys = f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.coordinates;
    polys.forEach(function(p){ p.forEach(function(ring){ ring.forEach(function(pt){
      if (pt[0] < bbox[0]) bbox[0] = pt[0];
      if (pt[1] < bbox[1]) bbox[1] = pt[1];
      if (pt[0] > bbox[2]) bbox[2] = pt[0];
      if (pt[1] > bbox[3]) bbox[3] = pt[1];
    }); }); });
  });
  var W = 760, pad = 8;
  var lonSpan = bbox[2]-bbox[0], latSpan = bbox[3]-bbox[1];
  var scale = (W - pad*2) / lonSpan;
  var H = Math.round(latSpan*scale + pad*2);
  mapEl.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
  function px(lon){ return pad + (lon - bbox[0]) * scale; }
  function py(lat){ return pad + (bbox[3] - lat) * scale; }
  function ringPath(ring){
    return ring.map(function(pt,i){ return (i ? 'L' : 'M') + px(pt[0]).toFixed(1) + ' ' + py(pt[1]).toFixed(1); }).join('') + 'Z';
  }
  var shapes = {};
  GEO.features.forEach(function(f){
    var polys = f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.coordinates;
    var d = polys.map(function(p){ return p.map(ringPath).join(''); }).join('');
    var path = document.createElementNS('http://www.w3.org/2000/svg','path');
    path.setAttribute('d', d);
    path.setAttribute('tabindex','0');
    path.dataset.gov = f.properties.name;
    var t = document.createElementNS('http://www.w3.org/2000/svg','title');
    t.textContent = f.properties.name;
    path.appendChild(t);
    mapEl.appendChild(path);
    shapes[f.properties.name] = path;
  });

  DATA.meta.crops.forEach(function(c){
    var o = document.createElement('option'); o.value = c; o.textContent = c; cropSel.appendChild(o);
  });
  var years = Object.keys(DATA.governorates[DATA.meta.crops[0]]).map(Number).sort(function(a,b){ return a-b; });
  years.forEach(function(y){ var o = document.createElement('option'); o.value = y; o.textContent = y; yearSel.appendChild(o); });
  cropSel.value = 'Wheat';
  yearSel.value = String(DATA.meta.ref_year);

  function valFor(gov){
    var crop = cropSel.value, year = yearSel.value;
    var row = (DATA.governorates[crop] || {})[year];
    if (!row || !row[gov]) return null;
    return measure === 'area' ? row[gov][0] : row[gov][1];
  }

  function renderMap(){
    var crop = cropSel.value, year = yearSel.value;
    var vals = DATA.meta.governorates.map(valFor).filter(function(v){ return v != null; });
    var max = vals.length ? Math.max.apply(null, vals) : 1;
    var base = cssVar('--surface-2') || '#f4f2ee';
    var accent = cssVar('--accent') || '#a25f0a';
    var sum = vals.reduce(function(a,b){ return a+b; }, 0);
    DATA.meta.governorates.forEach(function(g){
      var v = valFor(g), path = shapes[g];
      if (!path) return;
      if (v == null) { path.setAttribute('fill', base); path.setAttribute('opacity','.5'); }
      else {
        var t = Math.pow(v/max, 0.6);
        path.setAttribute('fill', mix(base, accent, 0.08 + t*0.92));
        path.setAttribute('opacity','1');
      }
      path.classList.toggle('pinned', pinned === g);
    });
    var steps = [0,0.25,0.5,0.75,1];
    legend.innerHTML = '<span>' + (measure === 'area' ? 'Feddan' : 'Tonnes') + '</span>' + steps.map(function(s){
      return '<span class="sw"><i style="background:' + mix(base, accent, 0.08 + Math.pow(s,0.6)*0.92) + '"></i>' + fmt(max*s) + '</span>';
    }).join('');

    var ranked = DATA.meta.governorates.map(function(g){ return {g:g, v:valFor(g)}; })
      .filter(function(r){ return r.v != null; }).sort(function(a,b){ return b.v - a.v; }).slice(0,5);
    topList.innerHTML = ranked.map(function(r){
      var share = sum ? (100*r.v/sum) : 0;
      return '<li><span>' + r.g + '</span><span class="val">' + fmt(r.v) + ' &middot; ' + share.toFixed(1) + '%</span>' +
             '<span class="bar"><i style="width:' + (100*r.v/ranked[0].v) + '%"></i></span></li>';
    }).join('');
    var total = DATA.national[crop] && DATA.national[crop][year];
    noteEl.innerHTML = 'National total for ' + crop + ', ' + year + ': ' +
      (total ? fmt(total[0]) + ' feddan and ' + fmt(total[1]) + ' tonnes.' : 'not reported.') +
      ' Shading follows the governorate maximum; the five largest are listed above.';
    if (pinned) showPick(pinned); else pickEl.innerHTML = 'Hover a governorate for its figures, or click to pin it.';
  }

  function showPick(g){
    var crop = cropSel.value, year = yearSel.value;
    var row = (DATA.governorates[crop] || {})[year] || {};
    var v = row[g];
    if (!v) { pickEl.innerHTML = '<b>' + g + '</b> &mdash; no figure reported for ' + crop + ' in ' + year + '.'; return; }
    var y = v[0] ? v[1]/v[0] : null;
    pickEl.innerHTML = '<b>' + g + '</b> &mdash; ' + crop + ', ' + year + ': ' + fmt(v[0]) + ' feddan, ' +
      fmt(v[1]) + ' tonnes' + (y ? ', ' + one(y) + ' t per feddan' : '') + '.';
  }

  mapEl.addEventListener('pointerover', function(e){
    var p = e.target.closest('path'); if (!p) return;
    var g = p.dataset.gov, v = valFor(g);
    tip.innerHTML = '<b>' + g + '</b>' + (v == null ? 'no figure for this crop' : fmt(v) + (measure === 'area' ? ' feddan' : ' tonnes'));
    tip.classList.add('show');
    var box = mapEl.getBoundingClientRect(), px0 = e.clientX - box.left, py0 = e.clientY - box.top;
    tip.style.left = Math.min(px0 + 12, box.width - 200) + 'px';
    tip.style.top = Math.max(py0 - 10, 0) + 'px';
  });
  mapEl.addEventListener('pointermove', function(e){
    var box = mapEl.getBoundingClientRect();
    tip.style.left = Math.min(e.clientX - box.left + 12, box.width - 200) + 'px';
    tip.style.top = Math.max(e.clientY - box.top - 10, 0) + 'px';
  });
  mapEl.addEventListener('pointerout', function(e){
    if (e.target.tagName === 'path') tip.classList.remove('show');
  });
  mapEl.addEventListener('click', function(e){
    var p = e.target.closest('path'); if (!p) return;
    pinned = (pinned === p.dataset.gov) ? null : p.dataset.gov;
    renderMap();
  });
  cropSel.addEventListener('change', renderMap);
  yearSel.addEventListener('change', renderMap);
  document.querySelectorAll('.ag-toggle button').forEach(function(b){
    b.addEventListener('click', function(){
      document.querySelectorAll('.ag-toggle button').forEach(function(x){ x.classList.remove('on'); });
      b.classList.add('on'); measure = b.dataset.measure; renderMap();
    });
  });

  /* ---------- bar charts ---------- */
  function barChart(el, rows, opts){
    var max = Math.max.apply(null, rows.map(function(r){ return r.value || 0; }));
    el.innerHTML = rows.map(function(r){
      var w = max ? (r.value || 0)/max*100 : 0;
      var parts = (r.parts || [{cls:'blue', w:100}]);
      var segs = parts.map(function(p){ return '<i class="' + p.cls + '" style="width:' + (w*p.w/100) + '%"></i>'; }).join('');
      return '<div class="ag-row' + (r.value == null ? ' na' : '') + '"' + (r.title ? ' title="' + r.title + '"' : '') + '>' +
        '<span class="lab">' + r.label + '</span>' +
        '<span class="track">' + segs + '</span>' +
        '<span class="val">' + (r.value == null ? '&ndash;' : fmt(r.value)) + '</span>' +
      '</div>';
    }).join('');
  }

  var water = DATA.meta.crops.map(function(c){
    var m = M[c], blue = m.blue_m3_per_t, green = m.green_m3_per_t;
    return { label: c, value: (blue == null ? null : blue),
             parts: [{cls:'blue', w:100}],
             title: blue == null ? 'No blue-water figure for Egypt in the source' : 'Irrigation ' + fmt(blue) + ' m3/t; rain-fed green water adds ' + fmt(green) + ' m3/t' };
  }).sort(function(a,b){ return (b.value||0) - (a.value||0); });
  barChart(document.getElementById('ag-water'), water);

  var rev = DATA.meta.crops.map(function(c){
    var m = M[c];
    return { label: c, value: m.price_ok === false ? null : m.revenue_egp_per_feddan,
             title: 'Yield ' + one(m.yield_t_per_feddan) + ' t/feddan at ' + fmt(m.price_egp_per_t) + ' EGP/t' + (m.price_ok === false ? ' (price flagged)' : '') };
  }).sort(function(a,b){ return (b.value||0) - (a.value||0); });
  barChart(document.getElementById('ag-revenue'), rev);

  var per = DATA.meta.crops.map(function(c){
    var m = M[c];
    return { label: c, value: m.price_ok === false ? null : m.egp_per_1000m3_blue,
             title: 'Yield ' + one(m.yield_t_per_feddan) + ' t, price ' + fmt(m.price_egp_per_t) + ' EGP/t, blue ' + fmt(m.blue_m3_per_t) + ' m3/t' };
  }).sort(function(a,b){ return (b.value||0) - (a.value||0); });
  barChart(document.getElementById('ag-value'), per);

  /* ---------- sortable table ---------- */
  var tbody = document.querySelector('#ag-table tbody');
  var headers = document.querySelectorAll('#ag-table th[data-sort]');
  var dir = {};
  headers.forEach(function(th){
    th.addEventListener('click', function(){
      var key = th.dataset.sort;
      headers.forEach(function(h){ h.removeAttribute('aria-sort'); });
      dir[key] = !dir[key];
      th.setAttribute('aria-sort', dir[key] ? 'ascending' : 'descending');
      sortTable(key, dir[key]);
    });
  });
  function sortTable(key, asc){
    var rows = Array.prototype.slice.call(tbody.querySelectorAll('tr'));
    rows.sort(function(a,b){
      var va = a.dataset[key], vb = b.dataset[key];
      var na = parseFloat(va), nb = parseFloat(vb);
      var cmp = (isNaN(na) || isNaN(nb)) ? String(va).localeCompare(String(vb)) : na - nb;
      return asc ? cmp : -cmp;
    });
    rows.forEach(function(r){ tbody.appendChild(r); });
  }

  renderMap();
})();
</script>
</body>
</html>
'''

# ------------------------------------------------------------ stage 1: fetch

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(ROOT, "data", "raw")

SOURCES = {
    # CAPMAS (Central Agency for Public Mobilization and Statistics) crop area and
    # production by governorate, 2010-2023, published as open data and mirrored as
    # parquet by Electric Sheep Africa on Hugging Face.
    "capmas_crop.parquet": (
        "https://huggingface.co/datasets/electricsheepafrica/africa-egypt-capmas-crop-area-and-plant-production-29daf069"
        "/resolve/main/data/train-00000-of-00001.parquet",
        "CAPMAS Egypt, Crop Area and Plant Production by governorate (2010-2023)",
        "CAPMAS open data; mirror licence: see dataset card",
    ),
    # FAOSTAT bulk downloads (Africa slice), production and producer prices.
    "faostat_prod_africa.zip": (
        "https://bulks-faostat.fao.org/production/Production_Crops_Livestock_E_Africa.zip",
        "FAOSTAT Production, Crops and livestock products, Africa",
        "CC BY 4.0",
    ),
    "faostat_prices_africa.zip": (
        "https://bulks-faostat.fao.org/production/Prices_E_Africa.zip",
        "FAOSTAT Prices, producer prices, Africa",
        "CC BY 4.0",
    ),
    # Mekonnen & Hoekstra (2011) water footprint per tonne, per country, green and blue.
    "mh_waterfootprint.csv": (
        "https://raw.githubusercontent.com/JGCRI/gcam-core/master/input/gcamdata/inst/extdata/aglu/Mekonnen_Hoekstra_Rep47_A2.csv",
        "Mekonnen & Hoekstra 2011, Report 47 Appendix II: water footprint per ton of crop, m3/ton, 1996-2005",
        "see HESS 15:1577 (2011); data redistributed with GCAM",
    ),
    # Governorate boundaries.
    "egy_adm1.geojson": (
        "https://www.geoboundaries.org/data/snapshots/1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc"
        "/gbOpen/EGY/ADM1/geoBoundaries-EGY-ADM1.geojson",
        "geoBoundaries ADM1, Egypt (27 governorates), OSM/Wambacher 2017",
        "ODbL 1.0",
    ),
}

WB_INDICATORS = {
    "ER.H2O.FWTL.K3": "Annual freshwater withdrawals, total (billion cubic metres)",
    "ER.H2O.FWAG.ZS": "Annual freshwater withdrawals, agriculture (% of total)",
    "ER.H2O.FWST.ZS": "Level of water stress (% of available freshwater)",
    "AG.LND.IRIG.AG.ZS": "Agricultural irrigated land (% of agricultural land)",
    "NV.AGR.TOTL.ZS": "Agriculture, value added (% of GDP)",
    "SL.AGR.EMPL.ZS": "Employment in agriculture (% of total employment)",
    "AG.YLD.CREL.KG": "Cereal yield (kg per hectare)",
}


def fetch(url, dest, timeout=180):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (data pipeline; kareem-mahmoud-a.github.io)"})
    with urllib.request.urlopen(req, timeout=timeout) as r, open(dest, "wb") as f:
        f.write(r.read())
    return dest


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_all():
    os.makedirs(RAW, exist_ok=True)
    manifest = {}
    mpath = os.path.join(RAW, "MANIFEST.json")
    if os.path.exists(mpath):
        manifest = json.load(open(mpath))

    for name, (url, title, licence) in SOURCES.items():
        dest = os.path.join(RAW, name)
        if not os.path.exists(dest) or os.path.getsize(dest) == 0:
            print("fetch", name)
            fetch(url, dest)
        manifest[name] = {
            "url": url, "title": title, "licence": licence,
            "bytes": os.path.getsize(dest), "sha256": sha256(dest),
            "retrieved": time.strftime("%Y-%m-%d"),
        }

    # unpack the FAOSTAT zips we need
    for z in ("faostat_prod_africa.zip", "faostat_prices_africa.zip"):
        out = os.path.join(RAW, "ex")
        os.makedirs(out, exist_ok=True)
        with zipfile.ZipFile(os.path.join(RAW, z)) as zf:
            for member in zf.namelist():
                if member.endswith(".csv"):
                    target = os.path.join(out, os.path.basename(member))
                    if not os.path.exists(target):
                        zf.extract(member, out)
                        os.replace(os.path.join(out, member), target)

    # World Bank context series for Egypt
    wb = {}
    for code in WB_INDICATORS:
        url = (f"https://api.worldbank.org/v2/country/EGY/indicator/{code}"
               f"?format=json&per_page=200&date=1990:2025")
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                payload = json.load(r)
            rows = [{"year": int(d["date"]), "value": d["value"]}
                    for d in payload[1] if d["value"] is not None]
            wb[code] = {"name": WB_INDICATORS[code], "url": url, "series": sorted(rows, key=lambda x: x["year"])}
            print("wb", code, len(rows))
        except Exception as exc:  # a missing series must not kill the build
            print("wb failed", code, exc)
            wb[code] = {"name": WB_INDICATORS[code], "url": url, "series": [], "error": str(exc)}
    json.dump(wb, open(os.path.join(RAW, "worldbank_egy.json"), "w"), indent=1)

    manifest["worldbank_egy.json"] = {"url": "https://api.worldbank.org/v2/country/EGY/indicator/<code>",
                                      "title": "World Bank WDI, Egypt", "licence": "CC BY 4.0",
                                      "retrieved": time.strftime("%Y-%m-%d")}
    json.dump(manifest, open(mpath, "w"), indent=1)
    print("done", len(manifest), "sources")



# ------------------------------------------------------------ stage 2: dataset

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW, PROC, SITE = (os.path.join(ROOT, p) for p in ("data/raw", "data/processed", "data"))
for d in (PROC, SITE):
    os.makedirs(d, exist_ok=True)

REF_YEAR = 2022      # year used for the value and water comparison (see README)
MAP_LATEST = 2023    # last year present in the CAPMAS extract

# CAPMAS indicator ids: area in feddan, production in tonnes
CROPS = {
    "Wheat":                dict(area=["4032"], prod=["3880"], price="Wheat", fw="Wheat", group="Cereals"),
    "Rice (paddy)":         dict(area=["3973"], prod=["3814"], price="Rice", fw="Rice, paddy", group="Cereals"),
    "Maize":                dict(area=["4008", "4010"], prod=["3856", "3857"], price="Maize (corn)", fw="Maize", group="Cereals"),
    "Cotton (seed cotton)": dict(area=["4081"], prod=["4064"], price="Seed cotton, unginned", fw="Seed cotton", group="Fibre"),
    "Sugar cane":           dict(area=["4050"], prod=["3932"], price="Sugar cane", fw="Sugar cane", group="Sugar"),
    "Sugar beet":           dict(area=["4046"], prod=["3904"], price="Sugar beet", fw="Sugar beet", group="Sugar"),
    "Potatoes":             dict(area=["3994"], prod=["3835"], price="Potatoes", fw="Potatoes", group="Vegetables"),
    "Tomatoes":             dict(area=["4018"], prod=["3866"], price="Tomatoes", fw="Tomatoes", group="Vegetables"),
    "Onions (dry)":         dict(area=["3987"], prod=["3828"], price="Onions and shallots, dry (excluding dehydrated)", fw="Onions, dry", group="Vegetables"),
    "Watermelon":           dict(area=["3995"], prod=["3836"], price="Watermelons", fw="Watermelons", group="Vegetables"),
    "Strawberries":         dict(area=["4076"], prod=["4057"], price="Strawberries", fw="Strawberries", group="Vegetables"),
    "Oranges":              dict(area=["3938"], prod=["3818"], price="Oranges", fw="Oranges", group="Fruit"),
    "Grapes":               dict(area=["3953"], prod=["3869"], price="Grapes", fw="Grapes", group="Fruit"),
    "Mangoes":              dict(area=["3960"], prod=["3893"], price="Mangoes, guavas and mangosteens", fw="Mangoes, mangosteens, guavas", group="Fruit"),
    "Dates":                dict(area=["3935"], prod=["3933"], price="Dates", fw="Dates", group="Fruit"),
}

# CAPMAS governorate label -> geoBoundaries shapeName
GOV_MAP = {
    "Alexandria": "Alexandria", "Aswan": "Aswan", "Asyout": "Asyut", "Behera": "Beheira",
    "Beni Suef": "Beni Suef", "Cairo": "Cairo", "Dakahlia": "Dakahlia", "Demietta": "Damietta",
    "ELWadi ELGidid": "New Valley", "Fayoum": "Faiyum", "Gharbia": "Gharbiyya", "Giza": "Giza",
    "Ismailia": "Ismailia", "Kafr EL sheikh": "Kafr el-Sheikh", "Kalyoubia": "Qalyubia", "Luxor": "Luxor",
    "Matrouh": "Matrouh", "Menia": "Minya", "Menoufia": "Monufia", "North Sinai": "North Sinai",
    "Port-Said": "Port Said", "Qena": "Qena", "Red Sea": "Red Sea", "Sharkia": "Al Sharqia",
    "South Sinai": "South Sinai", "Suez": "Suez", "Suhag": "Sohag",
}
# Reporting units that are not governorates. CAPMAS publishes them separately;
# the farmland is administered inside the parent governorate, so it is folded in.
FOLD = {"Noubaria": "Behera", "Helwan": "Cairo", "Sixth of October": "Giza"}  # to CAPMAS labels

GEO_NAME = {  # our short name -> geoBoundaries shapeName
    "Alexandria": "Alexandria Governorate", "Aswan": "Aswan Governorate", "Asyut": "Asyut Governorate",
    "Beheira": "Beheira Governorate", "Beni Suef": "Beni Suef Governorate", "Cairo": "Cairo Governorate",
    "Dakahlia": "Dakahlia Governorate", "Damietta": "Damietta Governorate", "New Valley": "New Valley Governorate",
    "Faiyum": "Faiyum Governorate", "Gharbiyya": "Gharbiyya Governorate", "Giza": "Giza Governorate",
    "Ismailia": "Ismailia Governorate", "Kafr el-Sheikh": "Kafr el-Sheikh Governorate",
    "Qalyubia": "Qalyubia Governorate", "Luxor": "Luxor Governate", "Matrouh": "Matrouh Governorate",
    "Minya": "Minya Governate", "Monufia": "Monufia Governorate", "North Sinai": "North Sinai Governorate",
    "Port Said": "Port Said Governorate", "Qena": "Qena Governorate", "Red Sea": "Red Sea Governorate",
    "Al Sharqia": "Al Sharqia Governorate", "South Sinai": "South Sinai Governorate",
    "Suez": "Suez Governorate", "Sohag": "Sohag Governorate",
}

# FAOSTAT production item names, used only for the cross-check
FAO_CHECK = {
    "Wheat": "Wheat", "Rice (paddy)": "Rice", "Maize": "Maize (corn)", "Sugar cane": "Sugar cane",
    "Sugar beet": "Sugar beet", "Potatoes": "Potatoes", "Tomatoes": "Tomatoes",
    "Onions (dry)": "Onions and shallots, dry (excluding dehydrated)", "Watermelon": "Watermelons",
    "Strawberries": "Strawberries", "Oranges": "Oranges", "Grapes": "Grapes",
    "Mangoes": "Mangoes, guavas and mangosteens", "Dates": "Dates",
}


def capmas_long(df):
    out = []
    for crop, spec in CROPS.items():
        area = pd.concat([df[df.iid == i][["year", "filter_en", "value"]] for i in spec["area"]])
        prod = pd.concat([df[df.iid == i][["year", "filter_en", "value"]] for i in spec["prod"]])
        area = area.assign(value=pd.to_numeric(area.value, errors="coerce")).groupby(["year", "filter_en"], as_index=False).value.sum()
        prod = prod.assign(value=pd.to_numeric(prod.value, errors="coerce")).groupby(["year", "filter_en"], as_index=False).value.sum()
        m = area.merge(prod, on=["year", "filter_en"], how="outer", suffixes=("_area", "_prod"))
        m["crop"] = crop
        out.append(m)
    return pd.concat(out, ignore_index=True)


def json_clean(o):
    """NaN and Infinity are not JSON: turn them into null so the page can parse the file."""
    if isinstance(o, float) and (o != o or o in (float("inf"), float("-inf"))):
        return None
    if isinstance(o, dict):
        return {k: json_clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [json_clean(v) for v in o]
    return o


def build_dataset():
    df = pd.read_parquet(os.path.join(RAW, "capmas_crop.parquet"))
    df["iid"] = df.indicator_id.astype(str)
    long = capmas_long(df)

    # land context: cropped area (double-cropped) and cultivated area, CAPMAS national rows
    land = {}
    for key, iid in (("cropped_area", "3967"), ("cultivated_area", "3968")):
        s = df[(df.iid == iid) & (df.filter_en == "Total")].set_index("year").value
        land[key] = {int(y): round(float(v)) for y, v in s.items() if pd.notna(v)}

    # fold the three non-governorate reporting areas into their parent governorate
    long["unit"] = long.filter_en.replace(FOLD).replace({"Total": "Total"})
    long["is_total"] = long.filter_en.eq("Total")

    gov = long[~long.is_total & long.unit.isin(GOV_MAP)].copy()
    gov["governorate"] = gov.unit.map(GOV_MAP)
    gov = gov.groupby(["crop", "year", "governorate"], as_index=False)[["value_area", "value_prod"]].sum()
    gov = gov.rename(columns={"value_area": "area_feddan", "value_prod": "production_t"})
    gov["yield_t_per_feddan"] = gov.production_t / gov.area_feddan
    gov.to_csv(os.path.join(PROC, "crops_by_governorate.csv"), index=False)

    nat = long[long.is_total].rename(columns={"value_area": "area_feddan", "value_prod": "production_t"})
    nat = nat[["crop", "year", "area_feddan", "production_t"]]
    nat["yield_t_per_feddan"] = nat.production_t / nat.area_feddan
    nat.to_csv(os.path.join(PROC, "crops_national.csv"), index=False)

    # coverage check: the 27 governorates against the CAPMAS national total
    cov = (gov.groupby(["crop", "year"])[["area_feddan", "production_t"]].sum()
             .join(nat.set_index(["crop", "year"])[["area_feddan", "production_t"]], rsuffix="_nat"))
    cov["area_coverage"] = cov.area_feddan / cov.area_feddan_nat
    cov.to_csv(os.path.join(PROC, "coverage.csv"))
    worst = cov.area_coverage.min()
    print("coverage after folding: min", round(float(worst), 4), "at",
          cov.area_coverage.idxmin(), "| mean", round(float(cov.area_coverage.mean()), 4))

    # ---- prices
    p = pd.read_csv(os.path.join(RAW, "ex", "Prices_E_Africa.csv"), low_memory=False)
    eg = p[(p.Area == "Egypt") & (p.Element == "Producer Price (LCU/tonne)") & (p["Months Code"] == 7021)].copy()
    years = [c for c in eg.columns if c.startswith("Y") and not c.endswith("F")]
    eg = eg[["Item", "Unit"] + years].drop_duplicates(subset=["Item"])
    prices = (eg.melt(id_vars=["Item", "Unit"], value_vars=years, var_name="y", value_name="price_egp_per_t")
                .assign(year=lambda d: d.y.str[1:].astype(int))
                .drop(columns="y"))
    prices["price_egp_per_t"] = pd.to_numeric(prices.price_egp_per_t, errors="coerce")
    prices = prices.dropna(subset=["price_egp_per_t"])
    prices.to_csv(os.path.join(PROC, "producer_prices_egypt.csv"), index=False)

    # price plausibility: reference-year price against the 2019-2021 median
    price_flag = {}
    for crop, spec in CROPS.items():
        s = prices[prices.Item == spec["price"]].set_index("year").price_egp_per_t
        base = s.reindex([2019, 2020, 2021]).dropna()
        ref = s.get(REF_YEAR)
        ratio = float(ref / base.median()) if len(base) and ref is not None else None
        price_flag[crop] = {"price_2022": None if ref is None else float(ref),
                            "median_2019_2021": None if not len(base) else float(base.median()),
                            "ratio": None if ratio is None else round(ratio, 2),
                            "ok": None if ratio is None else bool(ratio <= 2.0)}
    # 2023 prices, kept only to show why the reference year is not 2023
    p23 = {c: (float(prices[(prices.Item == s["price"]) & (prices.year == 2023)].price_egp_per_t.iloc[0])
               if len(prices[(prices.Item == s["price"]) & (prices.year == 2023)]) else None)
           for c, s in CROPS.items()}

    # ---- water footprint (Mekonnen & Hoekstra 2011, Egypt column, 1996-2005)
    mh = pd.read_csv(os.path.join(RAW, "mh_waterfootprint.csv"), comment="#")
    w = (mh[mh.water_type.isin(["Green", "Blue"])][["FAO_crop_item", "water_type", "egy"]]
         .pivot_table(index="FAO_crop_item", columns="water_type", values="egy").reset_index())
    w.columns.name = None
    w = w.rename(columns={"Green": "green_m3_per_t", "Blue": "blue_m3_per_t"})
    w.to_csv(os.path.join(PROC, "water_footprint_egypt.csv"), index=False)
    wf = w.set_index("FAO_crop_item")

    # ---- FAOSTAT cross-check of the national production figures
    fp = pd.read_csv(os.path.join(RAW, "ex", "Production_Crops_Livestock_E_Africa.csv"), low_memory=False)
    fe = fp[(fp.Area == "Egypt") & (fp.Element == "Production")].copy()
    checks = []
    for crop, item in FAO_CHECK.items():
        row = fe[(fe.Item == item) & (fe["Y2023"].notna())]
        f2023 = float(row["Y2023"].iloc[0]) if len(row) else None
        c2023 = float(nat[(nat.crop == crop) & (nat.year == 2023)].production_t.iloc[0]) if len(nat[(nat.crop == crop) & (nat.year == 2023)]) else None
        checks.append({"crop": crop, "capmas_2023_t": c2023, "faostat_2023_t": f2023,
                       "ratio": round(c2023 / f2023, 3) if (c2023 and f2023) else None})

    # ---- metrics for the reference year
    nat_ref = nat[nat.year == REF_YEAR].set_index("crop")
    rows = []
    for crop, spec in CROPS.items():
        n = nat_ref.loc[crop]
        price = price_flag[crop]["price_2022"]
        blue = wf.blue_m3_per_t.get(spec["fw"]) if spec["fw"] in wf.index else None
        green = wf.green_m3_per_t.get(spec["fw"]) if spec["fw"] in wf.index else None
        yld = float(n.yield_t_per_feddan)
        revenue = yld * price if price else None
        blue_fed = yld * blue if blue is not None and pd.notna(blue) else None
        per1000 = (price / blue * 1000) if (price and blue is not None and pd.notna(blue) and blue > 0) else None
        rows.append(dict(crop=crop, group=spec["group"], area_feddan=round(float(n.area_feddan)),
                         production_t=round(float(n.production_t)), yield_t_per_feddan=round(yld, 3),
                         price_egp_per_t=None if price is None else round(price),
                         price_ratio_to_2019_21=price_flag[crop]["ratio"],
                         price_ok=price_flag[crop]["ok"],
                         revenue_egp_per_feddan=None if revenue is None else round(revenue),
                         green_m3_per_t=None if green is None or pd.isna(green) else round(float(green)),
                         blue_m3_per_t=None if blue is None or pd.isna(blue) else round(float(blue)),
                         blue_m3_per_feddan=None if blue_fed is None else round(float(blue_fed)),
                         egp_per_1000m3_blue=None if per1000 is None else round(per1000)))
    metrics = pd.DataFrame(rows).sort_values("area_feddan", ascending=False)
    metrics.to_csv(os.path.join(PROC, "crop_metrics_ref_year.csv"), index=False)

    # ---- series for the page
    gov_series = {c: {str(int(y)): {r.governorate: [round(float(r.area_feddan)), round(float(r.production_t))]
                                    for r in g.itertuples() if pd.notna(r.area_feddan)}
                      for y, g in gov[gov.crop == c].groupby("year")} for c in CROPS}
    national_series = {c: {str(int(r.year)): [round(float(r.area_feddan)), round(float(r.production_t))]
                           for r in nat[nat.crop == c].itertuples() if pd.notna(r.area_feddan)}
                       for c in CROPS}
    price_series = {c: {str(int(r.year)): round(float(r.price_egp_per_t))
                        for r in prices[prices.Item == s["price"]].itertuples()} for c, s in CROPS.items()}

    # ---- water balance: what the 2023 harvest implies, against Egypt's agricultural withdrawal
    wb = json.load(open(os.path.join(RAW, "worldbank_egy.json")))
    def latest(code):
        s = wb.get(code, {}).get("series", [])
        return s[-1] if s else None
    withdrawal, ag_share = latest("ER.H2O.FWTL.K3"), latest("ER.H2O.FWAG.ZS")
    blue_total = 0.0
    contrib = []
    for r in metrics.itertuples():
        if r.blue_m3_per_t is not None and pd.notna(r.blue_m3_per_t) and r.production_t:
            v = r.production_t * r.blue_m3_per_t
            blue_total += v
            contrib.append({"crop": r.crop, "billion_m3": round(v / 1e9, 2)})

    dashboard = {
        "meta": {
            "ref_year": REF_YEAR, "map_latest": MAP_LATEST,
            "built": pd.Timestamp.utcnow().strftime("%Y-%m-%d"),
            "crops": list(CROPS), "crop_groups": {c: s["group"] for c, s in CROPS.items()},
            "governorates": sorted(GOV_MAP.values()), "fold": FOLD,
            "coverage": {c: round(float(cov.loc[(c, REF_YEAR), "area_coverage"]), 4) for c in CROPS},
            "land": land,
        },
        "metrics": metrics.to_dict(orient="records"),
        "national": national_series, "governorates": gov_series, "prices": price_series,
        "prices_2023": p23, "price_check": price_flag,
        "water": {"blue_m3_per_t": {c: (None if pd.isna(wf.blue_m3_per_t.get(CROPS[c]["fw"])) else round(float(wf.blue_m3_per_t.get(CROPS[c]["fw"]))))
                                    for c in CROPS},
                  "green_m3_per_t": {c: (None if pd.isna(wf.green_m3_per_t.get(CROPS[c]["fw"])) else round(float(wf.green_m3_per_t.get(CROPS[c]["fw"]))))
                                     for c in CROPS}},
        "worldbank": {k: {"name": v["name"], "latest": (v["series"][-1] if v["series"] else None)} for k, v in wb.items()},
        "crosscheck": checks,
        "water_balance": {
            "crops_blue_billion_m3": round(blue_total / 1e9, 2), "by_crop": sorted(contrib, key=lambda d: -d["billion_m3"]),
            "egypt_ag_withdrawal_billion_m3": (round(withdrawal["value"] * ag_share["value"] / 100, 2) if withdrawal and ag_share else None),
            "withdrawal_year": withdrawal["year"] if withdrawal else None, "ag_share_year": ag_share["year"] if ag_share else None},
        "sources": json.load(open(os.path.join(RAW, "MANIFEST.json"))),
    }
    json.dump(json_clean(dashboard), open(os.path.join(SITE, "dashboard.json"), "w"),
              separators=(",", ":"), default=str, allow_nan=False)

    # ---- governorate geometry
    gj = json.load(open(os.path.join(RAW, "egy_adm1.geojson")))
    rev = {v: k for k, v in GEO_NAME.items()}
    feats = []
    for f in gj["features"]:
        geom = f["geometry"]
        rnd = lambda ring: [[round(x, 3), round(y, 3)] for x, y in ring]
        coords = ([rnd(r) for r in geom["coordinates"]] if geom["type"] == "Polygon"
                  else [[rnd(r) for r in poly] for poly in geom["coordinates"]])
        feats.append({"type": "Feature", "properties": {"name": rev.get(f["properties"]["shapeName"], f["properties"]["shapeName"])},
                      "geometry": {"type": geom["type"], "coordinates": coords}})
    json.dump({"type": "FeatureCollection", "features": feats},
              open(os.path.join(SITE, "egypt-governorates.json"), "w"), separators=(",", ":"), allow_nan=False)

    print("dashboard.json", os.path.getsize(os.path.join(SITE, "dashboard.json")), "bytes")
    print(metrics[["crop", "area_feddan", "yield_t_per_feddan", "price_egp_per_t", "revenue_egp_per_feddan",
                   "blue_m3_per_t", "blue_m3_per_feddan", "egp_per_1000m3_blue", "price_ok"]].to_string(index=False))
    print("cross-check vs FAOSTAT:", [(c["crop"], c["ratio"]) for c in checks])
    print("water balance:", dashboard["water_balance"]["crops_blue_billion_m3"], "vs",
          dashboard["water_balance"]["egypt_ag_withdrawal_billion_m3"], withdrawal, ag_share)



# ------------------------------------------------------------ stage 3: page
def render():

    ROOT = os.path.dirname(os.path.abspath(__file__))
    SITE = ROOT

    d = json.load(open(os.path.join(SITE, "data", "dashboard.json")))
    geo = json.load(open(os.path.join(SITE, "data", "egypt-governorates.json")))
    M = {r["crop"]: r for r in d["metrics"]}
    Y = d["meta"]["ref_year"]


    def n(x, dp=0):
        return f"{x:,.{dp}f}"


    def mil(x):
        return f"{x/1e6:.2f}".rstrip("0").rstrip(".")


    land = d["meta"]["land"]
    cropped = land["cropped_area"][str(Y)]
    cultivated = land["cultivated_area"][str(Y)]
    wb = d["worldbank"]
    stress = wb["ER.H2O.FWST.ZS"]["latest"]["value"]
    ag = d["water_balance"]
    ag_withdrawal = ag["egypt_ag_withdrawal_billion_m3"]

    wheat, maize, rice = M["Wheat"], M["Maize"], M["Rice (paddy)"]
    tomato, beet, cane, cotton = M["Tomatoes"], M["Sugar beet"], M["Sugar cane"], M["Cotton (seed cotton)"]
    potato, onion, straw = M["Potatoes"], M["Onions (dry)"], M["Strawberries"]
    watermelon, mango = M["Watermelon"], M["Mangoes"]

    cereal_area = wheat["area_feddan"] + maize["area_feddan"] + rice["area_feddan"]
    cereal_water = sum(c["billion_m3"] for c in ag["by_crop"] if c["crop"] in ("Wheat", "Maize", "Rice (paddy)"))
    veg_area = sum(M[c]["area_feddan"] for c in ("Potatoes", "Tomatoes", "Onions (dry)", "Strawberries"))
    veg_vals = [M[c]["egp_per_1000m3_blue"] for c in ("Potatoes", "Tomatoes", "Onions (dry)", "Strawberries")]

    tenth = round(wheat["area_feddan"] / 10)
    tenth_wheat_value = tenth * wheat["revenue_egp_per_feddan"] / 1e9
    tenth_potato_value = tenth * potato["revenue_egp_per_feddan"] / 1e9
    swap_water_extra = tenth * (potato["blue_m3_per_feddan"] - wheat["blue_m3_per_feddan"]) / 1e6
    swap_water_pct = 100 * (potato["blue_m3_per_feddan"] - wheat["blue_m3_per_feddan"]) / wheat["blue_m3_per_feddan"]

    mango_check = next(c for c in d["crosscheck"] if c["crop"] == "Mangoes")
    mango_gap = abs(1 - mango_check["ratio"]) * 100
    orange_2022 = d["prices"]["Oranges"][str(Y)]
    orange_2023 = d["prices_2023"]["Oranges"]

    # ---- table rows
    rows = []
    for r in sorted(d["metrics"], key=lambda r: -r["area_feddan"]):
        flag = (r["price_ok"] is False) or (r["blue_m3_per_t"] is None)
        rows.append(
            f'<tr class="{"flag" if flag else ""}" data-crop="{r["crop"]}" data-area="{r["area_feddan"]}" '
            f'data-yield="{r["yield_t_per_feddan"]}" data-price="{r["price_egp_per_t"] or 0}" '
            f'data-revenue="{r["revenue_egp_per_feddan"] or 0}" data-blue="{r["blue_m3_per_t"] or 0}" '
            f'data-bluefed="{r["blue_m3_per_feddan"] or 0}" data-per1000="{r["egp_per_1000m3_blue"] or 0}">'
            f'<td>{r["crop"]}</td><td class="n">{n(r["area_feddan"])}</td>'
            f'<td class="n">{r["yield_t_per_feddan"]:.2f}</td>'
            f'<td class="n">{n(r["price_egp_per_t"]) if r["price_egp_per_t"] else "&ndash;"}</td>'
            f'<td class="n">{n(r["revenue_egp_per_feddan"]) if r["revenue_egp_per_feddan"] else "&ndash;"}</td>'
            f'<td class="n">{n(r["blue_m3_per_t"]) if r["blue_m3_per_t"] else "&ndash;"}</td>'
            f'<td class="n">{n(r["blue_m3_per_feddan"]) if r["blue_m3_per_feddan"] else "&ndash;"}</td>'
            f'<td class="n">{n(r["egp_per_1000m3_blue"]) if r["egp_per_1000m3_blue"] else "&ndash;"}</td></tr>')

    src = d["sources"]
    source_rows = [
        ("CAPMAS, <em>Crop area and plant production by governorate</em> (open data, 2010&ndash;2023)",
         "Area and production for 15 crops, 27 governorates, every year", "2010&ndash;2023", "Open data, CAPMAS"),
        ("FAOSTAT, <em>Production: crops and livestock products</em>",
         "Cross-check of the production totals (same national reporting)", "2023", "CC BY 4.0"),
        ("FAOSTAT, <em>Prices: producer prices</em>",
         "Producer price in EGP per tonne, farm gate", "1991&ndash;2023", "CC BY 4.0"),
        ("Mekonnen &amp; Hoekstra, <em>The green, blue and grey water footprint of crops</em>, HESS 15:1577 (2011)",
         "Cubic metres of green and blue water per tonne, Egypt column", "1996&ndash;2005", "Cited academic source"),
        ("World Bank, <em>World Development Indicators</em>",
         "Freshwater withdrawal, agricultural share, water stress, irrigated land", "2022&ndash;2025", "CC BY 4.0"),
        ("geoBoundaries, <em>Egypt ADM1</em> (OSM / Wambacher)",
         "Governorate boundaries for the map", "2017", "ODbL 1.0"),
        ('Ministry of Agriculture, <em>Costs and net return bulletin</em>, part 1 '
         '(<a href="https://www.agri.gov.eg/library/topic/19222">agri.gov.eg</a>)',
         "Cost of production per feddan &mdash; scanned Arabic PDF, not transcribed here", "2022", "Government publication"),
    ]
    source_html = "\n".join(
        f"<tr><td>{a}</td><td>{b}</td><td class='n'>{c}</td><td>{e}</td></tr>" for a, b, c, e in source_rows)

    tokens = {
        "REF_YEAR": str(Y),
        "RATIO": f"{tomato['egp_per_1000m3_blue']/wheat['egp_per_1000m3_blue']:.1f}",
        "TOMATO_EGP1000": n(tomato["egp_per_1000m3_blue"]),
        "WHEAT_EGP1000": n(wheat["egp_per_1000m3_blue"]),
        "BEET_EGP1000": n(beet["egp_per_1000m3_blue"]),
        "CROPPED_AREA": mil(cropped),
        "CULTIVATED_AREA": mil(cultivated),
        "WATER_STRESS": f"{stress:.0f}",
        "BEET_BLUE": n(beet["blue_m3_per_t"]),
        "CANE_BLUE": n(cane["blue_m3_per_t"]),
        "WHEAT_BLUE": n(wheat["blue_m3_per_t"]),
        "COTTON_BLUE": n(cotton["blue_m3_per_t"]),
        "CANE_YIELD": n(cane["yield_t_per_feddan"]),
        "WHEAT_YIELD": f"{wheat['yield_t_per_feddan']:.1f}",
        "WATERMELON_RATIO": f"{watermelon['price_ratio_to_2019_21']:.1f}",
        "CEREAL_AREA": mil(cereal_area),
        "CEREAL_SHARE": f"{100*cereal_area/cropped:.0f}",
        "CEREAL_WATER": f"{cereal_water:.1f}",
        "AG_WITHDRAWAL": f"{ag_withdrawal:.1f}",
        "CEREAL_MIN": n(min(wheat["egp_per_1000m3_blue"], maize["egp_per_1000m3_blue"], rice["egp_per_1000m3_blue"])),
        "CEREAL_MAX": n(max(wheat["egp_per_1000m3_blue"], maize["egp_per_1000m3_blue"], rice["egp_per_1000m3_blue"])),
        "VEG_AREA": mil(veg_area),
        "VEG_SHARE": f"{100*veg_area/cropped:.0f}",
        "VEG_MIN": n(min(veg_vals)),
        "VEG_MAX": n(max(veg_vals)),
        "WHEAT_TENTH": n(tenth),
        "WHEAT_TENTH_VALUE": f"{tenth_wheat_value:.1f}",
        "POTATO_TENTH_VALUE": f"{tenth_potato_value:.1f}",
        "SWAP_WATER_EXTRA": n(swap_water_extra),
        "SWAP_WATER_PCT": f"{swap_water_pct:.0f}",
        "MANGO_GAP": f"{mango_gap:.0f}",
        "ORANGE_2022": n(orange_2022),
        "ORANGE_2023": n(orange_2023),
        "ORANGE_JUMP": f"{orange_2023/orange_2022:.0f}",
        "CROPS_WATER": f"{ag['crops_blue_billion_m3']:.1f}",
        "AG_YEAR": str(ag["withdrawal_year"]),
        "TABLE_ROWS": "\n".join(rows),
        "SOURCE_ROWS": source_html,
        "DATA_JSON": json.dumps(d, separators=(",", ":"), allow_nan=False),
        "GEO_JSON": json.dumps(geo, separators=(",", ":"), allow_nan=False),
    }

    tpl = TEMPLATE
    for k, v in tokens.items():
        tpl = tpl.replace("{{" + k + "}}", v)
    left = [t for t in tokens if "{{" + t + "}}" in tpl]
    out = os.path.join(SITE, "index.html")
    open(out, "w", encoding="utf-8").write(tpl)
    print("wrote", out, os.path.getsize(out), "bytes; unreplaced tokens:", left)
    print("headline:", tokens["WHEAT_EGP1000"], tokens["TOMATO_EGP1000"], tokens["BEET_EGP1000"], "ratio", tokens["RATIO"])


if __name__ == "__main__":
    fetch_all()
    build_dataset()
    render()
