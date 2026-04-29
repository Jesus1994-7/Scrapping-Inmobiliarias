"""
Scheduler periódico con APScheduler.
"""
import logging
import os

from apscheduler.schedulers.background import BackgroundScheduler

from app.scrape_engine import run_all_scrapers
from app.email_service import send_alert

logger = logging.getLogger(__name__)

SCRAPE_INTERVAL_MINUTES = int(os.getenv("SCRAPE_INTERVAL_MINUTES", "360"))


def scheduled_job():
    logger.info("=== Scraping automático iniciado ===")
    summary = run_all_scrapers()

    all_new = []
    all_changed = []
    for source_data in summary.values():
        all_new.extend(source_data.get("new_props", []))
        all_changed.extend(source_data.get("changed_props", []))

    if all_new or all_changed:
        send_alert(all_new, all_changed)

    logger.info("=== Scraping automático finalizado ===")


def start_scheduler() -> BackgroundScheduler:
    scheduler = BackgroundScheduler()
    scheduler.add_job(
        scheduled_job,
        trigger="interval",
        minutes=SCRAPE_INTERVAL_MINUTES,
        id="scrape_job",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Scheduler iniciado — intervalo: %d minutos.", SCRAPE_INTERVAL_MINUTES)
    return scheduler
