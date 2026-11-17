import logging

from app.services.digest import run_digest

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("digest_worker")

if __name__ == "__main__":
    logger.info("Sending the daily new-listings digest...")
    result = run_digest()
    logger.info("Digest finished: %s", result)
