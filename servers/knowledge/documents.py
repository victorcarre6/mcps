"""Lecture des documents sources, confinée à la racine de chaque source (montée en lecture seule).

Seuls les documents que l'ingestion indexerait sont lisibles : `.md` ou `.txt`, hors chemins cachés,
sous la racine de leur source une fois les liens symboliques résolus.
"""
from store import check_source

SUFFIXES = (".md", ".txt")
# plafond de caractères d'une lecture, annoncé dans la docstring de read_document
READ_BUDGET = 40000
# octets lus pour décrire un document, et longueur d'une description
HEAD_BYTES = 4096
DESCRIPTION_CHARS = 200


def resolve(roots, source, rel):
    """
    Chemin du document `rel` de la source `source` (racines dans `roots`).

    ValueError si la source est inconnue, ou si `rel` sort de la racine (`..`, chemin absolu, lien
    symbolique), désigne un chemin caché, un autre type de fichier ou rien d'existant.
    (Confinement repris de `_safe_path` de refs, lab/archive/mnemosyne/refs-mcp/server.py.)
    """

    check_source(source)
    refused = ValueError(f"document introuvable dans {source} : {rel!r}")

    # confinement après résolution des liens
    root = roots[source].resolve()
    target = (root / rel).resolve()
    if not target.is_relative_to(root) or target == root:
        raise refused

    # mêmes règles que l'ingestion : pas de chemin caché, .md ou .txt seulement
    hidden = any(part.startswith(".") for part in target.relative_to(root).parts)
    if hidden or target.suffix not in SUFFIXES or not target.is_file():
        raise refused

    return target


def read(roots, source, rel, offset):
    """
    Tranche de READ_BUDGET caractères du document à partir de `offset`.

    Rend {source, doc_path, chars, offset, content, next_offset} ; `next_offset` vaut None à la fin.
    """

    text = resolve(roots, source, rel).read_text(encoding="utf-8", errors="ignore")
    content = text[offset:offset + READ_BUDGET]
    end = offset + len(content)
    next_offset = end if end < len(text) else None

    return {
        "source": source,
        "doc_path": rel,
        "chars": len(text),
        "offset": offset,
        "content": content,
        "next_offset": next_offset,
    }


def describe(path):
    """Description courte : `description:` du frontmatter, sinon premier titre `# `, sinon chaîne vide."""

    with path.open("rb") as handle:
        head = handle.read(HEAD_BYTES).decode("utf-8", errors="ignore")
    lines = head.splitlines()

    # frontmatter YAML en tête
    if lines and lines[0].strip() == "---":
        for line in lines[1:]:
            if line.strip() == "---":
                break
            if line.startswith("description:"):
                return line.removeprefix("description:").strip().strip("\"'")[:DESCRIPTION_CHARS]

    # premier titre de niveau 1
    for line in lines:
        if line.startswith("# "):
            return line.removeprefix("# ").strip()[:DESCRIPTION_CHARS]

    return ""
