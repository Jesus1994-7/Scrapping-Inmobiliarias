"""
Scraper para bienesyraices.es (plataforma InmoPC).

URLS confirmadas en producción (28 abril 2026):
  Listado Elda: index.php?areas=12370_id&buscador=1&idio=1
  Paginación:   &pag=2, &pag=3, &pag=4
  areas=12370_id → código de municipio de Elda en bienesyraices.es

Toda la lógica de extracción está en InmoPCScraper (inmopc.py).
Aquí solo se configura la URL y el número de páginas.
"""
from app.scrapers.inmopc import InmoPCScraper

BASE = "https://www.bienesyraices.es"
_SEARCH = f"{BASE}/index.php?areas=12370_id&buscador=1&idio=1"
TOTAL_PAGES = 4  # ~40 propiedades ÷ 12 por página


class BienesYRaicesScraper(InmoPCScraper):
    SOURCE_NAME = "bienesyraices.es"
    BASE_URL = BASE
    LISTING_URLS = [_SEARCH] + [f"{_SEARCH}&pag={p}" for p in range(2, TOTAL_PAGES + 1)]


if __name__ == "__main__":
    import json
    results = BienesYRaicesScraper().scrape()
    print(json.dumps(results[:3], ensure_ascii=False, indent=2))
    print(f"\nTotal: {len(results)}")
