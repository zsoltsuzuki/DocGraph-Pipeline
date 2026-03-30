import os
from pymongo import MongoClient
from neo4j import GraphDatabase
from dotenv import load_dotenv, find_dotenv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(find_dotenv(usecwd=False) or os.path.join(ROOT, ".env"))

MONGO_URI        = os.getenv("MONGO_URI")
MONGO_DB         = os.getenv("MONGO_DB")
MONGO_COLLECTION = os.getenv("MONGO_COLLECTION")

NEO4J_URI      = os.getenv("NEO4J_URI")
NEO4J_USER     = os.getenv("NEO4J_USER")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")


#Cypher helpers 

def clear_graph(tx):
    tx.run("MATCH (n) DETACH DELETE n")


def create_movie(tx, title: str, year: int, genre: str):
    tx.run(
        "MERGE (:Movie {title: $title, year: $year, genre: $genre})",
        title=title, year=int(year), genre=genre
    )


def link_director(tx, movie_title: str, director_name: str):
    tx.run("""
        MERGE (d:Person {name: $director})
        MERGE (m:Movie  {title: $title})
        MERGE (d)-[:DIRECTED]->(m)
    """, director=director_name, title=movie_title)


def link_person_to_movie(tx, person: str, movie_title: str):
    tx.run("""
        MERGE (p:Person {name: $person})
        MERGE (m:Movie  {title: $title})
        MERGE (p)-[:APPEARS_IN]->(m)
    """, person=person, title=movie_title)


def link_place_to_movie(tx, place: str, movie_title: str):
    tx.run("""
        MERGE (pl:Place {name: $place})
        MERGE (m:Movie  {title: $title})
        MERGE (pl)-[:FEATURED_IN]->(m)
    """, place=place, title=movie_title)


def link_keyword_to_movie(tx, keyword: str, movie_title: str):
    tx.run("""
        MERGE (k:Keyword {text: $keyword})
        MERGE (m:Movie   {title: $title})
        MERGE (m)-[:HAS_KEYWORD]->(k)
    """, keyword=keyword, title=movie_title)


def link_interaction(tx, subject: str, verb: str, obj: str, movie_title: str):
    tx.run("""
        MERGE (a:Person {name: $subject})
        MERGE (b:Person {name: $obj})
        MERGE (a)-[r:INTERACTS_WITH {verb: $verb, movie: $movie}]->(b)
    """, subject=subject, verb=verb, obj=obj, movie=movie_title)


#Main

def build_graph() -> None:
    mongo_client = MongoClient(MONGO_URI)
    col          = mongo_client[MONGO_DB][MONGO_COLLECTION]
    docs         = list(col.find({"nlp_processed": True}))
    print(f"[graph] Building graph from {len(docs)} documents...")

    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

    with driver.session() as session:
        # Fresh start
        session.execute_write(clear_graph)
        print("[graph] Graph cleared.")

        for doc in docs:
            title    = doc["title"]
            year     = doc["year"]
            genre    = doc["genre"]
            director = doc.get("director", "Unknown")
            entities = doc.get("entities", {})
            keywords = doc.get("keywords", [])
            relations = doc.get("relations", [])

            # Movie node
            session.execute_write(create_movie, title, year, genre)

            # Director edge (from structured CSV field — reliable)
            session.execute_write(link_director, title, director)

            # Person nodes from NER
            for person in entities.get("PERSON", []):
                session.execute_write(link_person_to_movie, person, title)

            # Place nodes from NER
            for place in entities.get("GPE", []):
                session.execute_write(link_place_to_movie, place, title)

            # Keywords (top 5 to keep the graph readable)
            for kw in keywords[:5]:
                session.execute_write(link_keyword_to_movie, kw, title)

            # Person-to-person interactions
            for rel in relations:
                session.execute_write(
                    link_interaction,
                    rel["subject"], rel["verb"], rel["object"], title
                )

            print(f"  [{title}]  persons={len(entities.get('PERSON',[]))}  "
                  f"places={len(entities.get('GPE',[]))}  "
                  f"interactions={len(relations)}")

    driver.close()
    mongo_client.close()
    print("[graph] Graph build complete. Open http://localhost:7474 to explore.")


if __name__ == "__main__":
    build_graph()