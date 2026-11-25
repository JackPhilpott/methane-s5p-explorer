# methane-s5p-explorer

[![CI](https://github.com/JackPhilpott/methane-s5p-explorer/actions/workflows/ci.yml/badge.svg)](https://github.com/JackPhilpott/methane-s5p-explorer/actions/workflows/ci.yml)

A small exploration of Sentinel-5P TROPOMI methane (XCH4) over western Turkmenistan, using the
Google Earth Engine Python API. The Caspian coast of Turkmenistan is one of the largest methane
hotspots in the world. TROPOMI has detected strong methane enhancements there, and
higher-resolution satellites have traced them to individual sources in oil fields, most of them
flares venting gas instead of burning it
([Irakulis-Loitxate et al., 2022](https://doi.org/10.1021/acs.est.1c04873)).

The script writes two figures and a CSV to `outputs/`: a map of where the three-year mean XCH4
sits above or below the regional median, a chart of the monthly regional mean, and the monthly
values behind that chart.

It is an exploration, not an emissions analysis. The [Limitations](#limitations) section explains why.

## What the first run shows

These come from one run of the script on 25 November 2026, covering January 2023 to December 2025.

![Map of the 2023-2025 mean XCH4 over western Turkmenistan, as the difference from the regional median](outputs/xch4_anomaly.png)

![Monthly regional mean XCH4 for 2023-2025, with the number of valid retrievals per pixel](outputs/xch4_monthly.png)

*Contains modified Copernicus Sentinel data 2023-2025.*

The highest three-year mean XCH4 lies in a band along the Caspian coastal plain, from south-east of
Turkmenbashi to the southern edge of the box, with its core more than 20 ppb above the regional
median. That is where Irakulis-Loitxate et al. (2022) also found the strongest TROPOMI
enhancements. The monthly regional mean ranged from 1907.8 ppb (February 2023) to 1965.4 ppb
(August 2025), and the annual mean rose from 1921.9 ppb in 2023 to 1939.1 ppb in 2024 and
1946.3 ppb in 2025, with highs each year in late summer and autumn.

Reading the figures:

- **No emission estimates and no attribution.** The map shows where the methane column is higher
  than the regional median. It does not say how much methane is emitted, or by which facility.
- **The patchy blue cells over the Caspian Sea are not a methane low.** A separate check against
  the MODIS land/water mask found that water cells had a median of 13 valid retrievals over the
  three years, against 407 over land, so their means rest on a few noisy retrievals. Leaving them
  out moved the regional median by 0.4 ppb and the monthly means by -3.4 to +6.6 ppb.
- **The colour scale stops at ±20 ppb.** The arrows on the colour bar mark cells beyond it.
- **The rise between years is not a trend estimate.** It mixes the global increase in methane, the
  seasonal cycle and changes in which pixels had data each month (see [Limitations](#limitations)).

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

1. **Anomaly map** (`xch4_anomaly.png`). Averages every valid retrieval per pixel over the three
   years, samples the mean onto a 0.05° grid, and subtracts the median of all pixels in the box. Red
   is above the regional median and blue is below it. Hatching marks pixels with no valid
   retrievals at all.
2. **Monthly series** (`xch4_monthly.csv` and the chart `xch4_monthly.png`). For each month, takes
   the mean XCH4 over the box and the mean number of valid retrievals per pixel, which shows how
   much data each month actually had.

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
list, the anomaly maths, turning Earth Engine's output into a dataframe (including months with no
data), and the two plotting functions.

[GitHub Actions](.github/workflows/ci.yml) runs on every push and pull request. It installs the
requirements, runs `ruff check`, `ruff format --check` and `pytest`, then builds the Docker image and
runs the tests inside it. CI makes no Earth Engine calls and holds no credentials.

## Data and licence

- **Sentinel-5P TROPOMI methane**, Level 3 offline product
  [`COPERNICUS/S5P/OFFL/L3_CH4`](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S5P_OFFL_L3_CH4),
  produced by the European Union/ESA/Copernicus and hosted by Google Earth Engine. The script reads
  it through the Earth Engine API when it runs, so there is nothing to download in advance.
- **Licence:** free, full and open access under the
  [Copernicus Sentinel Data Terms and Conditions](https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice),
  which allow reproduction, distribution and modification with attribution. The figures and CSV in
  `outputs/` contain modified Copernicus Sentinel data 2023-2025.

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

**Clouds and surface albedo cause gaps and biases.** The retrieval needs clear sky and enough
reflected sunlight. Clouds block the view, and dark surfaces such as water reflect too little
shortwave infrared, so most of those retrievals are filtered out. There are two exceptions: since
November 2021 the product also includes sun-glint observations over the sea, and the dataset notes
say that not all pixels over inland water are filtered. Both matter here, because the western edge
of the box is the Caspian Sea. Surface brightness also biases the
retrievals that pass the filter: the uncorrected XCH4 reads too low over dark surfaces and too high
over bright ones. This script therefore uses the albedo-bias-corrected band
(`CH4_column_volume_mixing_ratio_dry_air_bias_corrected`) rather than the standard one. It carries
the a posteriori correction described by
[Lorente et al. (2021)](https://doi.org/10.5194/amt-14-665-2021), and that matters here because
the anomaly map compares pixels over very different surfaces, from desert to coast. The correction
removes most of the albedo dependence but not all of it: the authors note that very dark, very
bright and snow-covered scenes remain the hardest cases.

**The anomaly is a simple comparison with the regional median, not an emission estimate.** A pixel
above the median may be near a source, but it can also reflect wind carrying methane in or out,
retrieval artefacts, or the choice of box. Topography matters too. Over high ground the air column
is shorter, so the methane-poor stratosphere makes up more of it and XCH4 reads lower. Turning
enhancements into emission rates (tonnes per hour) needs wind data and a quantification method such
as a mass balance or an atmospheric inversion, none of which this repo attempts.

**The monthly series mixes several signals.** The regional mean combines the global upward trend in
methane, the seasonal cycle, and changes in which parts of the box had valid data that month. Months
with few retrievals are not like-for-like with well-sampled months. The three years also span five
TROPOMI processor versions (2.4.0 to 2.9.1), so small steps between versions can't be ruled out.

## References

- Irakulis-Loitxate, I., Guanter, L., Maasakkers, J. D., Zavala-Araiza, D. and Aben, I. (2022).
  Satellites detect abatable super-emissions in one of the world's largest methane hotspot regions.
  *Environmental Science & Technology*, 56(4), 2143-2152.
  [doi:10.1021/acs.est.1c04873](https://doi.org/10.1021/acs.est.1c04873)
- Lorente, A., Borsdorff, T., Butz, A., Hasekamp, O., aan de Brugh, J., Schneider, A., et al.
  (2021). Methane retrieved from TROPOMI: improvement of the data product and validation of the
  first 2 years of measurements. *Atmospheric Measurement Techniques*, 14(1), 665-684.
  [doi:10.5194/amt-14-665-2021](https://doi.org/10.5194/amt-14-665-2021)

## Licence

[MIT](LICENSE)

Built with AI-assisted development, reviewed and tested by me.
