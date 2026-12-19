import json
import re
import urllib.request
import urllib.parse
from datetime import datetime, timezone
from bs4 import BeautifulSoup

# Producten die automatisch gecontroleerd worden
ZOEKTERMEN = [
    "melk", "brood", "eieren", "bananen", "appels", "koffie", "thee",
    "kipfilet", "gehakt", "zalm", "kaas", "kwark", "yoghurt", "boter",
    "aardappelen", "rijst", "pasta", "tomaten", "komkommer", "ui",
    "wc-papier", "wasmiddel", "vaatwastabletten", "chips", "cola"
]

DOEL_WINKELS = {
    "albert heijn": ("Albert Heijn", "ah"),
    "ah": ("Albert Heijn", "ah"),
    "jumbo": ("Jumbo", "jumbo"),
    "lidl": ("Lidl", "lidl"),
    "aldi": ("Aldi", "aldi"),
    "poiesz": ("Poiesz", "poiesz"),
}

HEADERS_JSON = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json, text/plain, */*"
}

HEADERS_HTML = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "nl-NL,nl;q=0.9,en;q=0.8",
}

def haal_json(url, timeout=15):
    req = urllib.request.Request(url, headers=HEADERS_JSON)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))

def haal_html(url, timeout=15):
    req = urllib.request.Request(url, headers=HEADERS_HTML)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")

def herken_winkel(tekst):
    low = (tekst or "").lower()
    for sleutel, info in DOEL_WINKELS.items():
        if sleutel in low:
            return info
    return None

# --- OPTIE A: Directe API's (AH & Jumbo) ---

def haal_ah_bonus(zoekterm):
    url = (
        "https://www.ah.nl/zoeken/api/products/search"
        f"?query={urllib.parse.quote(zoekterm)}&size=10&properties=bonus"
    )
    hits = []
    try:
        data = haal_json(url)
        for card in data.get("cards", []):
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
                if len(hits) >= 2:
                    return hits
    except Exception as e:
        print(f"[AH] Fout bij {zoekterm}: {e}")
    return hits

def haal_jumbo_aanbiedingen(zoekterm):
    url = (
        "https://mobileapi.jumbo.com/v17/search"
        f"?q={urllib.parse.quote(zoekterm)}&limit=10"
    )
    hits = []
    try:
        data = haal_json(url)
        items = data.get("products", {}).get("data", [])
        for p in items:
            promo = p.get("promotion")
            if not promo:
                continue
            prices = p.get("prices", {})
            now_price = (prices.get("promotionalPrice") or prices.get("price") or {}).get("amount")
            was_price = (prices.get("price") or {}).get("amount")
            hits.append({
                "store": "Jumbo",
                "storeId": "jumbo",
                "product": p.get("title", zoekterm),
                "label": promo.get("summary") or promo.get("title") or "Aanbieding",
                "price": round(now_price / 100, 2) if isinstance(now_price, (int, float)) else None,
                "was": round(was_price / 100, 2) if isinstance(was_price, (int, float)) else None,
                "url": f"https://www.jumbo.com/zoeken?searchTerms={urllib.parse.quote(zoekterm)}"
            })
            if len(hits) >= 2:
                return hits
    except Exception as e:
        print(f"[Jumbo] Fout bij {zoekterm}: {e}")
    return hits

# --- OPTIE B: Aggregator-site (voor Lidl, Aldi, Poiesz + aanvulling) ---

def zoek_via_aggregator(zoekterm, bestaande_winkels):
    q = urllib.parse.quote(zoekterm)
    url = f"https://www.supermarktscanner.nl/aanbiedingen/?q={q}"
    hits = []
    gezien = set()

    try:
        html = haal_html(url)
        soup = BeautifulSoup(html, "html.parser")

        for kaart in soup.select("article, .product, .deal, .offer, .card, li"):
            tekst = " ".join(kaart.get_text(" ", strip=True).split())
            if len(tekst) < 10 or len(tekst) > 350:
                continue

            winkel_info = herken_winkel(tekst)
            if not winkel_info:
                continue

            store_name, store_id = winkel_info
            # Sla winkels over waar we via de directe API al een resultaat voor hebben
            if store_id in bestaande_winkels:
                continue

            a_tag = kaart.find("a", href=True)
            href = a_tag["href"] if a_tag else url
            if href.startswith("/"):
                href = "https://www.supermarktscanner.nl" + href

            titel_el = kaart.find(["h2", "h3", "h4", "strong"])
            titel = titel_el.get_text(" ", strip=True) if titel_el else zoekterm.capitalize()

            prijzen = re.findall(r"€?\s*(\d+[.,]\d{2})", tekst)
            price = float(prijzen[0].replace(",", ".")) if prijzen else None
            was = float(prijzen[1].replace(",", ".")) if len(prijzen) > 1 else None

            actie_match = re.search(
                r"(1\s*\+\s*1\s*gratis|2e\s*halve\s*prijs|\d+%\s*korting|nu\s*€?\s*\d+[.,]\d{2}|voor\s*€?\s*\d+[.,]\d{2}|bonus|actie)",
                tekst,
                re.IGNORECASE,
            )
            label = actie_match.group(1) if actie_match else "Aanbieding"

            sleutel = (store_id, titel.lower())
            if sleutel in gezien:
                continue
            gezien.add(sleutel)

            hits.append({
                "store": store_name,
                "storeId": store_id,
                "product": titel[:80],
                "label": label,
                "price": price,
                "was": was,
                "url": href,
            })

            if len(hits) >= 4:
                break
    except Exception as e:
        print(f"[Aggregator] Fout bij {zoekterm}: {e}")

    return hits

# --- Vangnet: Directe zoeklinks per winkel ---

def vangnet_links(zoekterm, gevonden_winkels):
    q = urllib.parse.quote(zoekterm)
    alle_links = [
        ("ah", "Albert Heijn", f"https://www.ah.nl/zoeken?query={q}&tags=bonus", "Bekijk bonus"),
        ("jumbo", "Jumbo", f"https://www.jumbo.com/zoeken?searchTerms={q}", "Bekijk actie"),
        ("lidl", "Lidl", f"https://www.lidl.nl/c/zoeken?query={q}", "Bekijk actie"),
        ("aldi", "Aldi", f"https://www.aldi.nl/zoeken.html?query={q}", "Bekijk actie"),
        ("poiesz", "Poiesz", f"https://www.poiesz-supermarkten.nl/zoeken?q={q}", "Bekijk actie"),
    ]
    out = []
    for store_id, store_name, url, label in alle_links:
        if store_id not in gevonden_winkels:
            out.append({
                "store": store_name,
                "storeId": store_id,
                "product": f"Zoek {zoekterm} bij {store_name}",
                "label": label,
                "price": None,
                "was": None,
                "url": url,
            })
    return out

def main():
    resultaat = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "items": {},
    }

    for term in ZOEKTERMEN:
        alle_hits = []

        # 1. Directe API's
        alle_hits.extend(haal_ah_bonus(term))
        alle_hits.extend(haal_jumbo_aanbiedingen(term))
        gevonden = {h["storeId"] for h in alle_hits}

        # 2. Aggregator-site voor de overige winkels (Lidl, Aldi, Poiesz + evt. gemiste AH/Jumbo)
        agg_hits = zoek_via_aggregator(term, gevonden)
        alle_hits.extend(agg_hits)
        gevonden.update(h["storeId"] for h in agg_hits)

        # 3. Directe zoeklinks als vangnet voor winkels zonder live treffer
        alle_hits.extend(vangnet_links(term, gevonden))

        resultaat["items"][term.lower()] = alle_hits

    with open("aanbiedingen.json", "w", encoding="utf-8") as f:
        json.dump(resultaat, f, ensure_ascii=False, indent=2)
    print("aanbiedingen.json bijgewerkt (API's + aggregator + vangnetlinks).")

if __name__ == "__main__":
    main()
