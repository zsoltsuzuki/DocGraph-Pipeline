# Multi-model Data & Document Processing Pipeline

A learning-focused MVP that demonstrates a Python pipeline combining
MongoDB (document store), spaCy (NLP), and Neo4j (graph database).

---

## Stack

| Layer | Technology | Role |
|-------|-----------|------|
| Ingestion | pandas + pymongo | Load CSV → MongoDB |
| NLP | spaCy en_core_web_sm | NER, keyword extraction, relation detection |
| Graph | Neo4j 5 + Python driver | Entity graph storage & traversal |
| Infra | Docker Compose | Local MongoDB + Neo4j |

---

## Setup

### 1. Configure environment variables

Copy the example file and fill in your credentials:

```bash
cp .env.example .env
```

The `.env` file is listed in `.gitignore` and must never be committed to version control.

### 2. Start the databases

```bash
docker compose up -d
```

Wait ~15 seconds for Neo4j to fully start, then verify:
- MongoDB: `mongosh "mongodb://admin:admin123@localhost:27017/"`
- Neo4j browser: http://localhost:7474  (login: neo4j / neo4j123)

### 3. Install Python dependencies

```bash
pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

### 4. Run the full pipeline

```bash
python run_pipeline.py
```

Or step by step for learning purposes:

```bash
python src/ingest.py         # Step 1: CSV → MongoDB
python src/nlp_processor.py  # Step 2: NLP enrichment
python src/graph_builder.py  # Step 3: MongoDB → Neo4j
python src/query_demo.py     # Step 4: Query comparison
```

---

## What each step does

### Step 1 — Ingest (`src/ingest.py`)
Reads `data/movies.csv` and stores each row as a MongoDB document.
Each document gets an `nlp_processed: false` flag so later steps
can query only unprocessed records.

**Key concept:** MongoDB's schemaless documents are ideal for raw,
heterogeneous data where you don't know the final shape yet.

### Step 2 — NLP Processor (`src/nlp_processor.py`)
Runs three tasks on the `description` field of each document:

- **NER** — extracts PERSON, GPE (locations), ORG entities using spaCy's
  statistical model trained on OntoNotes 5.
- **Keyword extraction** — noun chunks that are not named entities.
- **Relation detection** — subject-verb-object triples where both
  subject and object are persons. These become graph edges.

Results are written back to MongoDB (same document, enriched in place).

**Key concept:** Enriching the document in-place preserves the raw data
while adding structured derived fields. `nlp_processed: true` lets you
re-run processing on new documents only.

### Step 3 — Graph Builder (`src/graph_builder.py`)
Maps enriched MongoDB documents into a Neo4j property graph:

```
(:Person)-[:APPEARS_IN]->(:Movie)
(:Person)-[:DIRECTED]->(:Movie)
(:Place)-[:FEATURED_IN]->(:Movie)
(:Movie)-[:HAS_KEYWORD]->(:Keyword)
(:Person)-[:INTERACTS_WITH {verb}]->(:Person)
```

Uses `MERGE` (not `CREATE`) everywhere so re-runs are idempotent.

**Key concept:** The same data now lives in two databases with different
strengths. MongoDB for document retrieval; Neo4j for relationship queries.

### Step 4 — Query Demo (`src/query_demo.py`)
Runs four queries of increasing complexity against both databases
and times each one:

| Query | Hops | Winner |
|-------|------|--------|
| Sci-Fi movies after 2010 | 0 | Tie |
| Movies by Christopher Nolan | 1 | Tie |
| Persons in multiple movies | 2 | Neo4j |
| Directors via shared actors | 3 | Neo4j (decisively) |

The multi-hop queries demonstrate why a graph database achieves
~30% (or more) query efficiency improvement for relationship analysis:
Neo4j traverses pointer-linked nodes; MongoDB requires in-memory joins.

---

## Graph visualization

The screenshot below shows the result of the following query run in the Neo4j browser:

```cypher
MATCH p=()-[:APPEARS_IN]->() RETURN p LIMIT 40
```

![APPEARS_IN graph — 40 relationships](appearsin40movies.png)

Each green node is a `Movie` (10 total); the surrounding grey nodes are `Person` entities extracted by the NLP pipeline (40 total). The star-shaped clusters reflect that spaCy identified multiple named persons per film description, each connected to their movie via an `APPEARS_IN` relationship. Isolated clusters indicate films whose characters do not share names with characters in other films — expected given the small 10-movie dataset.

The query completed in 29 ms for 50 nodes and 40 relationships, demonstrating Neo4j's sub-30ms traversal performance even without index tuning.

---

## Useful Cypher queries to run in the browser

```cypher
-- See the whole graph
MATCH (n) RETURN n LIMIT 50

-- All movies directed by Christopher Nolan
MATCH (d:Person {name: 'Christopher Nolan'})-[:DIRECTED]->(m:Movie)
RETURN d.name, m.title, m.year

-- Three-hop: directors connected through shared persons
MATCH (d1:Person)-[:DIRECTED]->(m1:Movie)<-[:APPEARS_IN]-(p:Person)
      -[:APPEARS_IN]->(m2:Movie)<-[:DIRECTED]-(d2:Person)
WHERE d1 <> d2
RETURN d1.name, d2.name, collect(DISTINCT p.name) AS shared
LIMIT 10

-- Person interaction network
MATCH (a:Person)-[r:INTERACTS_WITH]->(b:Person)
RETURN a.name, r.verb, b.name, r.movie
```

---

## Project structure

```
pipeline/
├── data/
│   └── movies.csv           # Sample dataset
├── src/
│   ├── ingest.py            # Step 1
│   ├── nlp_processor.py     # Step 2
│   ├── graph_builder.py     # Step 3
│   └── query_demo.py        # Step 4
├── docker-compose.yml
├── requirements.txt
├── .env.example             # Commit this — no real credentials
├── .gitignore
├── appearsin40movies.png
├── run_pipeline.py
└── README.md
```