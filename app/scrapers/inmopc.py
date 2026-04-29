"""
InmoPCScraper — clase base para portales que usan la plataforma InmoPC.
=======================================================================
Bienesyraices.es y novacasaelda.com usan exactamente la misma plataforma
(InmoPC / apinmo.com). Ambas embeben todos los datos de las propiedades en
un objeto JavaScript `listados.paginacion = {...}` en cada página de listado.

Esto permite extraer título, precio, m², hab., baños, imagen y URL sin
visitar fichas individuales — mucho más rápido y robusto.

Subclases concretas solo necesitan definir:
  SOURCE_NAME  → nombre para la BD y los logs
  BASE_URL     → dominio con protocolo ("https://www.ejemplo.com")
  LISTING_URLS → lista de URLs de listado paginadas (todas las páginas)

Estructura del JSON embebido (confirmada en ambos sitios, 28 abril 2026):
  "0"            → metadatos: {posicion, elementos, total}
  "1".."N"       → una propiedad por clave, con campos:
    tituloDefecto  título legible ("Piso en Elda - Zona Centro")
    precioinmo     precio de venta en € (número)
    precioalq      precio de alquiler mensual en € (número)
    keyacci        1=venta, 2=alquiler
    ciudad         municipio
    zona           barrio/zona
    nbtipo         tipo de propiedad ("Piso", "Casa", "Garaje"…)
    habitaciones   número de habitaciones (int)
    banyos         baños (int)
    aseos          aseos (int)
    m_cons         superficie construida (m²)
    m_uties        superficie útil (m²)
    fotoprincipalauto  URL imagen principal
    urlfichaauto   URL relativa de la ficha ej. "ficha/piso/elda/.../es/"
"""

import json
import logging
import re
from abc import ABC
from typing import Dict, List, Optional

from bs4 import BeautifulSoup

from app.scrapers.base import BaseScraper

logger = logging.getLogger(__name__)


class InmoPCScraper(BaseScraper, ABC):
    """
    Base para portales InmoPC.
    Las subclases deben declarar SOURCE_NAME, BASE_URL y LISTING_URLS.
    """

    # Lista de URLs de listado (todas las páginas).
    # Define esto en cada subclase.
    LISTING_URLS: List[str] = []

    # ── Interface de BaseScraper (mínima) ─────────────────────────────

    def get_listing_urls(self) -> List[str]:
        return self.LISTING_URLS

    def get_property_links(self, soup: BeautifulSoup, listing_url: str) -> List[str]:
        # No se usa — extraemos directamente del JSON embebido.
        return []

    def parse_property(self, soup: BeautifulSoup, url: str) -> Optional[Dict]:
        # No se usa — los datos vienen del JSON, no de fichas individuales.
        return None

    # ── Override de scrape() ──────────────────────────────────────────

    def scrape(self) -> List[Dict]:
        """
        Ciclo completo sin visitar fichas:
          1. Fetch cada página de listado
          2. Extrae listados.paginacion del HTML
          3. Construye dicts de propiedades
        """
        results: List[Dict] = []
        seen_urls: set = set()

        for listing_url in self.get_listing_urls():
            soup = self.fetch(listing_url)
            if soup is None:
                continue

            props = self._extract_from_json(soup, listing_url)
            for data in props:
                url = data.get("url", "")
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    results.append(data)

        logger.info("[%s] %d propiedades extraídas.", self.SOURCE_NAME, len(results))
        return results

    # ── Extracción del JSON embebido ──────────────────────────────────

    def _extract_from_json(self, soup: BeautifulSoup, listing_url: str) -> List[Dict]:
        """Extrae y parsea listados.paginacion del HTML."""
        html = str(soup)

        # Patrón: listados.paginacion = { ... };
        m = re.search(r'listados\.paginacion\s*=\s*(\{.*?\});\s*\n', html, re.DOTALL)
        if not m:
            m = re.search(r'listados\.paginacion\s*=\s*(\{.+\})', html, re.DOTALL)
        if not m:
            logger.warning("[%s] JSON embebido no encontrado en %s", self.SOURCE_NAME, listing_url)
            return []

        try:
            raw = json.loads(m.group(1))
        except json.JSONDecodeError as exc:
            logger.warning("[%s] Error parseando JSON de %s: %s", self.SOURCE_NAME, listing_url, exc)
            return []

        return [
            data for key, entry in raw.items()
            if key != "0" and isinstance(entry, dict)
            for data in [self._parse_entry(entry)]
            if data is not None
        ]

    def _parse_entry(self, entry: dict) -> Optional[Dict]:
        """Convierte una entrada del JSON en un dict de propiedad."""
        url_rel = entry.get("urlfichaauto", "")
        if not url_rel:
            return None
        url = f"{self.BASE_URL}/{url_rel.lstrip('/')}"

        # Título (limpiar <sup> y otras etiquetas HTML del tituloauto)
        title = entry.get("tituloDefecto") or re.sub(r'<[^>]+>', '', entry.get("tituloauto", "")).strip()
        if not title:
            return None

        # Tipo de operación
        keyacci = entry.get("keyacci", 1)
        operation_type = "En alquiler" if keyacci == 2 else "En venta"

        # Precio
        price = float(entry["precioalq"]) if keyacci == 2 else float(entry.get("precioinmo", 0))
        if price == 0:
            price = None

        # Dirección
        ciudad = (entry.get("ciudad") or "").strip()
        zona = (entry.get("zona") or "").strip()
        address = f"{ciudad} - {zona}" if ciudad and zona else ciudad or zona or None

        # Tipo de propiedad
        property_type = (entry.get("nbtipo") or "").strip() or None

        # Habitaciones
        rooms = int(entry.get("habitaciones", 0)) or None

        # Baños (baños + aseos)
        bathrooms = int(entry.get("banyos", 0)) + int(entry.get("aseos", 0)) or None

        # Superficie (construida preferida, si no útil)
        area_m2 = float(entry.get("m_cons") or entry.get("m_uties") or 0) or None

        # Imagen
        image_url = entry.get("fotoprincipalauto") or entry.get("foto") or None

        return {
            "url": url,
            "source": self.SOURCE_NAME,
            "external_id": self.generate_external_id(url),
            "title": title,
            "address": address,
            "price": price,
            "area_m2": area_m2,
            "rooms": rooms,
            "bathrooms": bathrooms,
            "property_type": property_type,
            "operation_type": operation_type,
            "description": None,
            "image_url": image_url,
        }
