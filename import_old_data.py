import csv
import sys

from src.db import Database

db = Database()
deltas: dict[int, int] = {}

with open(sys.argv[1], newline="") as f:
    for row in csv.DictReader(f):
        uid = int(row["user_id"])
        deltas[uid] = deltas.get(uid, 0) + int(row["seconds"])

db.add_vc_times(deltas)
print(f"Imported {len(deltas)} users, {sum(deltas.values())} seconds total")
db.close()
