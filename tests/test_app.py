"""Offline examples using the real SDK with a scripted HTTP transport."""

import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx2
import openai
import pymupdf

from run import ROOT, Workspace, archive_text


def answer(**fields):
    text = json.dumps({"reaction": None, "texts": ["Ready"], **fields})
    return {
        "type": "message",
        "role": "assistant",
        "id": "msg_1",
        "status": "completed",
        "content": [{"type": "output_text", "text": text, "annotations": []}],
    }


def function(name, **args):
    return {
        "type": "function_call",
        "id": "fc_1",
        "call_id": "call_1",
        "name": name,
        "arguments": json.dumps(args),
        "status": "completed",
    }


def client_for(handler):
    with patch.dict("os.environ", OPENAI_API_KEY="offline"):
        return openai.OpenAI(
            http_client=httpx2.Client(transport=httpx2.MockTransport(handler)), max_retries=0
        )


class AppTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.requests = []
        self.outputs = []
        self.app = Workspace(self.root, self.enterContext(client_for(self.complete)))
        self.thread = self.app.post({})["id"]

    def complete(self, request):
        self.requests.append(json.loads(request.content))
        return httpx2.Response(
            200,
            json={
                "id": "resp_" + str(len(self.requests)),
                "object": "response",
                "created_at": 1,
                "model": "gpt-5.5",
                "status": "completed",
                "output": [self.outputs.pop(0)],
            },
        )

    def send(self, **message):
        return self.app.post({"id": self.thread, "message": message})["turns"][-1]

    def test_chat_and_form(self):
        action = {
            "route": "documents",
            "kind": "notes",
            "body": "Open",
            "requestText": "Fractions",
            "detailsPrompt": "How long?",
        }
        spec = {
            "title": "Notes",
            "caption": "One page",
            "markdown": "# Fractions\nTwo halves make one.",
        }
        self.outputs = [answer(actions=[action], images=[]), answer(documents=[spec])]
        turn = self.send(text="Notes on fractions")
        self.assertEqual(turn["received"][-1]["form"], action)
        turn = self.send(route="documents", kind="notes", text="Fractions", details="One page")
        file = turn["received"][0]["file"]
        with pymupdf.open(self.root / self.thread / "media" / file) as pdf:
            self.assertIn("Two halves", pdf[0].get_text())
        self.assertEqual(self.requests[1]["previous_response_id"], "resp_1")
        self.assertEqual(self.requests[1]["reasoning"]["effort"], "medium")
        self.assertIn("details: One page", self.requests[1]["input"][0]["content"][0]["text"])
        self.assertEqual(len(self.app.load(self.thread)["turns"]), 2)

    def test_library(self):
        self.outputs = [
            function(
                "search_textbook", grade=7, subject="Mathematics", query="fractions", return_count=1
            ),
            answer(images=[], actions=[]),
        ]
        self.send(text="Show me a fractions example")
        item = self.requests[1]["input"][0]
        self.assertEqual(item["call_id"], "call_1")
        self.assertIn("denominator", item["output"])

    def test_grade(self):
        self.outputs = [answer(report={"title": "Results", "caption": "Marks", "markdown": "1/1"})]
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((30, 30), "1+1=2")
            data = base64.b64encode(pdf.tobytes()).decode()
        self.send(
            route="grade",
            text="Mark addition",
            files=[
                {
                    "name": "work.pdf",
                    "label": "Student work",
                    "mime": "application/pdf",
                    "data": data,
                }
            ],
        )
        self.assertEqual(self.requests[0]["input"][0]["content"][-1]["type"], "input_file")
        self.assertEqual(self.requests[0]["reasoning"]["effort"], "high")

    def test_created_image_reaches_model_and_teacher(self):
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20))
        pix.clear_with(255)
        png = pix.tobytes("png")
        name = "a" * 32 + ".png"
        self.outputs = [
            function("create_images", prompts=["A circle"]),
            answer(images=[{"url": name, "caption": "Circle"}], actions=[]),
        ]
        with (
            patch("media.uuid4") as identifier,
            patch.object(self.app.client.images, "generate") as generate,
        ):
            identifier.return_value.hex = "a" * 32
            generate.return_value.data[0].b64_json = base64.b64encode(png).decode()
            turn = self.send(text="Draw a circle.")
        self.assertEqual(self.requests[1]["input"][0]["output"][1]["type"], "input_image")
        self.assertEqual(turn["received"][0]["file"], name)
        self.assertEqual((self.root / self.thread / "media" / name).read_bytes(), png)

    def test_bad_upload_and_empty_chat(self):
        with self.assertRaises(ValueError):
            self.send(
                text="Look", files=[{"name": "x.pdf", "mime": "application/pdf", "data": "AAAA"}]
            )
        with self.assertRaises(ValueError):
            self.send(text=" ")
        self.assertEqual(self.requests, [])

    def test_profile_is_local(self):
        teacher = {"name": "Dev", "grades": [8], "subjects": ["Science"]}
        self.send(route="reset", teacher=teacher)
        self.assertEqual(self.app.load(self.thread)["teacher"], teacher)
        self.assertEqual(self.requests, [])

    def test_examples(self):
        examples = json.loads((ROOT / "web" / "examples.json").read_bytes())
        transcript = archive_text().decode()
        self.assertEqual(len({item["ref"] for item in examples}), len(examples))
        for example in examples:
            self.assertIn(f"{example['ref']} · {example['title']}", transcript)
            for turn in example["turns"]:
                self.assertTrue(turn["sent"] and turn["received"])
                for item in turn["sent"] + turn["received"]:
                    self.assertIn(item.get("text") or item["title"], transcript)
