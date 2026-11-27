# methane-s5p-explorer

[![CI](https://github.com/JackPhilpott/methane-s5p-explorer/actions/workflows/ci.yml/badge.svg)](https://github.com/JackPhilpott/methane-s5p-explorer/actions/workflows/ci.yml)

A small exploration of Sentinel-5P TROPOMI methane (XCH4) over western Turkmenistan, using the
Google Earth Engine Python API. The west coast of Turkmenistan, on the Caspian Sea, is one of the
largest methane hotspots in the world. TROPOMI has detected strong methane enhancements along it,
and a survey with three complementary satellite data sets found that the large point sources there
are all linked to extraction fields mainly dedicated to crude oil production, most of them inactive
flares venting gas ([Irakulis-Loitxate et al., 2022](https://doi.org/10.1021/acs.est.1c04873)).

The script writes two figures and a CSV to `outputs/`: a map of the three-year mean XCH4 relative
to the regional median, a chart of the monthly regional mean, and the monthly values behind that
chart. An [interactive version of the map](https://jackphilpott.github.io/methane-s5p-explorer/map.html)
is published with GitHub Pages from [`docs/map.html`](docs/map.html).

It is an exploration, not an emissions analysis. The [Limitations](#limitations) section explains why.

## What the first run shows

These come from one run of the script on 25 November 2026, covering January 2023 to December 2025.
Cells with fewer than 25% of the median cell's valid retrievals are left out of both figures: they
are hatched on the map, and the monthly series averages only the cells kept on the map.

![Map of the 2023-2025 mean XCH4 over western Turkmenistan, as the difference from the regional median](outputs/xch4_anomaly.png)

![Monthly regional mean XCH4 for 2023-2025, with the number of valid retrievals per cell](outputs/xch4_monthly.png)

*Contains modified Copernicus Sentinel data 2023-2025.*

The strongest XCH4 column enhancement relative to the regional median (1938.3 ppb) lies in a band
along the Caspian coastal plain, from south-east of Turkmenbashi to the southern edge of the box,
and reaches +52.2 ppb. It is consistent with oil and gas production areas: Irakulis-Loitxate et
al. (2022) found that the strongest TROPOMI enhancements on this coast coincide with the highest
density of point sources in their high-resolution survey, and that all of those sources are linked
to extraction fields mainly dedicated to crude oil production. The monthly regional mean ranged
from 1908.4 ppb (February 2023) to 1968.1 ppb (August 2025), and the annual mean, with all 12
months in each year, rose from 1922.9 ppb in 2023 to 1939.9 ppb in 2024 and 1946.5 ppb in 2025.

The anomaly falls with elevation across the 2,500 kept cells (SRTM; Spearman ρ = -0.81, Pearson
r = -0.61). Part of that is a column effect: over high ground there is less tropospheric air above
the surface, so stratospheric air, which holds less methane, makes up a larger share of the column
and lowers XCH4. Part is that the enhanced coastal plain is also the lowest ground. Comparing low
land cells only, those below 100 m within 50 km of the sea have a median anomaly of +10.6 ppb
(median elevation -11 m), against -0.3 ppb for those below 100 m further inland (median elevation
31 m), so elevation alone does not explain the band.

Reading the figures:

- **An enhancement, not an emission estimate.** The map shows where the methane column is higher
  than the regional median. It does not estimate emission rates or attribute the enhancement to
  any field or facility (see [Limitations](#limitations)).
- **Sparsely sampled cells are left out.** 1,100 of the 3,600 cells had fewer than 92.2 valid
  retrievals over the three years, a quarter of the median cell's 369. Against the MODIS land/water
  mask, 1,040 of them are at least 90% water, over the Caspian Sea, where the few retrievals
  scattered far from the land values (water cells had a median of 13 retrievals, against 407 over
  land). The monthly series leaves out the same cells. Compared with an earlier run without the
  mask, the monthly means changed by -1.6 to +6.3 ppb.
- **The hatched strip north of Balkanabat is the Great Balkhan range (Uly Balkan).** The 24 cells
  at about 39.6-39.7°N, 54.6-55.2°E have a median SRTM elevation of 644 m, up to 1,283 m, and a
  median of 7 valid retrievals over the three years, so 16 of them fall below the threshold.
  Rough terrain fails the methane quality filter: the operational Product Readme for processor
  version 2.6.0 (used here from November 2023 to September 2024) sets qa_value to 0.4 for terrain
  roughness above 80, and to 0 for terrain roughness above 100 m, while Earth Engine keeps only
  qa_value 0.5 or more (see [References](#references)). Other processor versions in the period may
  differ in detail.
- **The colour scale stops at ±20 ppb.** The arrow at the top of the colour bar marks cells beyond
  it, up to +52.2 ppb. No kept cell is below -20 ppb.
- **The rise between years is not a trend estimate.** Each year has all 12 months, so the annual
  means compare the same months, but they still mix the global increase in methane, the seasonal
  cycle and changes in which cells had data each month.

### Interactive map

The [interactive map](https://jackphilpott.github.io/methane-s5p-explorer/map.html) shows the same
grid in a browser. Hover over or tap a cell to see its anomaly, number of valid retrievals and land
fraction, switch between all kept cells and the land-only map, and hover over the monthly chart
below it for each month's values. It is a single 1.3 MB file, [`docs/map.html`](docs/map.html),
served by GitHub Pages from `docs/`. Leaflet, the data and the Natural Earth coastline and borders
are inlined, so it makes no network requests and also works offline as a downloaded file or in an
iframe.

[![Screenshot of the interactive map, with the cell of the +52.2 ppb maximum selected](docs/map.png)](https://jackphilpott.github.io/methane-s5p-explorer/map.html)

## What TROPOMI XCH4 is

[TROPOMI](https://sentinels.copernicus.eu/web/sentinel/missions/sentinel-5p) is the spectrometer on
the Copernicus Sentinel-5 Precursor satellite. It measures sunlight reflected by the Earth's surface
in the shortwave infrared, where methane absorbs, and covers almost the whole planet every day.

From those spectra the retrieval estimates **XCH4, the column-averaged dry-air mole fraction of
methane**. It is the average methane concentration in the whole column of air between the surface
and the top of the atmosphere, with water vapour taken out, in **parts per billion (ppb)**.
The pixels are about **7 x 5.5 km** at nadir.

This repo uses Earth Engine's Level 3 product,
[`COPERNICUS/S5P/OFFL/L3_CH4`](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S5P_OFFL_L3_CH4).
Earth Engine keeps retrievals with a quality value of at least 50% and regrids them to 0.01°
(about 1.1 km). The regridding does not add detail. Each value still comes from a ~7 km measurement.

## What the script does

[`src/explore_xch4.py`](src/explore_xch4.py) selects the albedo-bias-corrected XCH4 band,
`CH4_column_volume_mixing_ratio_dry_air_bias_corrected` (see [Limitations](#limitations) for why),
for January 2023 to December 2025 over a 3° x 3° box (52.5-55.5°E, 37.5-40.5°N) and then:

1. **Anomaly map** (`xch4_anomaly.png`). Averages every valid retrieval over the three years on a
   0.05° grid and counts how many went into each cell. Cells with fewer valid retrievals than 25% of
   the median cell are left out (`MIN_RETRIEVAL_FRACTION` in the script), so that cells resting on a
   handful of retrievals don't dominate the map. The script then subtracts the median of the
   remaining cells. Red is above the regional median and blue is below it. Hatching marks cells with
   no valid retrievals or too few to keep.
2. **Monthly series** (`xch4_monthly.csv` and the chart `xch4_monthly.png`). For each month, takes
   the mean XCH4 over the same kept cells and their mean number of valid retrievals, which shows how
   much data each month actually had. The script also prints each year's mean with the number of
   months behind it.

A second script, [`src/sensitivity_checks.py`](src/sensitivity_checks.py), runs the same Earth
Engine query and prints the checks quoted in this README: how the left-out cells relate to water,
how the anomaly relates to SRTM elevation, the hatched strip, and a land-only version of the map,
which it writes to `xch4_anomaly_land_only.png`.

Two more scripts make the interactive map. [`src/export_cells.py`](src/export_cells.py) runs the
same query once more and writes `xch4_cells.csv`: for each cell, its mean XCH4, its anomaly on the
full and the land-only map, its number of valid retrievals, its land fraction, and whether each
map keeps it. [`src/build_map.py`](src/build_map.py) needs no Earth Engine. It turns that CSV and
`xch4_monthly.csv` into `docs/map.html`, colouring the cells with the same scale and limits as the
static map. On its first run it downloads Leaflet and the Natural Earth layers into `cache/` and
checks them against pinned SHA-256 hashes.

## How to run it

You need a Google Cloud project registered for Earth Engine (free for noncommercial use, see
[Earth Engine access](https://developers.google.com/earth-engine/guides/access)).

### With pip

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

earthengine authenticate           # once per machine; opens a browser
export EE_PROJECT=your-project-id  # PowerShell: $env:EE_PROJECT = "your-project-id"
python src/explore_xch4.py         # writes the two figures and the CSV to outputs/
python src/sensitivity_checks.py   # prints the checks quoted in this README, writes the land-only map
python src/export_cells.py         # writes outputs/xch4_cells.csv, the per-cell values behind the maps
python src/build_map.py            # builds docs/map.html from the two CSVs, no Earth Engine needed

pytest                             # unit tests, no Earth Engine needed
ruff check . && ruff format --check .
```

### With Docker

The image installs `requirements.txt` on `python:3.12-slim` and runs the tests by default:

```bash
docker build -t methane-s5p-explorer .
docker run --rm methane-s5p-explorer
```

To run the exploration itself in the container, pass in your project ID and your existing Earth
Engine credentials (mounted read-only), and mount `outputs/` so the two figures and the CSV land on
your machine:

```bash
docker run --rm \
  -e EE_PROJECT=your-project-id \
  -v ~/.config/earthengine:/root/.config/earthengine:ro \
  -v "$(pwd)/outputs:/app/outputs" \
  methane-s5p-explorer python src/explore_xch4.py
```

## Tests and CI

[`tests/test_logic.py`](tests/test_logic.py) covers the parts that don't need Earth Engine: the month
list, the anomaly maths, the retrieval-count mask, the monthly series over the kept cells
(including months with no data), the annual summary, and the two plotting functions.
[`tests/test_checks.py`](tests/test_checks.py) covers the grid helpers behind the sensitivity
checks: block averaging, the land test, cell centres, distance to water and the correlations.
[`tests/test_map.py`](tests/test_map.py) covers the interactive map: the cell export table, the
colour scale, the grid-to-GeoJSON conversion, the basemap clipping, and a check that the page
template loads nothing from outside.

[GitHub Actions](.github/workflows/ci.yml) runs on every push and pull request. It installs the
requirements, runs `ruff check`, `ruff format --check` and `pytest`, then builds the Docker image and
runs the tests inside it. CI makes no Earth Engine calls or downloads and holds no credentials.

## Data and licence

- **Sentinel-5P TROPOMI methane**, Level 3 offline product
  [`COPERNICUS/S5P/OFFL/L3_CH4`](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S5P_OFFL_L3_CH4),
  produced by the European Union/ESA/Copernicus and hosted by Google Earth Engine. The script reads
  it through the Earth Engine API when it runs, so there is nothing to download in advance.
- **Licence:** free, full and open access under the
  [Copernicus Sentinel Data Terms and Conditions](https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice),
  which allow reproduction, distribution and modification with attribution. The figures and CSVs in
  `outputs/` and the interactive map in `docs/` contain modified Copernicus Sentinel data 2023-2025.
- **SRTM elevation**, 30 m
  [`USGS/SRTMGL1_003`](https://developers.google.com/earth-engine/datasets/catalog/USGS_SRTMGL1_003)
  from NASA/USGS/JPL-Caltech ([Farr et al., 2007](https://doi.org/10.1029/2005RG000183)), used
  only by the sensitivity checks. Under the [JPL Image Use Policy](https://www.jpl.nasa.gov/imagepolicy/)
  it may be used for any purpose without prior permission.
- **MODIS land/water mask**, MOD44W version 6 for 2015, 250 m
  [`MODIS/006/MOD44W`](https://developers.google.com/earth-engine/datasets/catalog/MODIS_006_MOD44W)
  from NASA LP DAAC ([doi:10.5067/MODIS/MOD44W.006](https://doi.org/10.5067/MODIS/MOD44W.006)),
  used by the sensitivity checks and for the land fraction in `xch4_cells.csv`. LP DAAC data have
  no restrictions on use, sale or redistribution.
- **Natural Earth** 10 m coastline and land boundary lines, version 5.1.2, from the
  [natural-earth-vector](https://github.com/nvkelso/natural-earth-vector) repository, used only as
  the interactive map's basemap. [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/)
  is in the public domain. Its borders are not an endorsement of any boundary.
- **Leaflet** 1.9.4, the map library inlined into `docs/map.html` with its
  [BSD 2-Clause licence](https://github.com/Leaflet/Leaflet/blob/main/LICENSE).

## Limitations

**Coarse pixels can't resolve individual plumes.** A methane plume from a single well pad,
compressor station or pipeline leak is usually tens to hundreds of metres wide. Inside a ~7 x 5.5 km
TROPOMI pixel it is diluted into the background, so the pixel shows a small rise in XCH4 rather
than a plume with a clear origin. Only very large releases stand out in a single overpass. That is
why point-source detection uses high-resolution sensors with pixels of tens of metres. Examples are
hyperspectral imagers such as PRISMA, EnMAP and EMIT, and multispectral ones such as Sentinel-2 and
Landsat. UNEP's [Methane Alert and Response System](https://methanedata.unep.org/methane-alert-response-system)
works in tiers: TROPOMI screens wide areas and flags hotspots, and high-resolution imagers then
attribute plumes to facilities. This repo only does the first, coarse step, and only roughly.

**This is a column enhancement relative to the regional median, not an emission estimate or a
source attribution.** The repo does not estimate emission rates, and it does not attribute any
enhancement to a field, facility or operator. A cell above the median may be near a source, but it
can also reflect wind carrying methane in or out, retrieval artefacts, or the choice of box.
Topography matters too. Over high ground there is less tropospheric air above the surface, so
stratospheric air, which holds less methane, makes up a larger share of the column and XCH4 reads
lower. Turning enhancements into emission rates
(tonnes per hour) needs wind data and a quantification method such as a mass balance or an
atmospheric inversion. Attributing them to sources needs the high-resolution imagery described
above. This repo attempts neither.

**Quality filtering is a coarse screen.** Earth Engine's Level 3 product keeps only retrievals with
a `qa_value` of at least 0.5. The dataset notes say this does not remove every bad retrieval:
single overpasses can show stripes of erroneous values along the flight direction, some pixels read
too low, and not all pixels over inland water are filtered. Averaging three years of overpasses
dilutes single-orbit stripes, but it does not remove errors that repeat.

**Coverage is sparse over water and under clouds.** The retrieval needs clear sky and enough
reflected sunlight. Clouds block the view, and dark surfaces such as water reflect too little
shortwave infrared, so most of those retrievals are filtered out. Since November 2021 the product
also includes sun-glint observations over the sea, and not all inland-water pixels are filtered, so
the Caspian part of the box has a few retrievals rather than none. That is why the script leaves out
cells with fewer than 25% of the median cell's retrievals. The counts are taken on the 0.05° grid,
where a retrieval that covers only part of a cell counts once, so they run somewhat higher than
counts at the product's 0.01° resolution, most of all next to masked areas; the mask and the map
are built from the same values, so the method is consistent. Coastal cells that mix land and water are
kept when they have enough retrievals, so some of this noise may remain along the coast. A
land-only check keeps the band, though: recomputing the map over cells that are at least 90% land
([land-only map](outputs/xch4_anomaly_land_only.png)) leaves 2,227 of the 2,500 kept cells, and
the maximum is +53.6 ppb, in the same cell as the +52.2 ppb maximum of the full map. 198 cells stay
above +20 ppb, against 297 in the full map, so about a third of the strongest cells were partly
water. Cloudy months have fewer retrievals everywhere, as the bars under the monthly chart
show.

**Surface albedo and aerosols bias the retrieval.** Surface brightness biases the retrievals that
pass the filter: the uncorrected XCH4 reads too low over dark surfaces and too high over bright
ones. This script therefore uses the albedo-bias-corrected band
(`CH4_column_volume_mixing_ratio_dry_air_bias_corrected`) rather than the standard one. It carries
the a posteriori correction described by
[Lorente et al. (2021)](https://doi.org/10.5194/amt-14-665-2021), and that matters here because
the anomaly map compares cells over very different surfaces, from desert to coast. The correction
removes most of the albedo dependence but not all of it: the authors note that very dark, very
bright and snow-covered scenes remain the hardest cases. Aerosols such as dust also scatter light
and change its path through the atmosphere. The retrieval estimates aerosol properties along with
methane (the product's `aerosol_optical_depth` and `aerosol_height` bands), but errors in that
estimate can still bias XCH4.

**The monthly series mixes several signals.** The regional mean combines the global upward trend in
methane, the seasonal cycle, and changes in which kept cells had valid data that month. Months
with few retrievals are not like-for-like with well-sampled months. The three years also span five
TROPOMI processor versions (2.4.0 to 2.9.1), so small steps between versions can't be ruled out.

## References

- Irakulis-Loitxate, I., Guanter, L., Maasakkers, J. D., Zavala-Araiza, D. and Aben, I. (2022).
  Satellites detect abatable super-emissions in one of the world's largest methane hotspot regions.
  *Environmental Science & Technology*, 56(4), 2143-2152.
  [doi:10.1021/acs.est.1c04873](https://doi.org/10.1021/acs.est.1c04873)
- Landgraf, J., Lorente, A., Langerock, B. and Sha, M. K. (2023). *S5P MPC Product Readme
  Methane V02.06.00*, S5P-MPC-SRON-PRF-CH4, issue 2.5, 29 November 2023. ESA/Copernicus.
  [PDF](https://sentinels.copernicus.eu/documents/d/sentinel/s5p-mpc-sron-prf-ch4_v02-06-00_2-5_20231129_signed)
  (Table 3 defines qa_value for the operational product, including the terrain-roughness
  thresholds)
- Lorente, A., Borsdorff, T., Butz, A., Hasekamp, O., aan de Brugh, J., Schneider, A., et al.
  (2021). Methane retrieved from TROPOMI: improvement of the data product and validation of the
  first 2 years of measurements. *Atmospheric Measurement Techniques*, 14(1), 665-684.
  [doi:10.5194/amt-14-665-2021](https://doi.org/10.5194/amt-14-665-2021)

## Licence

[MIT](LICENSE)

Built with AI-assisted development, reviewed and tested by me.
