import json
from pathlib import Path

path = Path("data/raw/orange/akama_be_connect.json")

data = json.loads(path.read_text(encoding="utf-8"))

product = data.get("data", {}).get("product", {})

print("PRODUIT :", product.get("info", {}).get("name"))

for variant in product.get("variants", []):
    name = variant.get("name", "")

    if any(
        key in name.lower()
        for key in [
            "akama fun",
            "akama full",
            "akama plus",
            "akama up",
            "akama go+",
            "akama go"
        ]
    ):
        print("\nOFFRE :", name)
        print(json.dumps(variant, ensure_ascii=False, indent=2))