
import os
from dotenv import load_dotenv
from pymongo import MongoClient
from neo4j import GraphDatabase

load_dotenv()

# Connexion MongoDB
mongo = MongoClient(os.getenv("MONGO_URI"))
mongo.admin.command("ping")
print("✅ Connexion MongoDB réussie")

# Connexion Neo4j
driver = GraphDatabase.driver(
    os.getenv("NEO4J_URI"),
    auth=(
        os.getenv("NEO4J_USER"),
        os.getenv("NEO4J_PASSWORD")
    )
)

driver.verify_connectivity()
print("✅ Connexion Neo4j réussie")

driver.close()
mongo.close()
