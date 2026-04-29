"""
Scraper para fincasjuanjo.es
==============================
Plataforma: WordPress + plugin inmobiliario custom.
Estrategia: requests + BeautifulSoup sobre HTML estático.
  - El filtro ?city=37999 pre-filtra Elda server-side (no requiere AJAX).
  - No hay paginación: todas las propiedades de Elda caben en una página.

URLS analizadas en producción (28 abril 2026):
  Listado Elda:  https://fincasjuanjo.es/buscar/?city=37999  (sin paginación)
  Ficha:         https://fincasjuanjo.es/vivienda/{id}/
  Elda city ID:  37999

SELECTORES confirmados con accessibility tree:
  Cards listado → <a href="/vivienda/{id}"> dentro de contenedores <div>/<article>
  Título ficha  → <h1> (primer heading del <main>)
  Precio        → heading con símbolo "€" (ej. "95.000€")
  Estado        → heading "En venta" / "En alquiler"
  Ciudad/Zona   → pares label+valor en la ficha (ej. "Ciudad: Elda")
  Habitaciones  → lista con iconos antes del precio (en card y en ficha)
  Baños         → ídem
  m²            → ídem
  Descripción   → párrafos de texto bajo el título secundario
"""

import re
from typing import Dict, List, Optional

from bs4 import BeautifulSoup

from app.scrapers.base import BaseScraper

BASE = "https://fincasjuanjo.es"
ELDA_LISTING = f"{BASE}/buscar/?city=37999"


class FincasJuanjoScraper(BaseScraper):
    SOURCE_NAME = "fincasjuanjo.es"
    BASE_URL = BASE

    def get_listing_urls(self) -> List[str]:
        """Una sola página con todas las propiedades de Elda."""
        return [ELDA_LISTING]

    def get_property_links(self, soup: BeautifulSoup, listing_url: str) -> List[str]:
        """
        Las fichas tienen URLs del tipo /vivienda/{id}.
        Cada tarjeta es un <div>/<article> con un <a> enlazando a la ficha.
        """
        links: List[str] = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if "/vivienda/" in href:
                links.append(self.absolute_url(href))
        return list(dict.fromkeys(links))

    def parse_property(self, soup: BeautifulSoup, url: str) -> Optional[Dict]:
        """
        Parsea la ficha de fincasjuanjo.es.

        Estructura confirmada (accessibility tree):
          main > h1 (título)
               > heading "X.XXX€" (precio)
               > heading "En venta"/"En alquiler" (estado)
               > list (habitaciones)
               > list (baños)
               > list (m²)
               > generic "Ciudad:" + generic "Elda"
               > generic "Zona:" + generic "San francisco"
               > párrafos de descripción
        """
        main = soup.find("main") or soup

        # ── Título ─────────────────────────────────────────────────────
        h1 = main.find("h1")
        title = h1.get_text(strip=True) if h1 else None
        if not title:
            og = soup.find("meta", property="og:title")
            title = og["content"].replace("Fincas Juanjo - ", "").strip() if og else None
        if not title:
            return None

        # ── Precio ─────────────────────────────────────────────────────
        # El precio es un heading que contiene "€" (ej. "95.000€", "850€/mes")
        price = None
        for tag in main.find_all(re.compile(r"^h[1-6]$")):
            text = tag.get_text(strip=True)
            if "€" in text and len(text) < 30:
                price = self.clean_price(text)
                if price and price >= 1000:
                    break

        # ── Tipo de operación y tipo de propiedad ──────────────────────
        property_type = self._find_detail_value(main, "Tipo de propiedad")
        operation_type = self._find_detail_value(main, "Tipo operación") or \
                         self._find_heading_value(main, ["En venta", "En alquiler",
                                                          "en venta", "en alquiler"])

        # ── Ciudad y zona → dirección ─────────────────────────────────
        city = self._find_detail_value(main, "Ciudad")
        zone = self._find_detail_value(main, "Zona")
        address = f"{city} - {zone}" if city and zone else city or zone

        # ── Habitaciones, baños, m² ────────────────────────────────────
        rooms = None
        bathrooms = None
        area_m2 = None

        # Busca el bloque de características rápidas (iconos + números)
        page_text = main.get_text(" ")
        m = re.search(r"(\d+)\s*(?:hab(?:itacion)?(?:es)?|dormitorio(?:s)?)", page_text, re.I)
        if m:
            rooms = int(m.group(1))

        m = re.search(r"(\d+)\s*(?:ba[ñn]o(?:s)?|aseo(?:s)?)", page_text, re.I)
        if m:
            bathrooms = int(m.group(1))

        # Superficie construida preferida; si no, útil
        m = re.search(r"Superficie\s+Construida[:\s]+(\d+)", page_text, re.I)
        if not m:
            m = re.search(r"Superficie\s+[ÚU]til[:\s]+(\d+)", page_text, re.I)
        if not m:
            m = re.search(r"(\d+)\s*m[²2]", page_text, re.I)
        if m:
            area_m2 = float(m.group(1))

        # ── Descripción ────────────────────────────────────────────────
        desc_parts = []
        for p in main.find_all(["p", "div"], class_=False):
            t = p.get_text(strip=True)
            if len(t) > 60 and "€" not in t and "©" not in t:
                desc_parts.append(t)
                if len(desc_parts) >= 3:
                    break
        description = " ".join(desc_parts)[:800] if desc_parts else None

        # ── Imagen principal ───────────────────────────────────────────
        image_url = self._find_main_image(soup)

        return {
            "title": title,
            "address": address,
            "price": price,
            "area_m2": area_m2,
            "rooms": rooms,
            "bathrooms": bathrooms,
            "property_type": property_type,
            "description": description,
            "image_url": image_url,
        }

    # ------------------------------------------------------------------
    # Helpers privados
    # ------------------------------------------------------------------

    def _find_detail_value(self, container, label: str) -> Optional[str]:
        """
        Busca un par 'Label: Valor' en el HTML.
        La estructura es dos elementos hermanos consecutivos:
          <div/span/p>Label:</div>  <div/span/p>Valor</div>
        """
        text_nodes = container.find_all(string=re.compile(rf"\b{re.escape(label)}\b", re.I))
        for node in text_nodes:
            parent = node.parent
            if parent:
                sibling = parent.find_next_sibling()
                if sibling:
                    val = sibling.get_text(strip=True)
                    if val and len(val) < 60:
                        return val
                # Alternativa: el valor está en el mismo elemento (label: valor)
                full = parent.get_text(strip=True)
                m = re.search(rf"{re.escape(label)}\s*:\s*(.+)", full, re.I)
                if m:
                    return m.group(1).strip()
        return None

    def _find_heading_value(self, container, candidates: list) -> Optional[str]:
        """Busca uno de los candidatos como texto de heading."""
        for tag in container.find_all(re.compile(r"^h[1-6]$")):
            t = tag.get_text(strip=True)
            if t in candidates:
                return t
        return None

    def _find_main_image(self, soup: BeautifulSoup) -> Optional[str]:
        og = soup.find("meta", property="og:image")
        if og and og.get("content"):
            return og["content"]
        for img in soup.find_all("img", src=True):
            src = img.get("src", "")
            if any(skip in src.lower() for skip in ["logo", "icon", "thumb", "pixel"]):
                continue
            if src.startswith("http") or src.startswith("/"):
                return self.absolute_url(src)
        return None


if __name__ == "__main__":
    import json
    scraper = FincasJuanjoScraper()
    results = scraper.scrape()
    print(json.dumps(results[:3], ensure_ascii=False, indent=2))
    print(f"\nTotal propiedades encontradas: {len(results)}")
