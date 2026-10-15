"""Evidence, grounded research and adaptive search admission/lifecycle checks."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

from local_sim.agent import AgentService, MAX_MODEL_CALLS
from local_sim.agent_analysis import compare_runs, diagnose_run, plot_bundle, read_history
from local_sim.agent_research import query_text, save_research
from local_sim.agent_storage import AgentStore
from local_sim.campaigns import CampaignManager, revision
from local_sim.config import resolve_case
from local_sim.optimisation import evaluate, next_candidate, update_search, validate_spec, valid_candidate
from local_sim.pipeline import _save, _state
from local_sim.web import SimulationApp
from tests.test_agent import FakeProvider, FakeSolver, function_reply, request


def specification():
    return {"baseline": request(), "variables": [{"path": "specimen.shell_wall_thickness_mm", "values": [.4, .5, .6]}],
            "objectives": [{"metric": "peak_contact_force_n", "goal": "min", "weight": 1, "scale": 100}],
            "constraints": [{"metric": "maximum_compression_mm", "op": "<=", "value": .5}],
            "quality_policy": "allow_incomplete", "patience": 4, "min_improvement": .001}


class ResearchProvider(FakeProvider):
    def research(self, query, **kwargs):
        self.last_selection = kwargs.get("selection")
        self.queries = getattr(self, "queries", []) + [query]
        return {"text": "A sourced interpretation, not a calibrated material law.", "tokens": 20, "grounding": {
            "grounding_chunks": [{"web": {"uri": "https://example.org/paper", "title": "Original paper"}}],
            "grounding_supports": [{"segment": {"text": "A sourced interpretation"}, "grounding_chunk_indices": [0]}],
            "web_search_queries": [query], "search_entry_point": {"rendered_content": "<div>Search suggestions</div>"}}}


class Stage34Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.app = SimulationApp(self.root, solver=FakeSolver())
        self.addCleanup(self.app.close)
        self.store = AgentStore(self.app.jobs / "_agent")
        self.duration = .025
        self.gate = None
        self.quality = "checks_incomplete"
        self.tracked = []
        self.app._work = self.worker

    def worker(self, key, action):
        directory = self.app.directory(key)
        directory.mkdir(exist_ok=True)
        job = json.loads((directory.parent / "job.json").read_text())
        token = self.app.cancellations[key]
        self.tracked.append(key)
        _save(directory / "request.json", job["request"])
        _save(directory / "case.json", resolve_case(job["request"]))
        _state(directory, "solving")
        until = time.monotonic() + self.duration
        while (time.monotonic() < until or self.gate is not None and not self.gate.is_set()) and not token.event.is_set():
            time.sleep(.01)
        wall = job["request"]["specimen"]["shell_wall_thickness_mm"]
        _save(directory / "summary.json", {"metrics": {"peak_contact_force_n": wall * 100, "maximum_compression_mm": .2},
                                           "checks": [], "notes": [], "numerical_status": self.quality})
        _save(directory / "metadata.json", {"mass_kg": .01 * wall})
        status = "cancelled" if token.event.is_set() else "completed"
        _state(directory, status)
        with self.app.lock:
            job["status"] = status
            _save(directory.parent / "job.json", job)
            self.app.cancellations.pop(key, None)
            if self.app.active_job_id == key:
                self.app.active_job_id = None

    def manager(self):
        manager = CampaignManager(self.app, self.store)
        self.addCleanup(manager.close)
        return manager

    def wait(self, function, predicate, timeout=7):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            value = function()
            if predicate(value):
                return value
            time.sleep(.02)
        self.fail("Timed out: " + repr(value))

    def start(self, manager, spec=None, **limits):
        draft = manager.create_optimisation(spec or specification(), limits={"max_cases": 3, **limits})
        manager.preview(draft["id"])
        manager.approve(draft["id"], draft["revision"])
        return draft["id"]

    def fixture(self, name="fixture", test_type="impact", quality="checks_incomplete"):
        req = request(name)
        req["test_type"] = test_type
        result = self.app.submit(req, "run")
        self.wait(lambda: self.app.state(result["id"]), lambda value: value.get("worker_stopped"))
        directory = self.app.directory(result["id"])
        _save(directory / "metadata.json", {"height_mm": 20, "footprint_area_mm2": 100, "mass_kg": .01})
        _save(directory / "summary.json", {"metrics": {"peak_contact_force_n": 100, "maximum_compression_mm": 2},
                                          "checks": [{"name": "convergence", "status": "unavailable", "detail": "Independent verification required"}], "numerical_status": quality})
        (directory / "history.csv").write_text("time_s,contact_force_n,platen_displacement_mm,internal_energy_j\n0,0,0,0\n0.001,100,2,0.1\n0.002,20,1,0.2\n")
        return result["id"]

    def test_objective_must_be_selected_and_loading_variables_are_forbidden(self):
        bad = specification()
        bad["objectives"] = []
        with self.assertRaises(ValueError): validate_spec(bad)
        for path in ("impact.drop_height_mm", "time_step_scale", "specimen.samples_per_cell", "specimen.dimensions_mm", "numerics.contact_damping"):
            bad = specification()
            bad["variables"][0]["path"] = path
            with self.subTest(path=path), self.assertRaises(ValueError): validate_spec(bad)

    def test_finite_grid_values_baseline_membership_and_count_are_validated(self):
        for values in ([.4, .6], [.5, .5], [.5, 1, 1.0], [.5, float("nan")], [.5, True], [.5, -1]):
            bad = specification();bad["variables"][0]["values"] = values
            with self.subTest(values=values), self.assertRaises(ValueError): validate_spec(bad)
        bad = specification();bad["variables"] *= 2
        with self.assertRaises(ValueError): validate_spec(bad)
        bad = specification();bad["variables"] = [{"path":"specimen.cells_per_axis", "values":[[1,1,1],1]}]
        with self.assertRaises(ValueError): validate_spec(bad)

    def test_canonical_baseline_freezes_defaults_and_candidate_cannot_change_loading(self):
        spec = validate_spec(specification())
        candidate = deepcopy(spec["baseline"])
        candidate["specimen"]["shell_wall_thickness_mm"] = .4
        valid_candidate(candidate, spec)
        candidate["impact"]["drop_height_mm"] += 10
        with self.assertRaises(ValueError): valid_candidate(candidate, spec)

    def test_material_and_topology_domains_resolve_with_no_custom_material_mutation(self):
        spec = specification()
        spec["variables"] = [{"path": "specimen.topology", "values": ["gyroid", "diamond"]}]
        validated = validate_spec(spec)
        self.assertNotIn("phase_radians", validated["baseline"]["specimen"])
        spec["variables"] = [{"path": "material.id", "values": ["pla_assumed", "invalid_material"]}]
        with self.assertRaises(ValueError): validate_spec(spec)

    def test_constraints_missing_metrics_and_failed_checks_never_rank(self):
        spec = validate_spec(specification())
        case = {"status": "completed", "result": {"numerical_status": "checks_incomplete", "metrics": {"peak_contact_force_n": 40, "maximum_compression_mm": .2}, "checks": []}}
        self.assertEqual(evaluate(case, spec)["score"], .4)
        case["result"]["checks"] = [{"status": "failed"}]
        self.assertFalse(evaluate(case, spec)["eligible"])
        case["result"]["checks"] = [];case["result"]["metrics"]["maximum_compression_mm"] = .6
        self.assertFalse(evaluate(case, spec)["eligible"])
        case["result"]["metrics"]["maximum_compression_mm"] = None
        self.assertFalse(evaluate(case, spec)["eligible"])

    def test_strict_quality_policy_excludes_incomplete_results(self):
        spec = validate_spec(specification());spec["quality_policy"] = "require_passed"
        case = {"status": "completed", "result": {"numerical_status": "checks_incomplete", "metrics": {"peak_contact_force_n": 40, "maximum_compression_mm": .2}}}
        self.assertFalse(evaluate(case, spec)["eligible"])
        case["result"]["numerical_status"] = "checks_failed"
        spec["quality_policy"] = "allow_incomplete"
        self.assertFalse(evaluate(case, spec)["eligible"])

    def test_draft_preview_requires_approval_and_binds_specification_not_dynamic_cases(self):
        manager = self.manager();draft = manager.create_optimisation(specification(), limits={"max_cases": 3})
        before = revision(draft);manager.preview(draft["id"])
        self.assertEqual(self.tracked, [])
        draft["cases"].append(deepcopy(draft["cases"][0]))
        self.assertEqual(revision(draft), before)
        draft["optimisation"]["constraints"][0]["value"] = 10
        self.assertNotEqual(revision(draft), before)
        with self.assertRaises(RuntimeError): manager.approve(draft["id"], "stale")

    def test_three_adaptive_cases_rank_real_evidence_and_never_repeat(self):
        manager = self.manager();key = self.start(manager)
        record = self.wait(lambda: self.store.read("campaigns", key), lambda value: value["status"] == "completed")
        self.assertEqual(len(record["cases"]), 3)
        self.assertEqual(len(set(self.tracked)), 3)
        self.assertEqual(record["search"]["feasible_count"], 3)
        best = record["cases"][record["search"]["best_index"]]
        self.assertEqual(best["request"]["specimen"]["shell_wall_thickness_mm"], .4)
        self.assertEqual(best["evaluation"]["score"], .4)
        self.assertTrue(best["evaluation"]["provisional"])
        with self.assertRaises(RuntimeError): manager.approve(key, record["revision"])

    def test_pause_before_next_proposal_then_resume_remaining_budget(self):
        manager = self.manager();self.gate = threading.Event();self.addCleanup(self.gate.set)
        key = self.start(manager)
        self.wait(lambda: self.store.read("campaigns", key), lambda value: value.get("active_run_id"))
        manager.control(key, "pause");self.gate.set()
        paused = self.wait(lambda: self.store.read("campaigns", key), lambda value: value["status"] == "paused")
        self.assertEqual(len(paused["cases"]), 1)
        self.assertEqual(paused["cases"][0]["status"], "completed")
        manager.control(key, "resume")
        complete = self.wait(lambda: self.store.read("campaigns", key), lambda value: value["status"] == "completed")
        self.assertEqual(len(complete["cases"]), 3)

    def test_cancel_stops_owned_worker_and_adds_no_future_design(self):
        manager = self.manager();self.duration = 3;key = self.start(manager)
        self.wait(lambda: self.store.read("campaigns", key), lambda value: value.get("active_run_id"))
        manager.control(key, "cancel")
        result = self.wait(lambda: self.store.read("campaigns", key), lambda value: value["status"] == "cancelled")
        self.assertEqual(len(result["cases"]), 1)
        self.assertIsNone(self.app.active_job_id)

    def test_future_workload_cap_rejection_creates_no_native_job(self):
        manager = self.manager();spec = specification();spec["variables"] = [{"path": "specimen.cells_per_axis", "values": [[1,1,1],[2,2,2]]}]
        key = self.start(manager, spec, max_nodes=300)
        result = self.wait(lambda: self.store.read("campaigns", key), lambda value: value["status"] == "completed_with_failures")
        self.assertEqual(result["cases"][1]["status"], "rejected_limits")
        self.assertIsNone(result["cases"][1]["run_id"])
        self.assertEqual(len(self.tracked), 1)
        self.assertGreater(result["cases"][1]["preflight"]["mesh"]["node_count"], 300)

    def test_patience_and_target_stop_without_spending_remaining_evaluations(self):
        manager = self.manager();spec = specification();spec["target_score"] = .6
        key = self.start(manager, spec)
        result = self.wait(lambda: self.store.read("campaigns", key), lambda value: value["status"] == "completed")
        self.assertEqual(len(result["cases"]), 1)
        self.assertIn("target", result["stop_reason"])

    def test_unqualified_campaign_has_no_best_and_stops_at_patience(self):
        manager = self.manager();spec = specification();spec["quality_policy"] = "require_passed";spec["patience"] = 1
        key = self.start(manager, spec)
        result = self.wait(lambda: self.store.read("campaigns", key), lambda value: value["status"] == "completed")
        self.assertIsNone(result["search"]["best_index"])
        self.assertEqual(len(result["cases"]), 1)

    def test_pareto_nondominance_is_separate_from_weighted_ranking(self):
        spec = validate_spec(specification());spec["objectives"].append({"metric": "specimen_mass_kg", "goal": "max", "scale": 1})
        record = {"optimisation": spec, "cases": []}
        for index,(force,mass) in enumerate([(40,.01),(50,.02),(60,.005)]):
            record["cases"].append({"index": index, "status": "completed", "run_id": str(index), "result": {"numerical_status": "checks_passed", "metrics": {"peak_contact_force_n": force, "maximum_compression_mm": .2, "specimen_mass_kg": mass}}})
        update_search(record)
        self.assertEqual(record["search"]["pareto_indices"], [0,1])

    def test_statistics_preserve_spike_and_report_exact_peak_time(self):
        key = self.fixture();path = self.app.directory(key) / "history.csv"
        path.write_text("time_s,contact_force_n\n"+"\n".join(f"{i/1000},{1000 if i==537 else 0}" for i in range(1000)))
        history = read_history(self.app, key, ["time_s","contact_force_n"], 20)
        self.assertIn(1000, history["columns"]["contact_force_n"])
        self.assertEqual(history["statistics"]["contact_force_n"]["max_at_time_s"], .537)
        self.assertLessEqual(history["displayed_rows"], 20)

    def test_compression_stress_strain_uses_recorded_force_displacement_and_geometry(self):
        key = self.fixture(test_type="compression")
        data = read_history(self.app, key, ["engineering_strain", "engineering_stress_mpa"])
        self.assertEqual(data["columns"]["engineering_strain"], [0,.1,.05])
        self.assertEqual(data["columns"]["engineering_stress_mpa"], [0,1,.2])
        self.assertIn("Recorded", data["provenance"]["engineering_strain"])

    def test_overlay_retains_native_grids_and_rejects_mixed_y_units(self):
        one,two = self.fixture("One"),self.fixture("Two")
        (self.app.directory(two)/"history.csv").write_text("time_s,contact_force_n,internal_energy_j\n0,0,0\n.003,30,.1")
        plot = plot_bundle(self.app, [one,two])
        self.assertEqual(len(plot["series"][0]["x"]), 3)
        self.assertEqual(len(plot["series"][1]["x"]), 2)
        with self.assertRaises(ValueError): plot_bundle(self.app,[one],y_fields=["contact_force_n","internal_energy_j"])

    def test_comparison_and_diagnosis_attach_input_differences_and_check_evidence(self):
        one,two = self.fixture("One"),self.fixture("Two")
        case = json.loads((self.app.directory(two)/"case.json").read_text());case["specimen"]["shell_wall_thickness_mm"] = .6
        _save(self.app.directory(two)/"case.json",case)
        comparison = compare_runs(self.app,[one,two])
        self.assertIn("specimen.shell_wall_thickness_mm",[item["field"] for item in comparison["input_differences"]])
        (self.app.directory(one)/"engine.stderr.log").write_text("FATAL: missing runtime DLL module could not be found")
        diagnosis = diagnose_run(self.app,one)
        self.assertTrue(any(item["kind"]=='missing_library' for item in diagnosis["findings"]))
        self.assertTrue(any(item["kind"]=='numerical_check' for item in diagnosis["findings"]))

    def test_research_sources_support_mapping_and_unsafe_urls_are_explicit(self):
        response = ResearchProvider().research('test public query')
        response['grounding']['grounding_chunks'].append({'web':{'uri':'javascript:alert(1)','title':'Unsafe'}})
        record = save_research(self.store,'test public query',response,'qa')
        self.assertEqual(record['status'],'grounded');self.assertEqual(len(record['sources']),1)
        self.assertEqual(record['supports'][0]['source_indices'],[0])
        self.assertEqual(save_research(self.store,'unknown query',{'text':'No metadata'},'qa')['status'],'ungrounded')
        for query in ('x','access_token=secret','Bearer secret'):
            with self.assertRaises(ValueError): query_text(query)

    def test_web_permission_defaults_off_and_request_limit_is_enforced(self):
        service = AgentService(self.app,self.store.root,provider=ResearchProvider());self.addCleanup(service.close)
        turn = service.new_turn('A plain conversation')
        self.wait(lambda: self.store.read('turns',turn['id']),lambda value:value['worker_stopped'])
        with self.assertRaises(PermissionError): service._tool('research_web',{'query':'Public research'},turn)
        turn['allow_web'] = True
        current = self.store.read('turns',turn['id']);current['model_calls']=MAX_MODEL_CALLS-1;self.store.save('turns',current)
        with self.assertRaises(ValueError): service._tool('research_web',{'query':'Public research'},turn)

    def test_direct_research_turn_saves_sources_and_uses_one_provider_request(self):
        provider=ResearchProvider();service=AgentService(self.app,self.store.root,provider=provider);self.addCleanup(service.close)
        turn=service.new_turn('Public question',allow_web=True,research_query='Public question')
        done=self.wait(lambda:self.store.read('turns',turn['id']),lambda value:value['worker_stopped'])
        self.assertEqual(done['status'],'completed');self.assertEqual(done['model_calls'],1)
        self.assertEqual(done['research_calls'],1);self.assertEqual(len(provider.queries),1)
        self.assertEqual(done['artifacts'][0]['kind'],'research')
        self.assertEqual(self.tracked,[])

    def test_chat_grounded_research_counts_against_total_model_budget(self):
        provider=ResearchProvider([function_reply('research_web',{'query':'Public research'}),{'text':'Cited public evidence.', 'calls':[], 'tokens':5}])
        service=AgentService(self.app,self.store.root,provider=provider);self.addCleanup(service.close)
        turn=service.new_turn('Research publicly with sources',allow_web=True)
        done=self.wait(lambda:self.store.read('turns',turn['id']),lambda value:value['worker_stopped'])
        self.assertEqual(done['model_calls'],3);self.assertEqual(done['status'],'completed')
        self.assertEqual(done['artifacts'][0]['kind'],'research')

    def test_llm_can_only_draft_optimisation_and_user_execution_remains_separate(self):
        provider=FakeProvider([function_reply('create_optimisation',{'title':'Draft search','specification_json':json.dumps(specification())}),{'text':'Review and approve the draft.', 'calls':[], 'tokens':5}])
        service=AgentService(self.app,self.store.root,provider=provider);self.addCleanup(service.close)
        turn=service.new_turn('Minimise peak force across these allowed walls')
        done=self.wait(lambda:self.store.read('turns',turn['id']),lambda value:value['worker_stopped'])
        self.assertEqual(done['status'],'completed');self.assertEqual(self.tracked,[])
        record=self.store.read('campaigns',done['artifacts'][0]['campaign_id'])
        self.assertEqual(record['mode'],'optimisation');self.assertEqual(record['status'],'draft')


if __name__ == '__main__':
    unittest.main()
