"""orchestra.lane_outsource: the parent's door to run a lane's task on an outside model (Luna, DeepSeek...) called by API
(utils/orchestra/outsource.py). The lane must be open already (orchestra.lane makes its clone and ticket); the endpoint is
an OpenAI-style server such as the AIsdk gateway; the key is one the user loaded in the vault, or an environment
variable the call names, used without being read.
The loop's every tool call and every answer's tokens are kept in the ledger under the lane's key, the lane as agent."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from harness.mcp.actions.orchestra import NAME_ARG
from harness.mcp.actions.secret import state_of
from harness.utils.contracts import ActionContext, ActionError, McpAction, WRITE, session_of
from harness.utils.orchestra import crew, lanes, outsource
from harness.utils.secret import vault

ACTIONS = [("orchestra.lane_outsource", "LaneOutsource")]
PROGRAM = "aisdk"  # the program a key's use line must name: # use OPENROUTER_API_KEY: aisdk


class LaneOutsource(McpAction):
    """orchestra.lane_outsource: work an open lane's task on an outside model through an API endpoint."""
    block, name, effect = "orchestra", "lane_outsource", WRITE
    summary = ("Run a task of an open lane on an outside model (Luna, DeepSeek) through an OpenAI-style endpoint such as "
               "the AIsdk gateway; the key is the user's, from the vault; each tool call and the tokens are kept in the "
               "ledger under the lane. Version one can only read files of the lane's folder")
    args_schema = {"type": "object", "properties": {
        "name": NAME_ARG,
        "task": {"type": "string", "description": "what the lane is to do, on its own"},
        "endpoint": {"type": "string", "description": "the endpoint's base URL, such as http://127.0.0.1:8787/v1"},
        "model": {"type": "string", "description": "the model id the endpoint knows, such as openai/gpt-6-luna"},
        "project": {"type": "string", "description": "the vault project that holds the key (with key; not with env)"},
        "key": {"type": "string", "description": "the key's name in that project; its use line must name aisdk"},
        "env": {"type": "string", "description": "the name of an environment variable that holds the key, instead of "
                                                 "project and key"},
        "maxSteps": {"type": "integer", "description": "the most answers the loop takes (8 by default)"}},
        "required": ["name", "task", "endpoint", "model"]}
    needs = ("plans", "ledger", "session")

    @staticmethod
    def key_of(ctx: ActionContext, args: dict[str, Any]) -> str:
        """The API key of the call: the value of the environment variable env names, else the vault's key.

        Args:
            ctx: the action's ports (the vault's state is read from them).
            args: the call's arguments (env, or project and key).

        Returns:
            The key's value.

        Raises:
            ActionError: the variable is unset or empty, project and key are not both given, or the vault does not give it.
        """
        env = str(args.get("env") or "").strip()
        if env:
            value = os.environ.get(env, "")
            if not value:
                raise ActionError(f"{env} is not set in the environment (or is empty): set it, or use project and key")
            return value
        project, name = str(args.get("project") or ""), str(args.get("key") or "")
        if not (project and name):
            raise ActionError("name the key: env (an environment variable), or project and key (the vault)")
        try:
            return vault.use(state_of(ctx), project, [name], [PROGRAM])[name]
        except vault.VaultError as e:
            raise ActionError(str(e)) from e

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Run the loop and answer its report. ActionError for a lane that is not open, a missing argument, a key the
        vault does not give, or an endpoint that fails."""
        sid, name = session_of(ctx), str(args["name"])
        task, endpoint, model = (str(args.get(k) or "").strip() for k in ("task", "endpoint", "model"))
        if not (task and endpoint and model):
            raise ActionError("task, endpoint and model are each needed")
        entry = (ctx.ports["plans"].ticket(sid) or {}).get("crew", {}).get(name) or {}
        lane = lanes.key(sid, name)
        folder = str((entry.get("lane") or {}).get("folder") or "")
        if entry.get("sid") != lane or entry.get("state") in crew.ENDED or not Path(folder).is_dir():
            raise ActionError(f"{name} is no open lane of this session: start it with orchestra.lane first")
        key = self.key_of(ctx, args)
        steps = max(1, min(int(args.get("maxSteps") or 8), 30))
        try:
            done = ctx.ports["plans"].write(lambda con, rec: outsource.run_lane(con, lane, name, folder, task, endpoint, model, key, steps))
        except outsource.OutsideError as e:
            raise ActionError(str(e)) from e
        text = vault.mask(done["text"], [key])
        if not text:
            text = (f"(the model sent no text; its finish reason: {done['finish'] or 'none given'})" if done["stop"] == "empty"
                    else "(no final text: the loop stopped at its cap)")
        return f"Lane {name} on {model}: {done['stop']} after {done['steps']} answer(s); tokens {done['tokens']}.\n{text}"
