import subprocess
import sys
import os
from dotenv import load_dotenv

base = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(base, ".env"))

# Pass the loaded env vars into every subprocess so .env path is never an issue
env = {**os.environ}

steps = [
    ("Step 1 — Ingest CSV into MongoDB",          "src/ingest.py"),
    ("Step 2 — NLP processing (NER, keywords, relations)", "src/nlp_processor.py"),
    ("Step 3 — Build Neo4j graph",                "src/graph_builder.py"),
    ("Step 4 — Query comparison demo",            "src/query_demo.py"),
]

base = os.path.dirname(os.path.abspath(__file__))

for label, script in steps:
    print(f"\n{'#'*60}")
    print(f"  {label}")
    print(f"{'#'*60}")
    result = subprocess.run(
        [sys.executable, os.path.join(base, script)],
        cwd=base,
        env=env
    )
    if result.returncode != 0:
        print(f"\n[ERROR] {script} failed. Fix the error and re-run.")
        sys.exit(1)

print("\n\nPipeline complete.")
print("Explore the graph at: http://localhost:7474")
print("  Login: neo4j / neo4j123")
print("  Try:   MATCH (n) RETURN n LIMIT 50")