# Tests : tests/tdd/ (make test) et non-régression tests/tnr/ (make tnr). Voir lab/docs/TDD-TNR.md.

# seul chemin vers le code de Chiron
CHIRON_DIR ?= servers/chiron

export CHIRON_DIR
export UV_PROJECT_ENVIRONMENT := $(CURDIR)/.venv
# nltk refuse les fichiers hardlinkés du cache uv
export UV_LINK_MODE := copy
export PYTHONDONTWRITEBYTECODE := 1
unexport VIRTUAL_ENV

PY := uv run --quiet --frozen python

# budget de make test : 2 × 2,71 s (médiane de 5 passes, T2 13:12)
TEST_BUDGET ?= 5.4

.PHONY: test tnr tnr-refs tnr-latence tnr-latence-ref

test:  ## tests/tdd/ sous budget, base et embeddings simulés ; synchro uv hors chrono
	uv sync --quiet --frozen
	timeout $(TEST_BUDGET) $(PY) -m unittest discover -s tests/tdd \
		|| { rc=$$?; [ $$rc -eq 124 ] && echo "make test : budget de $(TEST_BUDGET) s dépassé" >&2; exit $$rc; }

tnr:  ## tests/tnr/ : échantillon data/tnr/ contre les références gelées (Docker requis)
	$(PY) -m unittest discover -s tests/tnr

tnr-latence:  ## contrôle alterné lab/tnr-baseline/ contre l'arbre courant, N = 10 (décide en cas de désaccord)
	$(PY) tests/tnr/latency.py

tnr-latence-ref:  ## écrit la référence machine data/tnr/latence.local.json (ignorée par git)
	$(PY) tests/tnr/latency.py --ref

tnr-refs:  ## régénère data/tnr/full.json et refs.json — jamais automatique
	$(PY) tests/tnr/freeze_refs.py
