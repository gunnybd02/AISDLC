"""orchestra.lane: the parent's door to a lane, beside spawn. A plan in mode orchestra own runs each card as a
subagent of this session (utils/orchestra/lanes.py): lane opens the card's draft pull request (as spawn does), makes the
lane's own clone at <work>/lanes/p<plan>-<name>, writes the lane's ticket and its crew entry (running from now, counted
against the plan's lanes at once), and answers the Agent call to make: a short call whose prompt is a fill tag; the
hook puts the kept call in its place (the brief, the card's model, in the background) and keeps the launch."""
from __future__ import annotations

import json
import os
from typing import Any

from harness.mcp.actions.orchestra import NAME_ARG, source_url
from harness.utils.contracts import ActionContext, ActionError, McpAction, WRITE, session_of
from harness.utils.context import layers
from harness.utils.forge import fill, sessions
from harness.utils.git.facts import top
from harness.utils.git.run import GitError
from harness.utils.orchestra import crew, lanebrief, lanelife, lanes, mode
from harness.utils.orchestra import draft as drafts
from harness.utils.orchestra.card import card_of, in_force, model_of, plan_units, unit_spec
from harness.utils.plan import home, tickets
from harness.utils.plan.item_checks import run_limits

ACTIONS = [("orchestra.lane", "Lane")]
AGENT_TYPE = "general-purpose"  # a lane edits, runs and pushes: the subagent type with every tool


class Lane(McpAction):
    """orchestra.lane: start a lane of the plan in force in mode orchestra own."""
    block, name, effect = "orchestra", "lane", WRITE
    summary = ("Start a lane of the plan in force in mode orchestra own: its draft pull request, its own clone and its "
               "ticket; the answer is the Agent call to make, whose fill tag the hook fills with the brief and the "
               "card's model")
    args_schema = {"type": "object", "properties": {
        "name": NAME_ARG,
        "path": {"type": "string", "description": "the context folder whose map the card's features come from; else "
                                                  "the HARNESS_CONTEXT setting"},
        "into": {"type": "string", "description": "the folder the lanes folder is made beside; the session's working "
                                                  "folder by default"}}, "required": ["name"]}
    needs = ("plans", "session", "units", "limits", "github")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Start the lane and answer its Agent call. ActionError for a plan not in mode own, a name that is no card of
        it, a lane that may not start (started, or the lanes at once run), a card with no change paths or with the
        home's agent files, no clone of its repository here, or a draft or clone that cannot be made."""
        sid, port, name = session_of(ctx), ctx.ports["plans"], str(args["name"])
        own = in_force(port, sid)
        if why := mode.refusal(own, "lane"):
            raise ActionError(why)
        ticket = port.ticket(sid)
        card = card_of(own, name)
        if card is None:
            raise ActionError(f"{name} is no card of plan {own.get('id')}")
        cap = mode.at_once(own, run_limits(own, ctx.ports["limits"]())["children"])
        lane = lanes.key(sid, name)
        entry = (ticket.get("crew") or {}).get(name) or {}
        if entry.get("sid") != lane or entry.get("state") in crew.ENDED:
            try:
                crew.room(ticket, name, cap)
            except ValueError as e:
                raise ActionError(str(e).replace("children run", "lanes run")) from e
        if not card.get("change"):
            raise ActionError(f"{name}'s card names no files to change: revise the card with change")
        if home.needs_home(card["change"]):
            raise ActionError(f"{name}'s card changes the home's agent files (.claude/): a lane cannot; run that card "
                              "as orchestra session")
        unit = unit_spec(card, plan_units(own, ctx.ports["units"]()))
        root = ticket["plan"].get("root") or os.getcwd()
        url = unit.get("repo") or source_url(root)
        clone = (home.clone_of(url) if url else None) or (top(root) if not unit.get("repo") else None)
        if not clone:
            raise ActionError(f"no clone of {url or 'the unit'} is in this session: clone it beside the others first")
        try:
            pr = drafts.open_draft(port, sid, card, unit, ctx.ports["github"])
        except drafts.DraftError as e:
            raise ActionError(str(e)) from e
        number = tickets.number(ticket)
        folder = lanelife.folder_for(str(args.get("into") or os.getcwd()), number, name)
        try:
            made = lanelife.make_folder(clone, folder)
        except GitError as e:
            raise ActionError(f"the lane's clone {folder} was not made: {str(e)[-300:]}") from e
        lane_role = lanelife.role(number, ticket["draft"], card, sid, unit, pr, str(folder))
        try:
            port.write(lambda con, rec: lanelife.open_lane(con, sid, lane_role, cap,
                                                           sessions.model_id(card.get("model"))))
        except ValueError as e:
            raise ActionError(str(e)) from e
        mapped = url or home.origin_of(clone)  # any form of the URL finds the map's row
        folder_path = str(args.get("path") or os.environ.get("HARNESS_CONTEXT") or "").strip()  # the lane's impact call
        featured = layers.brief_lines(str(args.get("path") or ""), mapped, clone, list(card.get("features") or []),
                                      folder_path)
        call = {"description": f"Lane {name} of plan {number}", "subagent_type": AGENT_TYPE, "model": model_of(card),
                "run_in_background": True,
                "prompt": lanebrief.brief(number, card, str(folder), lane_role["branch"], lane_role["behaviours"], url, featured)}
        short = {"description": call["description"], "prompt": fill.keep(port, sid, "Agent", call)}
        running = crew.running(port.ticket(sid))
        return (f"Lane {name} of plan {number}: its clone is {folder} ({made}), on {lane_role['branch']}"
                + (f", its draft #{pr.get('number')}" if pr.get("number") else "") + f"; {len(running)} of {cap} lanes "
                f"run. Start it with the Agent tool and these arguments, exactly: the harness keeps the whole call (the "
                f"brief, model {model_of(card)}, in the background) and puts it in place of the fill tag. Its report "
                "comes back to you when it ends; then check it with run('orchestra', 'check', {name}).\n"
                + json.dumps(short, ensure_ascii=False, indent=1))
