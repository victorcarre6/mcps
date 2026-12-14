# chiron-mcp — serveur MCP standalone connaissances de cours (HTTP, pas de dépendance common/).
FROM python:3.11-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# versions figées sur celles validées par make test / make tnr (uv.lock racine, `uv export`)
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock

# Imports plats (cf. MCP_BUILD_GUIDELINES §7.1). ingest.py inclus pour le profil `ingest`.
COPY config.py chunking.py embed.py db.py audit.py ingest.py server.py ./

EXPOSE 8782
# non root ; le corpus monté (profil ingest) doit être lisible par les autres (o+r)
USER nobody
CMD ["python", "server.py"]
