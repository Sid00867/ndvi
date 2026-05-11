import glob
from src.postprocess.visualize import geotiff_to_png
from src.postprocess.stats import aggregate_stats

tifs = glob.glob('data/outputs/geotiffs/*.tif')
print(f"Found {len(tifs)} GeoTIFFs")

for f in tifs:
    out = f.replace('geotiffs', 'pngs').replace('.tif', '.png')
    geotiff_to_png(f, out)
    print(f"Generated PNG: {out}")

stats = aggregate_stats('data/outputs/geotiffs')
print(stats)