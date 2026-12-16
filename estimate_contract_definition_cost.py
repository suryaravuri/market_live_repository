
import os
import databento as db

from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("DATABENTO_API_KEY")

if not api_key:
    raise RuntimeError("DATABENTO_API_KEY is missing")

client = db.Historical(key=api_key)

SYMBOLS = [
    "ES.c.0", "MES.c.0",
    "NQ.c.0", "MNQ.c.0",
    "YM.c.0", "MYM.c.0",
    "RTY.c.0", "M2K.c.0",
    "GC.n.0", "MGC.v.0",
    "SI.n.0", "SIL.n.0",
    "CL.c.0", "MCL.c.0",
    "NG.c.0", "MNG.c.0",
]

START = "2025-12-01"
END = "2026-12-05"

for schema in ["definition", "statistics"]:
    try:
        cost = client.metadata.get_cost(
            dataset="GLBX.MDP3",
            symbols=SYMBOLS,
            stype_in="continuous",
            schema=schema,
            start=START,
            end=END,
        )

        print(
            f"{schema:15} "
            f"Estimated cost: ${float(cost):.6f}"
        )

    except Exception as exc:
        print(f"{schema}: ERROR - {exc}")

print("Estimation completed. No data downloaded.")
