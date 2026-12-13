import json
import os
import unittest
from unittest.mock import patch

from importlib import import_module

from src.config import live_model
from src.schemas import Intake
from src.tools.jobs import search_jobs


@patch.dict(os.environ, {"ADZUNA_APP_ID": "test", "ADZUNA_APP_KEY": "test",
                         "OPENAI_API_KEY": "cloud-only"}, clear=True)
@patch("src.config.load_dotenv")
class ConnectionTests(unittest.TestCase):
    def test_local_wire_format(self, dotenv):
        os.environ.update(LLAMA_CPP_PORT="8080", LLAMA_CPP_API_KEY="configured-only")
        with patch("builtins.input", side_effect=["invalid", "4", "9090", "test-model"]):
            model = live_model()

        def respond(request, **kwargs):
            httpx = import_module(type(request).__module__.split(".")[0])
            self.assertEqual(str(request.url), "http://127.0.0.1:9090/v1/chat/completions")
            self.assertEqual(request.headers["authorization"], "Bearer local-no-key")
            body = json.loads(request.content)
            self.assertEqual(body["model"], "test-model")
            name = body["tools"][0]["function"]["name"]
            args = {"questions": []} if name == "Intake" else {}
            call = {"id": "test", "type": "function",
                    "function": {"name": name, "arguments": json.dumps(args)}}
            return httpx.Response(200, request=request, json={
                "id": "test", "model": "test-model", "created": 1, "object": "chat.completion",
                "choices": [{"index": 0, "finish_reason": "tool_calls",
                             "message": {"role": "assistant", "content": None, "tool_calls": [call]}}]})

        with patch.object(model.root_client._client, "send", side_effect=respond):
            result = model.with_structured_output(Intake, method="function_calling").invoke("Test")
            self.assertEqual(result.questions, [])
            msg = model.bind_tools([search_jobs], tool_choice="search_jobs").invoke("Test")
            self.assertEqual(msg.tool_calls[0]["name"], "search_jobs")

    def test_cloud_credentials(self, dotenv):
        for provider, host in [("openai", "api.openai.com"), ("gemini", "generativelanguage.googleapis.com"),
                               ("groq", "api.groq.com")]:
            os.environ[provider.upper() + "_API_KEY"] = provider
            model = live_model(provider)
            self.assertEqual(model.openai_api_key.get_secret_value(), provider)
            self.assertIn(host, model.openai_api_base)

    def test_temporary_key(self, dotenv):
        with patch("builtins.input", side_effect=["2", "custom"]), patch("src.config.getpass", return_value="tmp"):
            model = live_model()
        self.assertEqual(model.model_name, "custom")
        self.assertNotIn("GEMINI_API_KEY", os.environ)

    def test_invalid_port(self, dotenv):
        with patch("builtins.input", side_effect=["4", "8080@example.org"]):
            with self.assertRaises(ValueError):
                live_model()
