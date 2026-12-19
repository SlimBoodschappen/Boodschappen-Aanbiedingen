import json
import re
from datetime import datetime, timezone
from urllib.parse import quote
import requests
from bs4 import BeautifulSoup

# Lijst met producten die je elke nacht wilt controleren (voeg gerust toe!)
PRODUCTEN = [
    "melk", "halfvolle melk", "brood", "volkorenbrood", "eieren", "bananen",
    "appels", "kipfilet", "gehakt", "rundergehakt", "zalmfilet", "koffie",
    "thee", "wc-papier", "wasmiddel", "kwark", "yoghurt", "hüttenkäse",
    "kaas", "boter", "pasta", "rijst", "havermout", "olijfolie",
    "blauwe bessen", "aardbeien", "tomaten", "komkommer", "uien",
    "aardappelen", "broccoli", "spinazie", "sardines", "tonijn"
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "nl-NL,nl;q=0.9",
}

def scrape_voordeelmuis(query):
    url = f"https://www.voordeelmuis.nl/search.php?q={quote(query)}"
    hits = []
    try:
        r = requests.get(url, headers=HEADERS, timeout=12)
        if r.status_code != 200:
            return hits
        soup = BeautifulSoup(r.text, "html.parser")
        seen = set()

        for a in soup.select('a[href*="/aanbieding/"]'):
            href = a.get("href", "")
            if not href or href in seen:
                continue
            seen.add(href)

            row = a.find_parent(["tr", "div", "li"]) or a.parent
            txt = " ".join(row.get_text(" ", strip=True).split()) if row else a.get_text(strip=True)

            # Prijs zoeken (bijv. € 1,99 of 1.99)
            m_price = re.search(r"€\s*(\d+[.,]\d{2})", txt) or re.search(r"\b(\d+[.,]\d{2})\b", txt)
            price = float(m_price.group(1).replace(",", ".")) if m_price else None

            # Winkel herkennen
            m_store = re.search(
                r"(Albert Heijn|Jumbo|Lidl|Aldi|Plus|Poiesz|Dirk|Hoogvliet|Vomar|Dekamarkt|Kruidvat|Etos|Action)",
                txt, re.IGNORECASE
            )
            store = m_store.group(1) if m_store else "Voordeelmuis"

            title = a.get_text(" ", strip=True) or txt[:60]
            full_url = href if href.startswith("http") else f"https://www.voordeelmuis.nl/{href.lstrip('/')}"

            hits.append({
                "store": store,
                "storeId": "vm",
                "source": "Voordeelmuis",
                "product": title[:80],
                "unitSize": "",
                "label": "Via Voordeelmuis",
                "price": price,
                "was": None,
                "url": full_url,
            })
            if len(hits) >= 4:
                break
    except Exception as e:
        print(f"Fout bij '{query}': {e}")
    return hits

def main():
    items = {}
    for prod in PRODUCTEN:
        key = prod.lower().strip()
        print(f"Zoeken naar: {key}...")
        items[key] = scrape_voordeelmuis(key)
        # Sorteer goedkoopste eerst
        items[key].sort(key=lambda x: x["price"] if isinstance(x["price"], (int, float)) else 9999)

    output = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "items": items,
    }

    with open("aanbiedingen.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print("Klaar! aanbiedingen.json opgeslagen.")

if __name__ == "__main__":
    main()
