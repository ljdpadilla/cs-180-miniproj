#!/usr/bin/env python3
import requests
import json
import unicodedata

URL = (
    "https://services.arcgis.com/yP8JAHhUybB6y4EL/"
    "ArcGIS/rest/services/"
    "Philippines_City_Municipality_Administrative_Boundary/"
    "FeatureServer/0/query"
)

# Geographic extent used ONLY to retrieve nearby features.
# This is not the geometry of the resulting cities.
BBOX = "120.85,14.30,121.20,14.85"

LGUS = {
    "caloocan": "Caloocan",
    "las pinas": "Las Piñas",
    "makati": "Makati",
    "malabon": "Malabon",
    "mandaluyong": "Mandaluyong",
    "manila": "Manila",
    "marikina": "Marikina",
    "muntinlupa": "Muntinlupa",
    "navotas": "Navotas",
    "paranaque": "Parañaque",
    "pasay": "Pasay",
    "pasig": "Pasig",
    "pateros": "Pateros",
    "quezon": "Quezon City",
    "san juan": "San Juan",
    "taguig": "Taguig",
    "valenzuela": "Valenzuela"
}


def normalize_name(name):
    name = unicodedata.normalize("NFKD", str(name or ""))
    name = "".join(c for c in name if not unicodedata.combining(c))
    name = name.lower().strip()

    if name.startswith("city of "):
        name = name[8:]

    if name.endswith(" city"):
        name = name[:-5]

    return " ".join(name.split())


# Request actual administrative polygons from ArcGIS.
params = {
    "where": "1=1",
    "geometry": BBOX,
    "geometryType": "esriGeometryEnvelope",
    "inSR": "4326",
    "spatialRel": "esriSpatialRelIntersects",
    "outFields": "*",
    "returnGeometry": "true",
    "outSR": "4326",
    "returnZ": "false",
    "returnM": "false",
    "f": "geojson"
}

response = requests.get(URL, params=params, timeout=120)
response.raise_for_status()

data = response.json()

if "error" in data:
    raise RuntimeError(data["error"])

if data.get("type") != "FeatureCollection":
    raise RuntimeError("ArcGIS did not return a GeoJSON FeatureCollection.")

features = []
found = set()

for feature in data.get("features", []):
    properties = feature.get("properties", {})
    geometry = feature.get("geometry")

    if not geometry:
        continue

    # Read the administrative name from the source attributes.
    source_name = properties.get("CITYMUN") or properties.get("OLD_NAME")
    normalized = normalize_name(source_name)

    if normalized not in LGUS:
        continue

    # Avoid duplicate features.
    if normalized in found:
        continue

    # Keep only actual polygon geometries.
    if geometry["type"] not in ["Polygon", "MultiPolygon"]:
        continue

    found.add(normalized)

    properties["name"] = LGUS[normalized]
    properties["admin_level"] = (
        "municipality" if normalized == "pateros" else "city"
    )

    features.append({
        "type": "Feature",
        "properties": properties,
        "geometry": geometry
    })


# Check whether all 17 LGUs were retrieved.
missing = set(LGUS.keys()) - found

if missing:
    raise RuntimeError(
        f"Missing LGUs: {sorted(missing)}. "
        "Check the source attributes or query extent."
    )

# Sort alphabetically.
features.sort(key=lambda f: f["properties"]["name"])

# Construct the final GeoJSON.
geojson = {
    "type": "FeatureCollection",
    "name": "Metro Manila LGU Administrative Boundaries",
    "features": features
}

# Export.
with open("metromanila_lgus.geojson", "w", encoding="utf-8") as file:
    json.dump(geojson, file, ensure_ascii=False)

print("Successfully generated metromanila_lgus.geojson")
print(f"Total LGUs: {len(features)}")
print("\nIncluded LGUs:")

for feature in features:
    print("-", feature["properties"]["name"])