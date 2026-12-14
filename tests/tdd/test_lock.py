"""Le lock de test (`pyproject.toml`) reprend exactement `$CHIRON_DIR/requirements.txt`."""
import re
import tomllib
import unittest

import chiron_env


def normalize(requirement):
    """Forme comparable d'une exigence : sans espaces, nom en minuscules, `_` → `-`."""

    compact = re.sub(r"\s+", "", requirement)
    name, rest = re.match(r"([A-Za-z0-9_.-]+)(.*)", compact).groups()

    return name.lower().replace("_", "-") + rest


class LockTest(unittest.TestCase):
    def test_pyproject_matches_requirements(self):
        lines = (chiron_env.CHIRON_DIR / "requirements.txt").read_text().splitlines()
        stripped = [line.split("#")[0].strip() for line in lines]
        requirements = {normalize(line) for line in stripped if line}

        pyproject = tomllib.loads((chiron_env.ROOT / "pyproject.toml").read_text())
        locked = {normalize(dep) for dep in pyproject["project"]["dependencies"]}

        self.assertEqual(locked, requirements)


if __name__ == "__main__":
    unittest.main()
