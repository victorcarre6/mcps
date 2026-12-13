# chiron-mcp — serveur MCP standalone connaissances de cours (HTTP, pas de dépendance common/).
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Imports plats (cf. MCP_BUILD_GUIDELINES §7.1). ingest.py inclus pour le profil `ingest`.
COPY config.py chunking.py embed.py db.py audit.py ingest.py server.py ./

EXPOSE 8782
CMD ["python", "server.py"]
