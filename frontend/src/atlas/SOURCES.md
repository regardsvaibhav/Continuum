# Continuum India atlas

The client uses local assets. Pan, zoom and selection do not send positions to a map provider. Coordinates use Web Mercator with the origin at 60° E on the equator and 256 units per projected degree. SVG y increases southward.

* **States and union territories.** [LGD/BharatMaps, via DataMeet and ramSeraph](https://github.com/ramSeraph/indian_admin_boundaries/releases/tag/states), `LGD_States.parquet`, SHA-256 `b5be0db108c284d994e4fbf763ec34407a1155098206c61cce6dfcaffdda3813`. The source lists [CC0 with attribution requested](https://github.com/ramSeraph/indianopenmaps/blob/main/DATA_LICENSE.md). All 36 LGD state keys match the pilot catalog. Polygons are repaired, simplified together for consistent shared edges, and projected for regional display.
* **Nearby land and rivers.** [Natural Earth countries](https://www.naturalearthdata.com/downloads/10m-cultural-vectors/10m-admin-0-countries/) and [river centerlines](https://www.naturalearthdata.com/downloads/10m-physical-vectors/) at 1:10m, [public domain](https://www.naturalearthdata.com/about/terms-of-use/). Context is clipped and generalized. The LGD layer draws India.
* **Shaded relief.** [IGPP Earth Relief](https://www.generic-mapping-tools.org/remote-datasets/earth-relief.html) at six arc minutes, from SRTM15+ v2.7, [Tozer et al. 2019](https://doi.org/10.1029/2019EA000658). The alpha layer represents directional slope calculated from a reprojected elevation grid between 40° and 125° E. The relief fades out at facility scale.

State hubs, district stores and service sites follow the [pilot geography](../../../backend/continuum/synthetic/geography.json). The eight regional depots use illustrative city anchors. Their ordering and hub links follow [the synthetic lane generator](../../../backend/continuum/synthetic/network.py). Curves represent logical connections and animation indicates direction. Travel distance, position and vehicle speed cannot be inferred from these marks. The facilities layer uses only the current product's scoped transfer candidates and identifies closed lanes and proposed quantities separately.

## Rebuilding the cartography

The application bundles the generated `basemap.json` and `relief.png`. Rebuilding is optional. Download the four public files below to `infra/build/atlas-input/` using the indicated file names. The [builder](./rebuild.py) verifies their SHA-256 digests before processing. If an upstream dataset changes, review the coverage, licensing and LGD codes before repinning.

* [LGD_States.parquet](https://github.com/ramSeraph/indian_admin_boundaries/releases/download/states/LGD_States.parquet)
* [countries.zip](https://naturalearth.s3.amazonaws.com/10m_cultural/ne_10m_admin_0_countries.zip)
* [rivers.zip](https://naturalearth.s3.amazonaws.com/10m_physical/ne_10m_rivers_lake_centerlines.zip)
* [terrain.grd](https://oceania.generic-mapping-tools.org/server/earth/earth_relief/earth_relief_06m_g.grd)

Run from the repository root in a separate Python 3.11 environment.

```sh
python -m pip install shapely==2.2.0 pyshp==3.2.0 pyarrow h5py numpy scipy
python -B frontend/src/atlas/rebuild.py infra/build/atlas-input
```
