import os
import spacy
from pymongo import MongoClient
from dotenv import load_dotenv, find_dotenv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(find_dotenv(usecwd=False) or os.path.join(ROOT, ".env"))

MONGO_URI        = os.getenv("MONGO_URI")
MONGO_DB         = os.getenv("MONGO_DB")
MONGO_COLLECTION = os.getenv("MONGO_COLLECTION")

# Load the small English model (fast, good enough for names + locations)
# Run once before first use: python -m spacy download en_core_web_sm
nlp = spacy.load("en_core_web_sm")


#NER 

def extract_entities(text: str) -> dict:
    """Return a dict of entity lists keyed by label."""
    doc = nlp(text)
    entities = {"PERSON": [], "GPE": [], "ORG": [], "OTHER": []}

    for ent in doc.ents:
        if ent.label_ in entities:
            entities[ent.label_].append(ent.text)
        else:
            entities["OTHER"].append(ent.text)

    # Deduplicate while preserving order
    return {k: list(dict.fromkeys(v)) for k, v in entities.items()}


#KEYWORD EXTRACTION

def extract_keywords(text: str) -> list[str]:
    """
    Return meaningful noun chunks that are NOT already named entities.
    Filters out very short or stop-word-only chunks.
    """
    doc = nlp(text)
    named_entity_texts = {ent.text.lower() for ent in doc.ents}

    keywords = []
    for chunk in doc.noun_chunks:
        chunk_text = chunk.text.strip()
        if (
            chunk_text.lower() not in named_entity_texts
            and len(chunk_text) > 3
            and not chunk.root.is_stop
        ):
            keywords.append(chunk_text)

    return list(dict.fromkeys(keywords))


#RELATION DETECTION

def extract_relations(text: str) -> list[dict]:
    """
    Extract simple (subject, verb, object) triples.
    Only keeps triples where both subject and object are PERSON entities,
    which gives us meaningful graph edges later.
    """
    doc = nlp(text)
    person_names = {ent.text.lower() for ent in doc.ents if ent.label_ == "PERSON"}

    relations = []
    for token in doc:
        if token.pos_ != "VERB":
            continue

        subjects = [
            child.text for child in token.children
            if child.dep_ in ("nsubj", "nsubjpass")
            and child.text.lower() in person_names
        ]
        objects = [
            child.text for child in token.children
            if child.dep_ in ("dobj", "pobj", "attr")
            and child.text.lower() in person_names
        ]

        for subj in subjects:
            for obj in objects:
                relations.append({
                    "subject": subj,
                    "verb":    token.lemma_,
                    "object":  obj
                })

    return relations


#MAIN

def process_all() -> None:
    client = MongoClient(MONGO_URI)
    col    = client[MONGO_DB][MONGO_COLLECTION]

    docs = list(col.find({"nlp_processed": False}))
    print(f"[nlp] Processing {len(docs)} documents...")

    for doc in docs:
        description = doc.get("description", "")

        entities  = extract_entities(description)
        keywords  = extract_keywords(description)
        relations = extract_relations(description)

        col.update_one(
            {"_id": doc["_id"]},
            {"$set": {
                "entities":      entities,
                "keywords":      keywords,
                "relations":     relations,
                "nlp_processed": True
            }}
        )

        people = entities.get("PERSON", [])
        print(f"  [{doc['title']}]  persons={people}  relations={len(relations)}")

    print(f"[nlp] Done. {len(docs)} documents enriched.")
    client.close()


if __name__ == "__main__":
    process_all()