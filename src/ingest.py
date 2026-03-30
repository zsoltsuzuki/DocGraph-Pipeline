import os
import pandas as pd
from pymongo import MongoClient
from dotenv import load_dotenv, find_dotenv
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(find_dotenv(usecwd=False) or os.path.join(ROOT, ".env"))

MONGO_URI        = os.getenv("MONGO_URI")
MONGO_DB         = os.getenv("MONGO_DB")
MONGO_COLLECTION = os.getenv("MONGO_COLLECTION")


def ingest_csv(csv_path: str) -> None:
    client = MongoClient(MONGO_URI)
    db     = client[MONGO_DB]
    col    = db[MONGO_COLLECTION]

    # Drop previous run so the pipeline is idempotent
    col.drop()
    print(f"[ingest] Collection '{MONGO_COLLECTION}' cleared.")

    df = pd.read_csv(csv_path)
    documents = []

    for _, row in df.iterrows():
        doc = row.to_dict()
        doc["ingested_at"] = datetime.now(timezone.utc).isoformat()
        doc["nlp_processed"] = False   # flag picked up by the next step
        documents.append(doc)

    result = col.insert_many(documents)
    print(f"[ingest] Inserted {len(result.inserted_ids)} documents into MongoDB.")

    # Verify
    sample = col.find_one()
    print(f"[ingest] Sample document: {sample['title']} ({sample['year']})")

    client.close()


if __name__ == "__main__":
    csv_path = os.path.join(ROOT, "data", "movies.csv")
    ingest_csv(csv_path)