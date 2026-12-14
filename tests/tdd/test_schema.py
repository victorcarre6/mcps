"""Schéma MCP de Chiron vu par un client : figé hors descriptions, entrées décrites, sentinelles acceptées, erreurs.

La TNR appelle les fonctions Python et ne passe pas par ce schéma (CONVENTION.md, C2).
"""
import asyncio
import contextlib
import io
import unittest
from unittest import mock

import chiron_env  # noqa: F401 — environnement avant tout import de Chiron
import server
from fastmcp import Client

ROWS_OUT = {
    "properties": {"result": {"items": {"additionalProperties": True, "type": "object"}, "type": "array"}},
    "required": ["result"],
    "type": "object",
    "x-fastmcp-wrap-result": True,
}

# schémas relevés sur le serveur en service (13:12), descriptions retirées
EXPECTED = {
    "search_courses": {
        "input": {
            "additionalProperties": False,
            "properties": {
                "doc": {"default": "", "type": "string"},
                "k": {"default": 0, "type": "integer"},
                "query": {"type": "string"},
            },
            "required": ["query"],
            "type": "object",
        },
        "output": ROWS_OUT,
    },
    "list_courses": {
        "input": {"additionalProperties": False, "properties": {}, "type": "object"},
        "output": ROWS_OUT,
    },
    "get_chunk": {
        "input": {
            "additionalProperties": False,
            "properties": {
                "chunk_idx": {"type": "integer"},
                "doc_path": {"type": "string"},
                "window": {"default": 1, "type": "integer"},
            },
            "required": ["doc_path", "chunk_idx"],
            "type": "object",
        },
        "output": ROWS_OUT,
    },
    "course_stats": {
        "input": {"additionalProperties": False, "properties": {}, "type": "object"},
        "output": {"additionalProperties": True, "type": "object"},
    },
}


def without_descriptions(schema):
    """Copie du schéma sans les clés `description`, à toute profondeur."""

    if isinstance(schema, dict):
        return {k: without_descriptions(v) for k, v in schema.items() if k != "description"}
    if isinstance(schema, list):
        return [without_descriptions(v) for v in schema]

    return schema


async def list_tools():
    async with Client(server.mcp) as client:
        return await client.list_tools()


async def call(name, arguments):
    async with Client(server.mcp) as client:
        return await client.call_tool(name, arguments, raise_on_error=False)


class SchemaTest(unittest.TestCase):
    def test_schema_unchanged_except_descriptions(self):
        tools = asyncio.run(list_tools())
        actual = {
            tool.name: {"input": without_descriptions(tool.inputSchema), "output": without_descriptions(tool.outputSchema)}
            for tool in tools
        }

        self.assertEqual(actual, EXPECTED)

    def test_every_input_described(self):
        for tool in asyncio.run(list_tools()):
            for name, prop in tool.inputSchema["properties"].items():
                with self.subTest(tool=tool.name, argument=name):
                    self.assertTrue(prop.get("description"))

    def test_sentinels_accepted_through_client(self):
        rows = [{"doc_path": "a.md", "chunk_idx": 0, "content": "x", "score": 0.9, "metadata": {}}]
        with mock.patch.object(server, "embed_query", return_value=[0.1]), \
                mock.patch.object(server.db, "search", return_value=rows) as search, \
                contextlib.redirect_stdout(io.StringIO()):
            result = asyncio.run(call("search_courses", {"query": "q", "k": 0, "doc": ""}))

        search.assert_called_once_with([0.1], k=7, doc=None)
        self.assertEqual(result.structured_content, {"result": rows})


class ErrorTest(unittest.TestCase):
    """C4 : une erreur arrive au client en `is_error`, message court, sans trace."""

    def test_upstream_failure_is_short_error(self):
        with mock.patch.object(server.db, "stats", side_effect=RuntimeError("base injoignable")), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            result = asyncio.run(call("course_stats", {}))

        self.assertTrue(result.is_error)
        self.assertEqual(result.content[0].text, "Error calling tool 'course_stats': base injoignable")

    def test_wrong_type_rejected_before_tool(self):
        with mock.patch.object(server.db, "get_chunk") as get_chunk, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            result = asyncio.run(call("get_chunk", {"doc_path": "a.md", "chunk_idx": "x"}))

        self.assertTrue(result.is_error)
        self.assertNotIn("Traceback", result.content[0].text)
        get_chunk.assert_not_called()


if __name__ == "__main__":
    unittest.main()
