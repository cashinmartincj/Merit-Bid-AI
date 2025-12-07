#!/bin/sh
set -e
 
echo "Waiting for Neo4j to be available..."
# Wait until Neo4j is up (adjust the host/port if needed)
until curl -s http://neo4j:7474/browser/ > /dev/null; do
  echo "Neo4j is not ready yet... retrying in 3s"
  sleep 3
done
 
echo "Neo4j is ready. Creating Knowledge Graph..."
python3 ./Scripts/Preps/create_kg.py
 
echo "Starting Web App..."
exec python3 ./Scripts/webapp.py