"""Seed script: build the database from schema.sql and load synthetic data.

Run:  python seed.py           (keeps an existing database, upserts data)
      python seed.py --reset   (deletes the database file first)
"""
import argparse
import logging

import config
import generate_data
from db import get_connection, init_schema
from etl import run_etl

logger = logging.getLogger("seed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset", action="store_true",
                        help="delete the database before seeding")
    args = parser.parse_args()

    config.setup_logging("seed")
    if args.reset and config.DB_PATH.exists():
        config.DB_PATH.unlink()
        logger.info("Deleted old database %s", config.DB_PATH.name)

    counts = generate_data.generate()
    logger.info("Generated raw files: %s", counts)

    conn = get_connection()
    try:
        init_schema(conn)
        result = run_etl(conn)
    finally:
        conn.close()

    total = sum(result["counts"].values())
    print(f"\nDatabase ready at {config.DB_PATH} with {total:,} rows:")
    for table, n in result["counts"].items():
        print(f"  {table:<11} {n:>6,}")


if __name__ == "__main__":
    main()
