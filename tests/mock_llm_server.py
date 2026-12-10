"""A tiny stand-in for Groq's OpenAI-compatible /responses endpoint.

Used to test the real HTTP path (OpenAI SDK -> network -> parse -> validate -> repair)
without spending API credits:

    python tests/mock_llm_server.py --port 9000 &
    GROQ_API_KEY=test GROQ_BASE_URL=http://localhost:9000/v1 uvicorn app.main:app

Behaviour, chosen by the product name in the prompt:
  - "Repair Test"  -> first answer has a wrong budget total, second answer is correct
  - "Always Wrong" -> both answers cite an insight ID that does not exist
  - anything else  -> a valid plan on the first try
  - key "bad-key"  -> HTTP 401
"""
import argparse
import copy
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PLAN = json.loads((Path(__file__).resolve().parent.parent / "genai_planner" / "outputs"
                   / "savings_account_plan.json").read_text(encoding="utf-8"))
calls = {"n": 0}


def answer_for(prompt):
    plan = copy.deepcopy(PLAN)
    if "Repair Test" in prompt and "YOUR PREVIOUS RESPONSE" not in prompt:
        plan["budget_allocation"][0]["amount"] += 500
    if "Always Wrong" in prompt:
        plan["evidence_used"].append({"insight_id": "SEG_999", "explanation": "invented"})
    return json.dumps(plan)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        request = json.loads(self.rfile.read(length) or b"{}")
        if self.headers.get("Authorization") == "Bearer bad-key":
            return self._send(401, {"error": {"message": "Invalid API Key", "type": "invalid_request_error",
                                              "code": "invalid_api_key"}})
        if not self.path.endswith("/responses"):
            return self._send(404, {"error": {"message": "not found"}})
        calls["n"] += 1
        time.sleep(0.2)  # pretend to think
        text = answer_for(request.get("input", ""))
        self._send(200, {
            "id": f"resp_mock_{calls['n']}", "object": "response", "created_at": int(time.time()),
            "status": "completed", "model": request.get("model"),
            "output": [{"id": f"msg_{calls['n']}", "type": "message", "role": "assistant",
                        "status": "completed",
                        "content": [{"type": "output_text", "text": text, "annotations": []}]}],
            "parallel_tool_calls": False, "tool_choice": "auto", "tools": [],
            "usage": {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2,
                      "input_tokens_details": {"cached_tokens": 0},
                      "output_tokens_details": {"reasoning_tokens": 0}},
        })


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=9000)
    port = parser.parse_args().port
    print(f"Mock LLM server on http://localhost:{port}/v1")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
