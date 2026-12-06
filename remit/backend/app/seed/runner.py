from app.db import SessionLocal
from app.seed.data import reset_and_seed


def main() -> None:
    with SessionLocal() as db:
        counts = reset_and_seed(db)
        print(f"Seeded demo data: {counts}")


if __name__ == "__main__":
    main()

