"""
Genera un CSV di esempio con abbonati finti (dati generati con Faker),
nello stesso formato richiesto da seed_from_csv.py.

Uso:
    python scripts/generate_fake_subscribers_csv.py
"""
import csv
import random

from faker import Faker

fake = Faker("it_IT")

NOTES = [
    "Architetto", "Avvocato", "Dottore", "Dottoressa", "Professore",
    "Pianista", "Bancario", "Vigile", "Insegnante", "Ingegnere", "",
]

PAYMENT_METHODS = ["contanti", "bonifico", "carta"]

OUTPUT_PATH = "scripts/abbonamenti_esempio.csv"
NUM_ROWS = 60


def main():
    rows = []
    for ticket_number in range(1, NUM_ROWS + 1):
        first_name = fake.first_name()
        last_name = fake.last_name()
        phone = fake.numerify("3#########")
        is_paid = random.random() < 0.85
        rows.append({
            "ticket_number": ticket_number,
            "first_name": first_name,
            "last_name": last_name,
            "phone": phone,
            "year": 2025,
            "is_paid": is_paid,
            "payment_method": random.choice(PAYMENT_METHODS) if is_paid else "non_pagato",
            "assigned_at": "2024-01-01",
            "note": random.choice(NOTES),
        })

    with open(OUTPUT_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["ticket_number", "first_name", "last_name", "phone",
                        "year", "is_paid", "payment_method", "assigned_at", "note"],
            delimiter=";",
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"✅ Generati {NUM_ROWS} abbonati finti in {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
