import os
import time
from pymongo import MongoClient
from neo4j import GraphDatabase
from dotenv import load_dotenv, find_dotenv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(find_dotenv(usecwd=False) or os.path.join(ROOT, ".env"))

mongo_client = MongoClient(os.getenv("MONGO_URI"))
col          = mongo_client[os.getenv("MONGO_DB")][os.getenv("MONGO_COLLECTION")]

driver = GraphDatabase.driver(
    os.getenv("NEO4J_URI"),
    auth=(os.getenv("NEO4J_USER"), os.getenv("NEO4J_PASSWORD"))
)


def separator(label: str):
    print(f"\n{'='*60}")
    print(f"  {label}")
    print('='*60)


#Query 1: Simple lookup (MongoDB wins or ties)

def q1_mongo():
    """All Sci-Fi movies after 2010."""
    t0 = time.perf_counter()
    results = list(col.find(
        {"genre": "Sci-Fi", "year": {"$gt": 2010}},
        {"title": 1, "year": 1, "_id": 0}
    ))
    elapsed = time.perf_counter() - t0
    return results, elapsed


def q1_neo4j(session):
    """Same query in Cypher."""
    t0 = time.perf_counter()
    result = session.run("""
        MATCH (m:Movie {genre: 'Sci-Fi'})
        WHERE m.year > 2010
        RETURN m.title AS title, m.year AS year
        ORDER BY m.year
    """)
    rows = [dict(r) for r in result]
    elapsed = time.perf_counter() - t0
    return rows, elapsed


#Query 2: Single-hop relationship (Neo4j starts to shine)

def q2_mongo():
    """Find all movies where 'Christopher Nolan' appears as director."""
    t0 = time.perf_counter()
    results = list(col.find(
        {"director": "Christopher Nolan"},
        {"title": 1, "_id": 0}
    ))
    elapsed = time.perf_counter() - t0
    return results, elapsed


def q2_neo4j(session):
    """Same in Cypher — traverse the DIRECTED relationship."""
    t0 = time.perf_counter()
    result = session.run("""
        MATCH (d:Person {name: 'Christopher Nolan'})-[:DIRECTED]->(m:Movie)
        RETURN m.title AS title
    """)
    rows = [dict(r) for r in result]
    elapsed = time.perf_counter() - t0
    return rows, elapsed


#Query 3: Multi-hop (Neo4j wins clearly)

def q3_mongo():
    t0 = time.perf_counter()
    docs = list(col.find({"nlp_processed": True}, {"title": 1, "entities": 1}))
    person_map: dict[str, list] = {}
    for doc in docs:
        for person in doc.get("entities", {}).get("PERSON", []):
            person_map.setdefault(person, []).append(doc["title"])

    shared = {
        person: movies
        for person, movies in person_map.items()
        if len(movies) > 1
    }
    elapsed = time.perf_counter() - t0
    return shared, elapsed


def q3_neo4j(session):
    t0 = time.perf_counter()
    result = session.run("""
        MATCH (p:Person)-[:APPEARS_IN]->(m:Movie)
        WITH p, collect(m.title) AS movies
        WHERE size(movies) > 1
        RETURN p.name AS person, movies
    """)
    rows = {r["person"]: list(r["movies"]) for r in result}
    elapsed = time.perf_counter() - t0
    return rows, elapsed


# Query 4: Three-hop (Neo4j wins decisively)

def q4_mongo():
    t0 = time.perf_counter()
    docs = list(col.find({"nlp_processed": True}, {"title": 1, "director": 1, "entities": 1}))

    movie_persons: dict[str, set] = {
        doc["title"]: set(doc.get("entities", {}).get("PERSON", []))
        for doc in docs
    }
    movie_director: dict[str, str] = {doc["title"]: doc["director"] for doc in docs}

    connections = []
    titles = list(movie_persons.keys())
    for i in range(len(titles)):
        for j in range(i + 1, len(titles)):
            shared = movie_persons[titles[i]] & movie_persons[titles[j]]
            if shared:
                connections.append({
                    "director_a": movie_director[titles[i]],
                    "director_b": movie_director[titles[j]],
                    "shared_persons": list(shared)
                })

    elapsed = time.perf_counter() - t0
    return connections, elapsed


def q4_neo4j(session):
    t0 = time.perf_counter()
    result = session.run("""
        MATCH (d1:Person)-[:DIRECTED]->(m1:Movie)<-[:APPEARS_IN]-(p:Person)
              -[:APPEARS_IN]->(m2:Movie)<-[:DIRECTED]-(d2:Person)
        WHERE d1 <> d2 AND m1 <> m2
        RETURN d1.name AS director_a,
               d2.name AS director_b,
               collect(DISTINCT p.name) AS shared_persons
        LIMIT 10
    """)
    rows = [dict(r) for r in result]
    elapsed = time.perf_counter() - t0
    return rows, elapsed


#Runner

def run_demo():
    with driver.session() as session:

        separator("Q1 — Simple filter: Sci-Fi movies after 2010")
        m_res, m_t = q1_mongo()
        n_res, n_t = q1_neo4j(session)
        print(f"  MongoDB  ({m_t*1000:.2f}ms): {[r['title'] for r in m_res]}")
        print(f"  Neo4j    ({n_t*1000:.2f}ms): {[r['title'] for r in n_res]}")
        print("  >> Simple lookup: both are comparable.")

        separator("Q2 — Single hop: Movies directed by Christopher Nolan")
        m_res, m_t = q2_mongo()
        n_res, n_t = q2_neo4j(session)
        print(f"  MongoDB  ({m_t*1000:.2f}ms): {[r['title'] for r in m_res]}")
        print(f"  Neo4j    ({n_t*1000:.2f}ms): {[r['title'] for r in n_res]}")

        separator("Q3 — Two-hop: Persons appearing in multiple movies")
        m_res, m_t = q3_mongo()
        n_res, n_t = q3_neo4j(session)
        print(f"  MongoDB  ({m_t*1000:.2f}ms): {len(m_res)} shared persons (in-memory join)")
        print(f"  Neo4j    ({n_t*1000:.2f}ms): {len(n_res)} shared persons (graph traversal)")
        if m_t > 0 and n_t > 0:
            gain = (1 - n_t / m_t) * 100
            print(f"  >> Neo4j is {gain:.0f}% faster on this two-hop traversal.")

        separator("Q4 — Three-hop: Directors linked through shared actors")
        m_res, m_t = q4_mongo()
        n_res, n_t = q4_neo4j(session)
        print(f"  MongoDB  ({m_t*1000:.2f}ms): {len(m_res)} connections (nested Python loops)")
        print(f"  Neo4j    ({n_t*1000:.2f}ms): {len(n_res)} connections (single Cypher MATCH)")
        for row in n_res[:3]:
            print(f"    {row['director_a']} <-> {row['director_b']}  "
                  f"via {list(row['shared_persons'])[:2]}")
        if m_t > 0 and n_t > 0:
            gain = (1 - n_t / m_t) * 100
            print(f"  >> Neo4j is {gain:.0f}% faster on three-hop traversal.")

    driver.close()
    mongo_client.close()


if __name__ == "__main__":
    run_demo()