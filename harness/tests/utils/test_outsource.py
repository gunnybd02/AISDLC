"""Outside lane (utils/orchestra/outsource.py): a model called by API works a lane; every tool call and every answer's
tokens are kept in the ledger under the lane, as a subagent's are."""
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from harness.assemble.engine.ports import LedgerPort
from harness.tests import tree
from harness.tests.e2e import copy_tree
from harness.utils.orchestra import outsource

KEY = "sk-test-key-1234567890"


def answer(mid, content=None, calls=None, finish=None):
    """One Chat Completions answer, with tokens (and a finish reason when given)."""
    message = {"role": "assistant", "content": content}
    if calls:
        message["tool_calls"] = calls
    choice = {"message": message, **({"finish_reason": finish} if finish else {})}
    return {"id": mid, "choices": [choice], "usage": {"prompt_tokens": 10, "completion_tokens": 3}}


def refusal(code, message, **more):
    """An error answer: its HTTP status and the JSON body of an OpenAI-style endpoint (more fields ride beside error)."""
    return (code, {"error": {"message": message, "code": code}, **more})


def read_call(path, cid="c1"):
    """A tool call that reads a file."""
    return {"id": cid, "type": "function", "function": {"name": "read_file", "arguments": json.dumps({"path": path})}}


class Endpoint:
    """A fake endpoint: answers from a list, one per request, and keeps what it was sent."""

    def __init__(self, answers, forever=None):
        self.answers, self.forever, self.seen = list(answers), forever, []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.seen.append({"path": self.path, "auth": self.headers.get("Authorization"), "body": body})
                reply = outer.answers.pop(0) if outer.answers else outer.forever
                code, reply = reply if isinstance(reply, tuple) else (200, reply)
                data = reply.encode() if isinstance(reply, str) else json.dumps(reply).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class OutsideLaneTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.port.touch_session("s1~hello")
        self.folder = tree(self, {"a.txt": "hello from the lane\n"})
        self.sid, self.lane = "s1~hello", "hello"

    def run_loop(self, endpoint, max_steps=8, folder=None):
        """Run the loop against an endpoint in one ledger transaction."""
        return self.port.write(lambda con, rec: outsource.run_lane(
            con, self.sid, self.lane, str(folder or self.folder), "read a.txt", endpoint.url, "openai/gpt-6-luna", KEY, max_steps))

    def serve(self, *args, **kwargs):
        endpoint = Endpoint(*args, **kwargs)
        self.addCleanup(endpoint.close)
        return endpoint

    def test_s1_outsource_call_the_loop_returns_the_models_final_text(self):
        """s1.outsource.call: the task goes to <endpoint>/chat/completions with the bearer key and the model; the
        tool's result goes back; the final text is returned with the steps and the tokens."""
        endpoint = self.serve([answer("m1", calls=[read_call("a.txt")]), answer("m2", "it says hello")])
        done = self.run_loop(endpoint)
        self.assertEqual((done["text"], done["steps"], done["stop"]), ("it says hello", 2, "done"))
        self.assertEqual(done["tokens"], {"input": 20, "output": 6})
        first = endpoint.seen[0]
        self.assertEqual((first["path"], first["auth"]), ("/v1/chat/completions", f"Bearer {KEY}"))
        self.assertEqual(first["body"]["model"], "openai/gpt-6-luna")
        tool_text = endpoint.seen[1]["body"]["messages"][-1]
        self.assertEqual((tool_text["role"], tool_text["content"]), ("tool", "hello from the lane\n"))

    def test_s1_outsource_read_confined_a_path_outside_the_folder_is_refused_and_recorded(self):
        """s1.outsource.read-confined: a path that climbs out, or a tool the lane lacks, gets a refusal line, a
        denied span and no file text."""
        endpoint = self.serve([answer("m1", calls=[read_call("../secret.txt")]), answer("m2", "refused")])
        self.run_loop(endpoint)
        given = endpoint.seen[1]["body"]["messages"][-1]["content"]
        self.assertTrue(given.startswith("refused:"), given)
        spans = self.port.rows("SELECT status, name FROM pl_spans WHERE sid = ?", (self.sid,))
        self.assertEqual([(r["status"], r["name"]) for r in spans], [("denied", "read_file")])
        with self.assertRaises(outsource.Denied):
            outsource.read_file(str(self.folder), "/etc/passwd")

    def test_s1_outsource_rows_each_call_is_kept_under_the_lane_as_agent(self):
        """s1.outsource.rows: one tool-call row and one gate span per tool call, the lane as agent, and usage rows
        of the lane's key; the key is in no row."""
        endpoint = self.serve([answer("m1", calls=[read_call("a.txt")]), answer("m2", "done")])
        self.run_loop(endpoint)
        calls = self.port.rows("SELECT sid, agent, tool FROM act_tool_calls")
        self.assertEqual([(r["sid"], r["agent"], r["tool"]) for r in calls], [(self.sid, self.lane, "read_file")])
        usage = self.port.rows("SELECT SUM(tokens) AS n FROM pl_usage WHERE sid = ?", (self.sid,))
        self.assertEqual(usage[0]["n"], 26)
        every = json.dumps([self.port.rows(f"SELECT * FROM {t}") for t in ("act_tool_calls", "pl_spans", "pl_usage")])
        self.assertNotIn(KEY, every)

    def test_s1_outsource_cap_the_loop_stops_at_max_steps(self):
        """s1.outsource.cap: a model that always asks for a tool is stopped at max_steps, with stop cap."""
        endpoint = self.serve([], forever=answer("m", calls=[read_call("a.txt")]))
        done = self.run_loop(endpoint, max_steps=3)
        self.assertEqual((done["stop"], done["steps"], len(endpoint.seen)), ("cap", 3, 3))

    def test_s1_reason_a_refusal_of_the_endpoint_gives_its_reason_in_one_short_line(self):
        """s1.reason.endpoint: the error names the endpoint's message; the key, the other fields of the body and a long
        message's tail never appear; a body with no message gives the status alone."""
        wrong = refusal(400, f"deepseek/nope is not a valid model ID\nkey {KEY}", user_id="user_private_77")
        with self.assertRaises(outsource.OutsideError) as caught:
            self.run_loop(self.serve([wrong]))
        text = str(caught.exception)
        self.assertEqual(text, "the endpoint answered 400: deepseek/nope is not a valid model ID key ****")
        self.assertNotIn("user_private_77", text)
        with self.assertRaises(outsource.OutsideError) as long:
            self.run_loop(self.serve([refusal(402, "x" * 900)]))
        self.assertLessEqual(len(str(long.exception)), len("the endpoint answered 402: ") + outsource.REASON_LIMIT)
        for body in ("<html>bad gateway</html>", {"error": 5}, {"detail": "no"}):
            with self.assertRaises(outsource.OutsideError) as plain:
                self.run_loop(self.serve([(502, body)]))
            self.assertEqual(str(plain.exception), "the endpoint answered 502")

    def test_s1_reason_an_answer_with_no_text_and_no_tool_call_stops_as_empty_with_its_finish_reason(self):
        """s1.reason.empty: stop empty and the finish reason, not done and not cap; a text keeps stop done."""
        done = self.run_loop(self.serve([answer("m1", None, finish="length")]))
        self.assertEqual((done["stop"], done["text"], done["finish"], done["steps"]), ("empty", "", "length", 1))
        blank = self.run_loop(self.serve([answer("m1", "  ", finish="stop")]))
        self.assertEqual(blank["stop"], "empty")
        said = self.run_loop(self.serve([answer("m1", "hello", finish="stop")]))
        self.assertEqual((said["stop"], said["finish"]), ("done", "stop"))

    def test_s1_outsource_down_an_unreachable_endpoint_is_an_error_without_the_key(self):
        """s1.outsource.call: an endpoint that cannot be reached raises OutsideError, and the message holds no key."""
        endpoint = self.serve([])
        endpoint.close()
        with self.assertRaises(outsource.OutsideError) as caught:
            self.run_loop(endpoint)
        self.assertNotIn(KEY, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
