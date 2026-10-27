"""Chat execution permissions and compact adapters to the bounded campaign worker.

The model proposes work; only explicit message permissions or the existing
revision-checked approval endpoint can admit it to the real simulation queue.
"""
from copy import deepcopy
import json

from .agent_storage import identifier, digest
from .campaigns import budgets, summary
from .optimisation import METRICS

# Zero disables optional legacy budgets. New chat studies expose only count and mesh caps.
CHAT_BUDGETS = {"max_cases": 20, "per_case_seconds": 0, "total_seconds": 0,
                "max_nodes": 100000, "max_triangles": 200000, "max_animation_frames": 0,
                "max_disk_mb": 0, "min_free_disk_mb": 0}


def execution_settings(value=None):
    if value is None:
        value = {}
    if not isinstance(value, dict) or set(value) - {"policy", "budgets"}:
        raise ValueError("Execution settings use policy and budgets")
    policy = value.get("policy", "review")
    if policy not in ("review", "run"):
        raise ValueError("Execution policy must be review or run")
    supplied = value.get("budgets", {})
    if not isinstance(supplied, dict):
        raise ValueError("Execution budgets must be an object")
    return {"policy": policy, "budgets": budgets({**CHAT_BUDGETS, **supplied})}


class ChatExecution:
    def __init__(self, service):
        self.service = service

    def attach(self, turn, record):
        s = self.service
        with s.campaigns.lock:
            latest = s.store.read("campaigns", record["id"])
            if not latest.get("session_id"):
                messages = s.store.read("sessions", turn["session_id"])["messages"]
                task = next((m["text"] for m in messages if m.get("turn_id") == turn["id"] and m["role"] == "user"), None)
                latest.update(session_id=turn["session_id"], turn_id=turn["id"], llm=deepcopy(turn.get("llm")), user_task=task)
                s.store.save("campaigns", latest)
        with s.lock:
            current = s.store.read("turns", turn["id"])
            if not any(a.get("campaign_id") == record["id"] for a in current["artifacts"]):
                s._add_artifact(turn["id"], {"kind": "campaign", "id": identifier(),
                    "campaign_id": record["id"], "title": record["title"]})

    def start(self, turn, key):
        s = self.service
        record = s.store.read("campaigns", key)
        # Keep this policy server-side; no function argument can grant authority.
        settings = s.store.read("turns", turn["id"]).get("execution", execution_settings())
        if settings["policy"] != "run" or turn.get("mode", "chat") != "chat":
            self.attach(turn, record)
            return summary(record) | {"execution": "review_required", "message":
                "No simulation started. Check the workload and use Approve & start on the attached chat card, or explicitly enable Run within limits for a new message."}
        with s.lock:
            current = s.store.read("turns", turn["id"])
            previous = current.get("execution_campaign_id")
            if previous and previous != key:
                raise PermissionError("Only one campaign may execute per message. Follow the already attached study; send a new command for another campaign.")
            stop = s.stop_events.get(turn["id"])
            if stop and stop.is_set():
                raise RuntimeError("Response was stopped before execution approval")
            if record.get("session_id") not in (None, turn["session_id"]):
                raise PermissionError("This study belongs to another conversation; review it explicitly from its card")
            for name, maximum in settings["budgets"].items():
                value = record["budgets"].get(name, maximum)
                if maximum and (value < maximum if name == "min_free_disk_mb" else value == 0 or value > maximum):
                    raise PermissionError(f"{name} exceeds this message's approved execution limit ({maximum}). Create a smaller draft; limits cannot be raised by the model.")
            current["execution_campaign_id"] = key
            s.store.save("turns", current)
        self.attach(turn, record)
        if record["status"] != "draft":
            return summary(record) | {"message": "Existing study retained; no duplicate launch."}
        s._event(turn["id"], "Checking exact mesh counts and execution limits before admission", kind="action", campaign_id=key)
        checked = s.campaigns.preview(key)
        # Cancellation may arrive during geometry sampling. Recheck before submit.
        with s.lock:
            if stop and stop.is_set():
                raise RuntimeError("Response stopped during preflight; the study remains a draft")
            started = s.campaigns.approve(key, checked["revision"])
        s._event(turn["id"], "Simulation queue started. The study card now tracks native solver progress independently of this reply.", kind="observation", campaign_id=key)
        return summary(started) | {"budgets": started["budgets"], "message":
            "Real campaign worker started. Do not poll repeatedly with model tools. The chat card streams progress, logs and measured results. Completion is not numerical validation."}

    def requests(self, args, turn):
        sources = [key for key in ("import_id", "example_id", "requests_json") if key in args]
        if len(sources) != 1:
            raise ValueError("Choose exactly one source: import_id, example_id or requests_json")
        source = sources[0]
        if source == "import_id":
            item = self.service.store.read("imports", args[source])
            if not item["cases"] or any(not row["valid"] for row in item["validations"]) or item["notes"]:
                raise ValueError("The imported file must contain valid configurations without unresolved import notes")
            return deepcopy(item["cases"])
        if source == "example_id":
            return [self.service._tool("get_example", {source: args[source]}, turn)["request"]]
        value = json.loads(args[source])
        return value if isinstance(value, list) else [value]

    def limits(self, turn):
        return self.service.store.read("turns", turn["id"]).get("execution", execution_settings())["budgets"]

    def perform(self, name, args, turn):
        s = self.service
        if name in ("run_agent_study", "plan_agent_study"):
            fingerprint = digest({"tool": "agent_study", "args": args})
            current = s.store.read("turns", turn["id"])
            cached = current.get("execution_drafts", {}).get(fingerprint)
            if cached:
                return self.start(turn, cached) if name == "run_agent_study" else summary(s.store.read("campaigns", cached))
            limits = deepcopy(self.limits(turn))
            if args["max_simulations"] > limits["max_cases"]:
                raise ValueError("max_simulations exceeds the message's resource budget")
            limits["max_cases"] = args["max_simulations"]
            record = s.campaigns.create_agent_study(json.loads(args["request_json"]), title=args["title"],
                         objective=args["objective"], instructions=args.get("instructions", ""),
                         rationale=args["rationale"], limits=limits, source_ids=turn.get("import_ids", []))
            self.attach(turn, record)
            with s.lock:
                latest = s.store.read("turns", turn["id"])
                latest.setdefault("execution_drafts", {})[fingerprint] = record["id"]
                s.store.save("turns", latest)
            return self.start(turn, record["id"]) if name == "run_agent_study" else summary(record) | {
                "message": "Agent-led study drafted; approve the exact baseline and resource limits in its chat card."}
        if name == "run_optimisation":
            planned = self.perform("plan_optimisation", args, turn)
            return self.start(turn, planned["id"])
        if name == "start_campaign":
            return self.start(turn, args["campaign_id"])
        if name == "cancel_campaign":
            if turn.get("mode", "chat") != "chat":
                raise PermissionError("Use Chat mode or the study's Cancel button to change execution")
            record = s.store.read("campaigns", args["campaign_id"])
            if not record.get("session_id"):
                session = s.session(turn["session_id"])
                if any(a.get("campaign_id") == record["id"] for message in session["messages"] for a in message.get("artifacts", [])):
                    self.attach(turn, record)
                    record = s.store.read("campaigns", record["id"])
            if record.get("session_id") != turn["session_id"]:
                raise PermissionError("Only a study linked to this chat can be cancelled by its agent")
            return summary(s.campaigns.control(record["id"], "cancel"))
        fingerprint = digest({"tool": name, "args": args})
        current = s.store.read("turns", turn["id"])
        cached = current.get("execution_drafts", {}).get(fingerprint)
        if cached:
            return self.start(turn, cached) if name == "run_simulations" else summary(s.store.read("campaigns", cached))
        source_ids = [args["import_id"]] if args.get("import_id") else turn.get("import_ids", [])
        if name == "run_simulations":
            requests = self.requests(args, turn)
            record = s.campaigns.create(requests, title=args["title"], action=args.get("action", "run"),
                limits=self.limits(turn), source_ids=source_ids)
        elif name == "plan_optimisation":
            limits = self.limits(turn)
            if args["max_evaluations"] > limits["max_cases"]:
                raise ValueError("max_evaluations exceeds this message's maximum simulations. Reduce the search or change the composer limit before sending a new command.")
            limits["max_cases"] = args["max_evaluations"]
            baselines = self.requests(args, turn)
            if "requests_json" in args and len(baselines) != 1:
                raise ValueError("Provide one baseline request for optimisation, not a batch")
            baseline = baselines[0]
            metric = args["objective_metric"]
            if metric not in METRICS:
                raise ValueError("objective_metric must be one of: " + ", ".join(METRICS))
            if "variables_json" in args:
                if "design_field" in args or "values_json" in args:
                    raise ValueError("Use variables_json OR the legacy design_field + values_json pair, not both")
                variables = json.loads(args["variables_json"])
            else:
                if "design_field" not in args or "values_json" not in args:
                    raise ValueError("Provide variables_json with 1-9 independent {path,values} controls, or design_field together with values_json")
                variables = [{"path": args["design_field"], "values": json.loads(args["values_json"])}]
            constraints = json.loads(args["constraints_json"]) if "constraints_json" in args else []
            if not isinstance(constraints, list):
                raise ValueError("constraints_json must encode a list of {metric,op,value} constraints")
            spec = {"baseline": baseline,
                "variables": variables,
                "objectives": [{"metric": metric, "goal": args["goal"], "weight": 1, "scale": 1}],
                "constraints": constraints, "quality_policy": args.get("quality_policy", "require_passed"),
                "patience": limits["max_cases"]}
            if "max_compression_mm" in args:
                spec["constraints"].append({"metric": "maximum_compression_mm", "op": "<=", "value": args["max_compression_mm"]})
            if "target_value" in args:
                spec["target_score"] = args["target_value"] * (1 if args["goal"] == "min" else -1)
            record = s.campaigns.create_optimisation(spec, title=args["title"], limits=limits, source_ids=source_ids)
        else:
            raise PermissionError("Unknown execution action")
        self.attach(turn, record)
        with s.lock:
            current = s.store.read("turns", turn["id"])
            current.setdefault("execution_drafts", {})[fingerprint] = record["id"]
            s.store.save("turns", current)
        if name == "run_simulations":
            return self.start(turn, record["id"])
        return summary(record) | {"specification": record["optimisation"], "message":
            "Bounded optimisation created. If the user requested execution and this message permits it, call start_campaign with this ID; otherwise use the attached approval card."}
