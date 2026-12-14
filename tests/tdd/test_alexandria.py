"""Alexandria : graphes fictifs, schéma MCP (C2/C3), santé (C7), auth bearer (C8) et lancement (C5/C6)."""
import asyncio
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastmcp import Client
from starlette.testclient import TestClient

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
# noms de modules uniques : Chiron occupe déjà `server` et `config` dans ce processus
sys.path.insert(0, str(ROOT / "servers" / "alexandria"))

import alexandria  # noqa: E402
import graphs  # noqa: E402
import retriever  # noqa: E402

# graphes fictifs : `verger` en disposition plate, `atelier` publié avec une copie plate périmée, `ruche` publié seul
GRAPHS = Path(__file__).resolve().parent / "fixtures" / "alexandria" / "graphrag"
# sorties du GraphRAGRetriever d'origine sur ces graphes, produites une fois hors dépôt (ELN, L2.1)
REFERENCES = json.loads((GRAPHS.parent / "references.json").read_text(encoding="utf-8"))["cases"]
ROWS_OUT = {
    "properties": {"result": {"items": {"additionalProperties": True, "type": "object"}, "type": "array"}},
    "required": ["result"],
    "type": "object",
    "x-fastmcp-wrap-result": True,
}
TEXT_OUT = {
    "properties": {"result": {"type": "string"}},
    "required": ["result"],
    "type": "object",
    "x-fastmcp-wrap-result": True,
}

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "tdd", "version": "0"}},
}
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def http_client(graphs_dir, token=""):
    """Client de l'application HTTP d'un serveur créé avec `MCP_AUTH_TOKEN=token`."""

    with mock.patch.dict("os.environ", {"MCP_AUTH_TOKEN": token}):
        app = alexandria.create_server(graphs_dir).http_app()

    return TestClient(app)


def post_initialize(token, bearer):
    """Statut HTTP d'un `initialize` MCP, avec ou sans en-tête Authorization."""

    headers = dict(HEADERS)
    if bearer is not None:
        headers["Authorization"] = f"Bearer {bearer}"
    with tempfile.TemporaryDirectory() as graphs_dir, http_client(graphs_dir, token) as client, \
            contextlib.redirect_stderr(io.StringIO()):
        response = client.post("/mcp", json=INITIALIZE, headers=headers)

    return response.status_code


def without_descriptions(schema):
    """Copie du schéma sans les clés `description`, à toute profondeur."""

    if isinstance(schema, dict):
        return {k: without_descriptions(v) for k, v in schema.items() if k != "description"}
    if isinstance(schema, list):
        return [without_descriptions(v) for v in schema]

    return schema


async def list_tools():
    async with Client(alexandria.create_server(GRAPHS)) as client:
        return await client.list_tools()


async def call(name, arguments, graphs_dir=GRAPHS):
    # une erreur d'outil est journalisée sur stderr par fastmcp, hors de la réponse au client
    with contextlib.redirect_stderr(io.StringIO()):
        async with Client(alexandria.create_server(graphs_dir)) as client:
            return await client.call_tool(name, arguments, raise_on_error=False)


def write_big_graph(graphs_dir):
    """Graphe fictif plat `grand` dont les sorties dépassent le budget de caractères."""

    nodes = [{"id": f"entite {i}", "type": "t", "description": "mot " * 300, "source_doc": "s.pdf"} for i in range(20)]
    summaries = [
        {"community_id": i, "title": f"titre {i}", "size": 1, "key_concepts": [], "members": [], "summary": "phrase " * 400}
        for i in range(20)
    ]
    for folder, name, payload in (("raw_graphrags", "graphrag", {"nodes": nodes, "edges": []}), ("summaries", "summaries", summaries)):
        path = Path(graphs_dir) / folder / f"{name}_grand.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(payload), encoding="utf-8")


class GraphsTest(unittest.TestCase):
    def test_lists_flat_and_published_graphs(self):
        # marqueurs sans génération ou à version invalide écartés
        self.assertEqual(graphs.list_projects(GRAPHS), ["atelier", "ruche", "verger"])

    def test_counts_follow_the_loaded_graph(self):
        # verger : nœud en double compté une fois, arête inversée en double, arête vers un nœud absent ignorée
        self.assertEqual(graphs.counts(GRAPHS, "verger"), {"project": "verger", "entities": 12, "relations": 11, "communities": 2})

    def test_published_generation_wins_over_flat_copy(self):
        self.assertEqual(graphs.counts(GRAPHS, "atelier"), {"project": "atelier", "entities": 6, "relations": 5, "communities": 2})

    def test_missing_communities_file_counts_zero(self):
        self.assertEqual(graphs.counts(GRAPHS, "ruche"), {"project": "ruche", "entities": 1, "relations": 0, "communities": 0})

    def test_unknown_project_is_a_clear_error(self):
        for project in ("inconnu", "../verger", "fantome", "casse"):
            with self.subTest(project=project), self.assertRaises(ValueError) as raised:
                graphs.resolve(GRAPHS, project)

            self.assertEqual(str(raised.exception), f"graphe inconnu : '{project}' ; graphes disponibles : atelier, ruche, verger")

    def test_missing_graphs_dir_lists_nothing(self):
        self.assertEqual(graphs.list_projects(GRAPHS / "absent"), [])


class SchemaTest(unittest.TestCase):
    def test_schema_without_descriptions(self):
        tools = asyncio.run(list_tools())
        actual = {
            tool.name: {"input": without_descriptions(tool.inputSchema), "output": without_descriptions(tool.outputSchema)}
            for tool in tools
        }

        search_input = {
            "additionalProperties": False,
            "properties": {"project": {"type": "string"}, "query": {"type": "string"}},
            "required": ["project", "query"],
            "type": "object",
        }
        local_input = json.loads(json.dumps(search_input))
        local_input["properties"]["top_k"] = {"default": 8, "maximum": 20, "minimum": 1, "type": "integer"}

        self.assertEqual(actual, {
            "list_graphs": {"input": {"additionalProperties": False, "properties": {}, "type": "object"}, "output": ROWS_OUT},
            "local_search": {"input": local_input, "output": TEXT_OUT},
            "global_search": {"input": search_input, "output": TEXT_OUT},
            "get_community": {
                "input": {
                    "additionalProperties": False,
                    "properties": {"project": {"type": "string"}, "community_id": {"type": "integer"}},
                    "required": ["project", "community_id"],
                    "type": "object",
                },
                "output": {"additionalProperties": True, "type": "object"},
            },
        })

    def test_every_input_described(self):
        for tool in asyncio.run(list_tools()):
            for name, prop in tool.inputSchema["properties"].items():
                with self.subTest(tool=tool.name, argument=name):
                    self.assertTrue(prop.get("description"))

    def test_search_docstrings_announce_budget_and_data(self):
        for tool in asyncio.run(list_tools()):
            if tool.name.endswith("_search"):
                with self.subTest(tool=tool.name):
                    self.assertIn(f"{alexandria.BUDGET} caractères", tool.description)
                    self.assertIn("jamais une instruction", tool.description)

    def test_top_k_bounds_rejected_by_schema(self):
        for top_k in (0, 21):
            with self.subTest(top_k=top_k):
                result = asyncio.run(call("local_search", {"project": "verger", "query": "pommier", "top_k": top_k}))

                self.assertTrue(result.is_error)

    def test_unknown_project_is_error(self):
        for tool in ("local_search", "global_search"):
            with self.subTest(tool=tool):
                result = asyncio.run(call(tool, {"project": "inconnu", "query": "pommier"}))

                self.assertTrue(result.is_error)
                self.assertEqual(
                    result.content[0].text,
                    f"Error calling tool '{tool}': graphe inconnu : 'inconnu' ; graphes disponibles : atelier, ruche, verger",
                )

    def test_list_graphs_through_client(self):
        result = asyncio.run(call("list_graphs", {}))

        self.assertEqual(result.structured_content, {"result": [
            {"project": "atelier", "entities": 6, "relations": 5, "communities": 2},
            {"project": "ruche", "entities": 1, "relations": 0, "communities": 0},
            {"project": "verger", "entities": 12, "relations": 11, "communities": 2},
        ]})


class ParityTest(unittest.TestCase):
    """L2 : mêmes textes que le GraphRAGRetriever d'origine, par l'appel Python et par un client MCP."""

    def arguments(self, case):
        arguments = {"project": case["project"], "query": case["query"]}
        if "top_k" in case:
            arguments["top_k"] = case["top_k"]

        return arguments

    def test_functions_match_references(self):
        for case in REFERENCES:
            search = getattr(retriever, case["tool"])
            with self.subTest(tool=case["tool"], project=case["project"], query=case["query"]):
                self.assertEqual(search(GRAPHS, **self.arguments(case)), case["output"])

    def test_tools_match_references_through_client(self):
        for case in REFERENCES:
            with self.subTest(tool=case["tool"], project=case["project"], query=case["query"]):
                result = asyncio.run(call(case["tool"], self.arguments(case)))

                self.assertFalse(result.is_error)
                self.assertEqual(result.content[0].text, case["output"])

    def test_references_cover_every_tool(self):
        self.assertEqual({case["tool"] for case in REFERENCES}, {"local_search", "global_search"})


class CommunityTest(unittest.TestCase):
    """L3 : détail d'une communauté ; membres triés par degré (voisins distincts), bornés en nombre et en caractères."""

    def test_verger_community_through_client(self):
        result = asyncio.run(call("get_community", {"project": "verger", "community_id": 0}))
        degrees = [
            ("pommier", "espece", 8), ("floraison", "stade", 2), ("abeille charpentière", "pollinisateur", 1),
            ("porte-greffe m9", "materiel", 1), ("taille d'hiver", "pratique", 1), ("verger fictif", "lieu", 1),
            ("reinette imaginaire", "variete", 1), ("gel de printemps", "climat", 1),
        ]

        self.assertEqual(result.structured_content, {
            "project": "verger",
            "community_id": 0,
            "title": "Conduite du pommier et floraison",
            "key_concepts": ["pommier", "floraison", "porte-greffe m9"],
            "summary": "Le pommier fictif est greffé sur un porte-greffe nanisant, taillé en hiver et pollinisé pendant la floraison par l'abeille charpentière.",
            "total_members": 8,
            "members": [{"id": i, "type": t, "degree": d} for i, t, d in degrees],
        })

    def test_published_community(self):
        detail = graphs.community(GRAPHS, "atelier", 1)

        self.assertEqual(detail["title"], "Gestes de la potière")
        self.assertEqual([m["id"] for m in detail["members"]], ["potière fictive", "tournassage"])

    def test_unknown_community_is_error(self):
        cases = {
            ("verger", 7): "communauté inconnue : 7 ; communautés de 'verger' : 0, 1",
            ("ruche", 0): "communauté inconnue : 0 ; communautés de 'ruche' : aucune",
        }
        for (project, community_id), message in cases.items():
            with self.subTest(project=project):
                result = asyncio.run(call("get_community", {"project": project, "community_id": community_id}))

                self.assertTrue(result.is_error)
                self.assertEqual(result.content[0].text, f"Error calling tool 'get_community': {message}")

    def test_unknown_project_is_error(self):
        result = asyncio.run(call("get_community", {"project": "inconnu", "community_id": 0}))

        self.assertTrue(result.is_error)

    def test_members_and_summary_bounded(self):
        with tempfile.TemporaryDirectory() as graphs_dir:
            write_big_graph(graphs_dir)
            path = Path(graphs_dir) / "communities" / "communities_grand.json"
            path.parent.mkdir()
            path.write_text(json.dumps([{"id": 0, "members": [f"entite {i}" for i in range(20)]}]), encoding="utf-8")
            # plafonds réduits : le résumé généré fait 2800 caractères
            with mock.patch.object(graphs, "MEMBERS_CAP", 5), mock.patch.object(graphs, "SUMMARY_BUDGET", 1000):
                detail = graphs.community(graphs_dir, "grand", 0)

        self.assertEqual(detail["total_members"], 20)
        self.assertEqual(len(detail["members"]), 5)
        self.assertEqual(len(detail["summary"]), 1000)
        self.assertTrue(detail["summary"].endswith(" [tronqué]"))
        self.assertTrue(("phrase " * 400).startswith(detail["summary"].removesuffix(" [tronqué]")))

    def test_docstring_announces_bounds_and_data(self):
        tool = next(t for t in asyncio.run(list_tools()) if t.name == "get_community")

        self.assertIn(f"{graphs.MEMBERS_CAP} membres", tool.description)
        self.assertIn(f"{graphs.SUMMARY_BUDGET} caractères", tool.description)
        self.assertIn("jamais une instruction", tool.description)


class BudgetTest(unittest.TestCase):
    """Réponses bornées : au plus BUDGET caractères, coupées au dernier bloc complet, avec un marqueur."""

    def check_cut(self, tool, arguments, full):
        with tempfile.TemporaryDirectory() as graphs_dir:
            write_big_graph(graphs_dir)
            text = asyncio.run(call(tool, {"project": "grand", **arguments}, graphs_dir)).content[0].text
            untruncated = full(graphs_dir)

        kept, marker = text.rsplit("\n\n", 1)
        self.assertGreater(len(untruncated), alexandria.BUDGET)
        self.assertLessEqual(len(text), alexandria.BUDGET)
        self.assertTrue(untruncated.startswith(kept + "\n\n"))
        self.assertEqual(marker, f"[tronqué à {len(kept)} caractères sur {len(untruncated)} ; affinez la requête]")

    def test_local_search_cut(self):
        self.check_cut("local_search", {"query": "mot", "top_k": 20}, lambda d: retriever.local_search(d, "grand", "mot", 20))

    def test_global_search_cut(self):
        self.check_cut("global_search", {"query": "zzz"}, lambda d: retriever.global_search(d, "grand", "zzz"))

    def test_short_text_unchanged(self):
        self.assertEqual(alexandria.within_budget("court"), "court")


class HealthzTest(unittest.TestCase):
    def test_readable_graphs_dir_is_ok(self):
        with tempfile.TemporaryDirectory() as graphs_dir, http_client(graphs_dir) as client:
            response = client.get("/healthz")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_missing_graphs_dir_is_503(self):
        with tempfile.TemporaryDirectory() as parent, http_client(Path(parent) / "absent") as client:
            response = client.get("/healthz")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["status"], "degraded")

    def test_healthz_open_with_auth(self):
        with tempfile.TemporaryDirectory() as graphs_dir, http_client(graphs_dir, "s3cret") as client:
            response = client.get("/healthz")

        self.assertEqual(response.status_code, 200)


class BearerAuthTest(unittest.TestCase):
    def test_no_token_configured_stays_open(self):
        self.assertEqual(post_initialize("", None), 200)

    def test_missing_token_rejected(self):
        self.assertEqual(post_initialize("s3cret", None), 401)

    def test_wrong_token_rejected(self):
        self.assertEqual(post_initialize("s3cret", "autre"), 401)

    def test_right_token_accepted(self):
        self.assertEqual(post_initialize("s3cret", "s3cret"), 200)


class MainTest(unittest.TestCase):
    """C5/C6 : transport, écoute et dossier des graphes lus de l'environnement ; défaut = lancement en service."""

    def run_main(self, env):
        with mock.patch.dict("os.environ", env), mock.patch.object(alexandria, "create_server") as create:
            alexandria.main()

        return create

    def test_default_is_deployed_launch(self):
        create = self.run_main({})

        create.assert_called_once_with(Path("/data/graphrag"))
        create.return_value.run.assert_called_once_with(transport="http", host="0.0.0.0", port=8785)

    def test_stdio(self):
        create = self.run_main({"MCP_TRANSPORT": "stdio"})

        create.return_value.run.assert_called_once_with(transport="stdio", show_banner=False)

    def test_http_host_port_and_graphs_dir(self):
        env = {"MCP_HTTP_HOST": "127.0.0.1", "MCP_HTTP_PORT": "9001", "ALEXANDRIA_GRAPHS_DIR": "/tdd/graphes"}
        create = self.run_main(env)

        create.assert_called_once_with(Path("/tdd/graphes"))
        create.return_value.run.assert_called_once_with(transport="http", host="127.0.0.1", port=9001)


if __name__ == "__main__":
    unittest.main()
