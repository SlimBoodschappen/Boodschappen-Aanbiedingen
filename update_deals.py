import json
import urllib.request
import urllib.parse
from datetime import datetime, timezone

# Producten die automatisch elke dag gecontroleerd worden
ZOEKTERMEN = [
    "melk", "brood", "eieren", "bananen", "appels", "koffie", "thee",
    "kipfilet", "gehakt", "zalm", "kaas", "kwark", "yoghurt", "boter",
    "aardappelen", "rijst", "pasta", "tomaten", "komkommer", "ui",
    "wc-papier", "wasmiddel", "vaatwastabletten", "chips", "cola"
]

def haal_ah_bonus(zoekterm):
    url = (
        "https://www.ah.nl/zoeken/api/products/search"
        f"?query={urllib.parse.quote(zoekterm)}&size=10&properties=bonus"
    )
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/json"
        }
    )
    hits = []
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            cards = data.get("cards", [])
            for card in cards:
                for p in card.get("products", []):
                    title = p.get("title")
                    if not title:
                        continue
                    labels = []
                    shield = p.get("shield") or {}
                    if shield.get("text"):
                        labels.append(str(shield["text"]))
                    for dl in p.get("discountLabels") or []:
                        if dl.get("defaultDescription"):
                            labels.append(str(dl["defaultDescription"]))
                    price = p.get("price") or {}
                    hits.append({
                        "store": "Albert Heijn",
                        "storeId": "ah",
                        "product": title,
                        "label": " • ".join(labels) if labels else "Bonusaanbieding",
                        "price": price.get("now"),
                        "was": price.get("was"),
                        "url": f"https://www.ah.nl{p['link']}" if p.get("link") else f"https://www.ah.nl/zoeken?query={urllib.parse.quote(zoekterm)}&tags=bonus"
                    })
                    if len(hits) >= 3:
                        return hits
    except Exception as e:
        print(f"Fout bij {zoekterm}: {e}")
    return hits

def main():
    resultaat = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "items": {}
    }
    for term in ZOEKTERMEN:
        resultaat["items"][term.lower()] = haal_ah_bonus(term)

    with open("aanbiedingen.json", "w", encoding="utf-8") as f:
        json.dump(resultaat, f, ensure_ascii=False, indent=2)
    print("aanbiedingen.json bijgewerkt.")

if __name__ == "__main__":
    main()
