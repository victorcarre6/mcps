# Tests : tests/tdd/ (make test) et non-régression tests/tnr/ (make tnr). Voir lab/docs/TDD-TNR.md.

# seul chemin vers le code de Chiron
CHIRON_DIR ?= chiron

export CHIRON_DIR
export UV_PROJECT_ENVIRONMENT := $(CURDIR)/.venv
# nltk refuse les fichiers hardlinkés du cache uv
export UV_LINK_MODE := copy
export PYTHONDONTWRITEBYTECODE := 1
unexport VIRTUAL_ENV

PY := uv run --quiet --frozen python

.PHONY: tnr-refs

tnr-refs:  ## régénère data/tnr/full.json et refs.json — jamais automatique
	$(PY) tests/tnr/freeze_refs.py
