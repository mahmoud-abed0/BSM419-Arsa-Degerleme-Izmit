/*******************************************************************************
 * BSM419 Coğrafi Bilgi Sistemleri — Final Projesi (2026)
 * Karar Destek için CBS ve Makine Öğrenmesi Tabanlı Arsa Değerleme Sistemi — İzmit (Kocaeli)
 * Danışman: Dr. Öğr. Üyesi Sohaib K. M. Abujayyab
 * Öğrenciler: Mahmoud M H Abed, Ahmad Shadab Nazari, Faizullah Faizy
 *
 * What this script does (run it in https://code.earthengine.google.com):
 *   1. Study area: İzmit district (ilçe) of Kocaeli. The script works on a rectangle around İzmit
 *      (with a ~10 km margin); the exact district boundary comes from OpenStreetMap in Python
 *      (src/s2_osm_download.py), so it does not depend on an old boundary dataset.
 *   2. A recent Sentinel-2 true-colour composite, with the list of image dates in the Console
 *      — write the first and last date in config.py (S2_DATES) for the report.
 *   3. Remote-sensing feature layers on one 50 m grid (UTM 35N). The spectral, built-up and
 *      built-up-change layers are the mean within 500 m of each cell (the neighbourhood of a parcel):
 *        elevation, slope, ndvi, ndbi, mndwi, viirs (night lights), landcover,
 *        built_share, built_change (2010→2020), in_aoi
 *      (dist_water is computed in Python from the landcover band: a distance transform here is the
 *       heaviest step and can make the export fail)
 *   4. Two exports to Google Drive (folder "Arsa_Izmit") → put both in data/layers/:
 *        Izmit_RS_Stack.tif   – the 10-band feature stack
 *        Izmit_S2_RGB.tif     – the true-colour image for the report
 *   The web application reads these files locally: it never calls Earth Engine.
 ******************************************************************************/

// ── 0. SETTINGS (keep SCALE equal to GRID_M in config.py) ────────────────────
var S2_START = '2026-06-01', S2_END = '2026-09-30';   // recent, mostly cloud-free summer
var VIIRS_START = '2025-01-01', VIIRS_END = '2026-01-01';
var CRS = 'EPSG:32635';        // UTM zone 35N (metres)
var SCALE = 50;                // grid of the feature layers (m)
var RADIUS = 500;              // neighbourhood radius for the means (m)
var FOLDER = 'Arsa_Izmit';

// rectangle = config.BBOX in Python (İzmit + margin): lon_min, lat_min, lon_max, lat_max
var REGION = ee.Geometry.Rectangle([29.70, 40.65, 30.30, 41.05], null, false);
Map.centerObject(REGION, 10);

function toGrid(img, reducer) {             // average (or mode) of the fine pixels in each 50 m cell
  return img.reduceResolution({reducer: reducer || ee.Reducer.mean(), maxPixels: 1024})
            .reproject({crs: CRS, scale: SCALE});
}
function around(img) {                       // mean within RADIUS around each cell
  return img.focal_mean({radius: RADIUS, kernelType: 'circle', units: 'meters'})
            .reproject({crs: CRS, scale: SCALE});
}

// ── 1. SENTINEL-2 (recent composite + image dates) ───────────────────────────
function maskS2(img) {                       // keep vegetation, bare soil, water, unclassified
  var scl = img.select('SCL');
  var ok = scl.eq(4).or(scl.eq(5)).or(scl.eq(6)).or(scl.eq(7));
  return img.updateMask(ok);
}
var s2c = ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')
  .filterBounds(REGION).filterDate(S2_START, S2_END)
  .filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', 20))
  .map(maskS2);
// a composite has no native projection: give it the 10 m projection of a Sentinel-2 band,
// otherwise reduceResolution() below would average 1-degree pixels
var s2 = s2c.median().setDefaultProjection(s2c.first().select('B4').projection()).clip(REGION);
var dates = s2c.aggregate_array('system:time_start')
  .map(function (t) { return ee.Date(t).format('YYYY-MM-dd'); }).distinct().sort();
print('Sentinel-2 images used:', s2c.size());
print('Image dates (write the first and last date in config.py → S2_DATES):', dates);
print('First date:', dates.get(0), 'Last date:', dates.get(-1));

var rgbVis = {bands: ['B4', 'B3', 'B2'], min: 0, max: 2500};
Map.addLayer(s2, rgbVis, 'Sentinel-2 RGB ' + S2_START + ' – ' + S2_END);

var ndvi  = around(toGrid(s2.normalizedDifference(['B8', 'B4']))).rename('ndvi');
var ndbi  = around(toGrid(s2.normalizedDifference(['B11', 'B8']))).rename('ndbi');
var mndwi = around(toGrid(s2.normalizedDifference(['B3', 'B11']))).rename('mndwi');

// ── 2. NIGHT LIGHTS (VIIRS, ~460 m) ──────────────────────────────────────────
var viirsCol = ee.ImageCollection('NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG')
  .filterDate(VIIRS_START, VIIRS_END).select('avg_rad');
print('VIIRS monthly images used (should be about 12):', viirsCol.size());
var viirs = viirsCol.median().setDefaultProjection(viirsCol.first().projection())
  .resample('bilinear').reproject({crs: CRS, scale: SCALE}).rename('viirs');

// ── 3. TERRAIN (SRTM 30 m) ───────────────────────────────────────────────────
var dem = ee.Image('USGS/SRTMGL1_003').select('elevation');
var elevation = toGrid(dem).rename('elevation');
var slope = toGrid(ee.Terrain.slope(dem)).rename('slope');

// ── 4. LAND COVER, BUILT-UP SHARE, BUILT-UP CHANGE, WATER ────────────────────
var wc = ee.ImageCollection('ESA/WorldCover/v200').first().select('Map');      // 2021, 10 m
var landcover = toGrid(wc, ee.Reducer.mode()).rename('landcover');            // ESA class code
var builtShare = around(toGrid(wc.eq(50))).multiply(100).rename('built_share');   // % built-up

// GHSL built-up surface (m² per 100 m cell) — change 2010 → 2020 in % of the cell
var b2010 = ee.Image('JRC/GHSL/P2023A/GHS_BUILT_S/2010').select('built_surface');
var b2020 = ee.Image('JRC/GHSL/P2023A/GHS_BUILT_S/2020').select('built_surface');
var builtChange = around(b2020.subtract(b2010).divide(100).reproject({crs: CRS, scale: SCALE}))
  .rename('built_change');                                                     // percentage points


// in_aoi: 1 on the whole rectangle here; Python replaces it with the İzmit boundary from OSM
var inAoi = ee.Image.constant(1).reproject({crs: CRS, scale: SCALE}).rename('in_aoi');

// ── 5. STACK + EXPORTS ───────────────────────────────────────────────────────
var stack = ee.Image.cat([elevation, slope, ndvi, ndbi, mndwi, viirs, landcover,
                          builtShare, builtChange, inAoi])
  .toFloat().unmask(-9999).clip(REGION);
print('Feature stack bands (10):', stack.bandNames());

Map.addLayer(ndvi, {min: 0, max: 0.8, palette: ['white', 'green']}, 'NDVI (500 m mean)', false);
Map.addLayer(builtShare, {min: 0, max: 80, palette: ['white', 'red']}, 'Built-up share %', false);
Map.addLayer(viirs, {min: 0, max: 40, palette: ['black', 'yellow']}, 'VIIRS night lights', false);
Map.addLayer(ee.Image().paint(REGION, 0, 2), {palette: ['yellow']}, 'Region (İzmit + margin)');

Export.image.toDrive({
  image: stack, description: 'Izmit_RS_Stack', folder: FOLDER, fileNamePrefix: 'Izmit_RS_Stack',
  region: REGION, crs: CRS, scale: SCALE, maxPixels: 1e10, fileFormat: 'GeoTIFF'
});
Export.image.toDrive({
  image: s2.visualize(rgbVis), description: 'Izmit_S2_RGB', folder: FOLDER,
  fileNamePrefix: 'Izmit_S2_RGB', region: REGION, crs: CRS, scale: 20, maxPixels: 1e10
});
// Tasks tab → RUN both exports. Download them from Drive into data/layers/.
