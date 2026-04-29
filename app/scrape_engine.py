"""
Motor de scraping — orquesta todos los scrapers y persiste en BD.

Filtro de precios:
  PRICE_MIN / PRICE_MAX (variables de entorno, en €)
  Las propiedades cuyo precio quede fuera de ese rango se descartan
  ANTES de insertarlas en la base de datos.
  Dejar en blanco (o a 0) para no aplicar límite inferior/superior.
"""
import logging
import os
from datetime import datetime
from typing import List, Optional

from app.database import SessionLocal
from app.models import Property, PriceHistory, ScrapeLog, Settings
from app.scrapers.bienesyraices import BienesYRaicesScraper
from app.scrapers.fincasjuanjo import FincasJuanjoScraper
from app.scrapers.novacasaelda import NovaCasaEldaScraper

logger = logging.getLogger(__name__)

# ── Scrapers activos ────────────────────────────────────────────────────
ALL_SCRAPERS = [
    BienesYRaicesScraper(),
    FincasJuanjoScraper(),
    NovaCasaEldaScraper(),
]

# ── Filtro de precios ───────────────────────────────────────────────────
def _get_price_limits():
    """Lee PRICE_MIN y PRICE_MAX de la BD (con fallback al .env)."""
    db = SessionLocal()
    try:
        min_setting = db.query(Settings).filter_by(key="price_min").first()
        max_setting = db.query(Settings).filter_by(key="price_max").first()
        raw_min = (min_setting.value if min_setting else None) or os.getenv("PRICE_MIN", "")
        raw_max = (max_setting.value if max_setting else None) or os.getenv("PRICE_MAX", "")
    finally:
        db.close()
    raw_min = (raw_min or "").strip()
    raw_max = (raw_max or "").strip()
    price_min = float(raw_min) if raw_min and float(raw_min) > 0 else None
    price_max = float(raw_max) if raw_max and float(raw_max) > 0 else None
    return price_min, price_max


def _within_price_range(price: Optional[float], price_min: Optional[float], price_max: Optional[float]) -> bool:
    """True si el precio está dentro del rango configurado (o si no hay precio/rango)."""
    if price is None:
        return True  # propiedades sin precio no se descartan por rango
    if price_min is not None and price < price_min:
        return False
    if price_max is not None and price > price_max:
        return False
    return True


# ── Persistencia ────────────────────────────────────────────────────────

def upsert_property(db, data: dict) -> tuple:
    """
    Inserta o actualiza una propiedad.
    Devuelve (is_new: bool, price_changed: bool, old_price: float|None).
    """
    prop = db.query(Property).filter_by(url=data["url"]).first()

    if prop is None:
        # Nueva propiedad
        prop = Property(
            external_id=data.get("external_id", ""),
            source=data.get("source", ""),
            url=data["url"],
            title=data.get("title"),
            address=data.get("address"),
            price=data.get("price"),
            area_m2=data.get("area_m2"),
            rooms=data.get("rooms"),
            bathrooms=data.get("bathrooms"),
            property_type=data.get("property_type"),
            operation_type=data.get("operation_type"),
            description=data.get("description"),
            image_url=data.get("image_url"),
            active=True,
        )
        db.add(prop)
        db.flush()

        if prop.price is not None:
            db.add(PriceHistory(property_id=prop.id, price=prop.price))

        return True, False, None

    else:
        # Propiedad existente — comprobar cambio de precio
        old_price = prop.price
        new_price = data.get("price")
        price_changed = (
            new_price is not None
            and old_price is not None
            and abs(new_price - old_price) > 1  # tolerancia de €1 por redondeo
        )

        # Actualizar campos
        prop.title = data.get("title") or prop.title
        prop.address = data.get("address") or prop.address
        prop.price = new_price if new_price is not None else prop.price
        prop.area_m2 = data.get("area_m2") or prop.area_m2
        prop.rooms = data.get("rooms") or prop.rooms
        prop.bathrooms = data.get("bathrooms") or prop.bathrooms
        prop.property_type = data.get("property_type") or prop.property_type
        prop.operation_type = data.get("operation_type") or prop.operation_type
        prop.description = data.get("description") or prop.description
        prop.image_url = data.get("image_url") or prop.image_url
        prop.active = True
        prop.updated_at = datetime.utcnow()

        if price_changed:
            db.add(PriceHistory(property_id=prop.id, price=new_price))

        return False, price_changed, old_price


# ── Runner principal ─────────────────────────────────────────────────────

def run_all_scrapers() -> dict:
    """
    Ejecuta todos los scrapers, aplica filtro de precios y persiste resultados.
    Devuelve un resumen con contadores por fuente.
    """
    price_min, price_max = _get_price_limits()
    if price_min or price_max:
        logger.info(
            "Filtro de precios activo: min=%s € / max=%s €",
            price_min or "—",
            price_max or "—",
        )

    summary = {}

    for scraper in ALL_SCRAPERS:
        log = ScrapeLog(source=scraper.SOURCE_NAME, started_at=datetime.utcnow())
        db = SessionLocal()
        try:
            raw_results = scraper.scrape()

            # ── Aplicar filtro de precios ──────────────────────────────
            filtered_out = 0
            results = []
            for r in raw_results:
                if _within_price_range(r.get("price"), price_min, price_max):
                    results.append(r)
                else:
                    filtered_out += 1

            if filtered_out:
                logger.info(
                    "[%s] %d propiedades descartadas por filtro de precios (<%s€ o >%s€).",
                    scraper.SOURCE_NAME, filtered_out, price_min, price_max,
                )

            # ── Persistir ─────────────────────────────────────────────
            new_count = 0
            changed_count = 0
            errors = 0
            new_props = []
            changed_props = []

            for data in results:
                try:
                    is_new, price_changed, old_price = upsert_property(db, data)
                    if is_new:
                        new_count += 1
                        new_props.append(data)
                    elif price_changed:
                        changed_count += 1
                        changed_props.append({**data, "old_price": old_price})
                except Exception as exc:
                    logger.error("[%s] Error upserting %s: %s", scraper.SOURCE_NAME, data.get("url"), exc)
                    errors += 1

            # Deshabilitar propiedades que ya no aparecen en el scraping
            if results:
                scraped_urls = {r["url"] for r in results}
                disabled = (
                    db.query(Property)
                    .filter(
                        Property.source == scraper.SOURCE_NAME,
                        Property.active == True,
                        ~Property.url.in_(scraped_urls),
                    )
                    .all()
                )
                for prop in disabled:
                    prop.active = False
                if disabled:
                    logger.info("[%s] %d propiedades deshabilitadas (ya no aparecen).", scraper.SOURCE_NAME, len(disabled))

            db.commit()

            log.finished_at = datetime.utcnow()
            log.new_count = new_count
            log.changed_count = changed_count
            log.total_count = len(results)
            log.error_count = errors
            db.add(log)
            db.commit()

            summary[scraper.SOURCE_NAME] = {
                "total": len(results),
                "filtered_out": filtered_out,
                "new": new_count,
                "changed": changed_count,
                "errors": errors,
                "new_props": new_props,
                "changed_props": changed_props,
            }

            logger.info(
                "[%s] Fin: %d total, %d nuevas, %d cambios, %d errores, %d fuera de rango.",
                scraper.SOURCE_NAME, len(results), new_count, changed_count, errors, filtered_out,
            )

        except Exception as exc:
            db.rollback()
            log.finished_at = datetime.utcnow()
            log.error_message = str(exc)
            db.add(log)
            db.commit()
            logger.error("[%s] Scrape fallido: %s", scraper.SOURCE_NAME, exc)
            summary[scraper.SOURCE_NAME] = {"error": str(exc)}
        finally:
            db.close()

    return summary


if __name__ == "__main__":
    import json
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s")
    result = run_all_scrapers()
    print(json.dumps({k: {ek: ev for ek, ev in v.items() if ek not in ("new_props", "changed_props")} for k, v in result.items()}, indent=2))
