"""
Scraper para novacasaelda.com (plataforma InmoPC).

URLS confirmadas en producción (28 abril 2026):
  Venta:    /venta/  +  ?pag=N&idio=1  (5 páginas, 58 propiedades)
  Alquiler: /alquiler/  +  ?pag=N&idio=1  (2 páginas, 15 propiedades)

Toda la lógica de extracción está en InmoPCScraper (inmopc.py).
Aquí solo se configura la URL y el número de páginas.
"""
from app.scrapers.inmopc import InmoPCScraper

BASE = "https://www.novacasaelda.com"
VENTA_PAGES = 5      # 58 propiedades ÷ 12 por página
ALQUILER_PAGES = 2   # 15 propiedades ÷ 12 por página

_venta = [f"{BASE}/venta/"] + [f"{BASE}/venta/?pag={p}&idio=1" for p in range(2, VENTA_PAGES + 1)]
_alquiler = [f"{BASE}/alquiler/"] + [f"{BASE}/alquiler/?pag={p}&idio=1" for p in range(2, ALQUILER_PAGES + 1)]


class NovaCasaEldaScraper(InmoPCScraper):
    SOURCE_NAME = "novacasaelda.com"
    BASE_URL = BASE
    LISTING_URLS = _venta + _alquiler


if __name__ == "__main__":
    import json
    results = NovaCasaEldaScraper().scrape()
    print(json.dumps(results[:3], ensure_ascii=False, indent=2))
    print(f"\nTotal: {len(results)}")
