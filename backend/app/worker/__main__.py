"""Startet den Worker: python -m app.worker [T-06]."""

import logging

from apscheduler.schedulers.blocking import BlockingScheduler

from app.config import einstellungen
from app.worker.jobs import jobs_registrieren


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    planer = BlockingScheduler(timezone=einstellungen().zeitzone)
    jobs_registrieren(planer)
    for job in planer.get_jobs():
        logging.getLogger("ecocan.worker").info("Job registriert: %s (%s)", job.id, job.name)
    try:
        planer.start()
    except (KeyboardInterrupt, SystemExit):
        pass


if __name__ == "__main__":
    main()
