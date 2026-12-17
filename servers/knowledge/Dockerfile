# knowledge-mcp — recherche hybride sur les cours (HTTP). Même image pour le serveur et le profil `ingest`.
FROM python:3.11-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# versions figées sur celles validées par make test / make tnr (uv.lock racine, `uv export`)
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock

# imports plats ; schema.sql est rejoué par indexer.py à chaque ingestion
COPY documents.py embedder.py indexer.py knowledge.py schema.sql splitter.py store.py ./

EXPOSE 8783
# non root ; les cours montés doivent être lisibles par les autres (o+r)
USER nobody
CMD ["python", "knowledge.py"]
