"""Joint design domains and chat -> reviewed candidate -> worker contracts."""
from copy import deepcopy
import json
import unittest

from local_sim.agent import AgentService
from local_sim.optimisation import candidate_request, get_path, set_path, validate_spec, valid_candidate
from local_sim.study_journal import controller_review, decision_for, review_context, StudyReviewer
from tests.test_agent import FakeProvider, function_reply, request
from tests import test_agent_stage34 as fixtures
from tests.test_agent_stage34 import specification


def five_variables():
    return [{"path": "specimen.shell_wall_thickness_mm", "values": [.4, .5]},
            {"path": "specimen.topology", "values": ["gyroid", "primitive"]},
            *[{"path": f"specimen.cells_per_axis.{i}", "values": [1, 2]} for i in range(3)]]


def joint_spec():
    spec = specification()
    spec.update(variables=five_variables(), patience=4)
    return spec


class JointDesignValidationTests(unittest.TestCase):
    def test_eight_cad_controls_and_optional_ninth_catalogue_control(self):
        spec=joint_spec()
        spec['variables'] += [{'path':f'specimen.dimensions_mm.{i}','values':[18,20]} for i in range(3)]
        validated=validate_spec(spec)
        self.assertEqual(len(validated['variables']),8)
        self.assertEqual(validated['pool_size'],256)
        candidate=candidate_request(validated,[.4,'primitive',2,2,2,18,18,18],1)
        valid_candidate(candidate,validated)
        self.assertEqual(candidate['specimen']['dimensions_mm'],[18,18,18])
        self.assertEqual(candidate['impact'],validated['baseline']['impact'])
        # Generic catalogue comparisons remain possible; PLA-specific studies
        # omit this control, and cannot mutate any constitutive property.
        spec['variables'].append({'path':'material.id','values':['pla_assumed','steel_elastic_reference']})
        self.assertEqual(validate_spec(spec)['pool_size'],512)

    def test_dimensions_only_change_when_explicitly_in_domain_and_no_slicer_knobs(self):
        spec=validate_spec(joint_spec());candidate=deepcopy(spec['baseline'])
        candidate['specimen']['dimensions_mm'][0]=18
        with self.assertRaises(ValueError):valid_candidate(candidate,spec)
        bad=joint_spec();bad['variables'] += [{'path':'specimen.dimensions_mm','values':[[20,20,20],[18,18,18]]},
                                             {'path':'specimen.dimensions_mm.0','values':[18,20]}]
        with self.assertRaisesRegex(ValueError,'overlapping'):validate_spec(bad)
        for path in ('print.layer_height_mm','specimen.infill','material.youngs_modulus_mpa','time_step_scale','contact.platen_friction'):
            bad=joint_spec();bad['variables'][0]['path']=path
            with self.subTest(path=path),self.assertRaises(ValueError):validate_spec(bad)

    def test_five_independent_controls_round_trip_into_native_request(self):
        spec = validate_spec(joint_spec())
        candidate = candidate_request(spec, [.4, "primitive", 2, 2, 2], 1)
        valid_candidate(candidate, spec)
        self.assertEqual(candidate["specimen"]["cells_per_axis"], [2, 2, 2])
        self.assertEqual(candidate["material"], spec["baseline"]["material"])
        self.assertEqual(candidate["material"]["name"], "PLA_ASSUMED_UNCALIBRATED")
        self.assertEqual(spec["pool_size"], 32)
        self.assertNotIn("phase_radians", candidate["specimen"])
        self.assertEqual(get_path(candidate, "specimen.cells_per_axis.1"), 2)
        set_path(candidate, "specimen.cells_per_axis.1", 1)
        self.assertEqual(candidate["specimen"]["cells_per_axis"], [2, 1, 2])
        self.assertEqual(spec["baseline"]["specimen"]["cells_per_axis"], [1, 1, 1])

    def test_conflicting_controls_too_many_variables_and_invalid_axes_are_rejected(self):
        variants = []
        spec = joint_spec();spec["variables"] *= 2;variants.append(spec)
        spec = joint_spec();spec["variables"] = spec["variables"][:2]+[{"path": "specimen.relative_density", "values": [.1,.2]}];variants.append(spec)
        spec = joint_spec();spec["variables"][-1] = {"path": "specimen.cells_per_axis", "values": [[1,1,1],[2,2,2]]};variants.append(spec)
        for value in (True, 1.5, 0, -1):
            spec = joint_spec();spec["variables"][-1]["values"]=[1,value];variants.append(spec)
        for spec in variants:
            with self.subTest(variables=spec["variables"]), self.assertRaises(ValueError):validate_spec(spec)

    def test_sampling_loading_material_and_out_of_bounds_proposals_stay_pinned(self):
        spec = validate_spec(joint_spec())
        candidate = candidate_request(spec, [.4,"primitive",2,2,2],1)
        for path, value in (("specimen.samples_per_cell", 8), ("impact.drop_height_mm", 99),
                            ("material.youngs_modulus_mpa", 999), ("specimen.cells_per_axis.0",3),
                            ("specimen.cells_per_axis.0",True), ("specimen.cells_per_axis.0",2.0)):
            changed=deepcopy(candidate);set_path(changed,path,value)
            with self.subTest(path=path,value=value),self.assertRaises(ValueError):valid_candidate(changed,spec)

    def test_five_variable_grid_limit_is_enforced(self):
        spec=joint_spec()
        for variable in spec["variables"][2:]:variable["values"]=list(range(1,12))
        with self.assertRaisesRegex(ValueError,"5,000"):validate_spec(spec)


class JointChatExecutionTests(unittest.TestCase):
    setUp=fixtures.Stage34Tests.setUp
    worker=fixtures.Stage34Tests.worker
    wait=fixtures.Stage34Tests.wait

    def make_service(self):
        class LocalProvider(FakeProvider):
            def status(self):return {"configured":True,"model":"qwen3.5:35b","project":"test-local"}
            def generate(self,*args,**kwargs):
                self.declarations=args[2]
                return super().generate(*args,**kwargs)
        self.provider=LocalProvider()
        self.service=AgentService(self.app,self.store.root,provider=self.provider)
        self.app._agent=self.service
        return self.service

    def test_local_chat_runs_four_distinct_cases_with_five_controls_and_joint_reviews(self):
        service=self.make_service()
        args={"title":"Five-control test","requests_json":json.dumps(request()),"variables_json":json.dumps(five_variables()),
              "objective_metric":"peak_contact_force_n","goal":"min","max_evaluations":4,"quality_policy":"allow_incomplete",
              "constraints_json":json.dumps([{"metric":"maximum_compression_mm","op":"<=","value":.5}])}
        self.provider.replies=[function_reply("run_optimisation",args),{"text":"Study started; follow its journal.","calls":[],"tokens":1}]
        proposals=[[.4,"primitive",2,2,2],[.4,"gyroid",2,1,1],[.4,"primitive",1,2,1]]
        seen=[]
        def reviewer(context,selection,**kwargs):
            seen.append(deepcopy(context))
            result=controller_review(context)
            result.update(source="llm",rationale="Compare the measured result and change approved geometry controls jointly.")
            if context["options"]:
                result.update(next_option_id="",next_design_values_json=json.dumps(dict(zip([v['path'] for v in context['optimisation']['variables']],proposals[context['iteration']-1]))))
            return result
        service.campaigns.reviewer=reviewer
        turn=service.new_turn("Optimise all five geometry controls",execution={"policy":"run","budgets":{"max_cases":4}})
        done=self.wait(lambda:self.store.read('turns',turn['id']),lambda t:t['worker_stopped'])
        self.assertEqual(done['status'],'completed',done.get('text'))
        key=done['artifacts'][0]['campaign_id']
        record=self.wait(lambda:self.store.read('campaigns',key),lambda c:c['status']=='completed')
        self.assertEqual(len(self.tracked),4)
        self.assertEqual(len(seen),4)
        self.assertEqual(len(record['optimisation']['variables']),5)
        self.assertEqual(len(record['cases'][1]['decision']['changes']),5)
        self.assertTrue(all(c['decision'].get('source')=='llm' for c in record['cases'][1:]))
        self.assertTrue(all(c['evaluation']['eligible'] for c in record['cases']))
        self.assertEqual(record['search']['best_score'],40)
        self.assertEqual(record['cases'][0]['result']['metrics']['peak_contact_force_n'],50)
        for case in record['cases']:
            valid_candidate(case['request'],record['optimisation'])
            self.assertEqual(case['request']['material'],record['optimisation']['baseline']['material'])
        self.assertNotIn('run_optimisation', [t['name'] for t in self.provider.declarations])
        declaration=next(t for t in self.provider.declarations if t['name']=='run_agent_study')['parameters_json_schema']
        self.assertIn('request_json',declaration['properties'])
        self.assertNotIn('design_field',declaration['required'])
        capabilities=service.bootstrap()['optimisation_capabilities']
        self.assertEqual(capabilities['max_design_variables'],9)

    def proposal_context(self):
        spec=validate_spec(joint_spec())
        record={'id':'a'*12,'title':'Joint context','mode':'optimisation','optimisation':spec,'budgets':{'max_cases':4},
                'cases':[{'index':0,'name':'Baseline','request':spec['baseline'],'run_id':'b'*12,'status':'completed',
                          'result':{'metrics':{'peak_contact_force_n':50,'maximum_compression_mm':.2},'numerical_status':'checks_incomplete','checks':[]}}]}
        return review_context(record,record['cases'][0])

    def test_unlisted_joint_combination_is_accepted_but_duplicate_and_escape_rejected(self):
        context=self.proposal_context()
        values={v['path']:v['values'][-1] for v in context['optimisation']['variables']}
        values['specimen.shell_wall_thickness_mm']=.4
        review={'source':'llm','next_option_id':'','next_design_values_json':json.dumps(values),'rationale':'Joint hypothesis','expected_outcome':'Untested'}
        decision=decision_for(context,review)
        self.assertEqual(len(decision['changes']),5)
        self.assertEqual(decision['proposal_kind'],'approved_combination')
        for invalid in ({**values,'impact.drop_height_mm':0}, {**values,'specimen.cells_per_axis.0':3},
                        {k:v for k,v in values.items() if k!='specimen.topology'}, context['history'][0]['inputs']):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):decision_for(context,{**review,'next_design_values_json':json.dumps(invalid)})
        stopped=deepcopy(context);stopped.update(options=[],controller_stop_reason='Approved evaluation count reached')
        with self.assertRaises(ValueError):decision_for(stopped,review)
        with self.assertRaises(ValueError):decision_for(context,{**review,'next_option_id':'option_1'})

    def test_suggested_designs_include_joint_moves_and_local_review_uses_structured_path(self):
        context=self.proposal_context()
        counts={len(option['changes_from_incumbent']) for option in context['options']}
        self.assertIn(1,counts);self.assertIn(5,counts)
        class StructuredProvider:
            def generate_structured(self,messages,system,schema,**kwargs):
                self.schema=schema
                result=controller_review(context)
                return {'structured':{key:result[key] for key in ('summary','observations','next_option_id','rationale','expected_outcome','uncertainties')},'tokens':1}
            def generate(self,*args,**kwargs):raise AssertionError('XML tool review should not be used for local structured provider')
        provider=StructuredProvider();reviewer=StudyReviewer(provider,lambda:{'available':False})
        result=reviewer(context,{'model':'qwen3.5:35b','effort':'auto'},cancelled=lambda:False,on_text=lambda _:None)
        self.assertEqual(result['source'],'llm')
        self.assertIn('',provider.schema['properties']['next_option_id']['enum'])

    def test_structured_reviewer_accepts_complete_multi_control_proposal(self):
        context=self.proposal_context()
        values={v['path']:v['values'][-1] for v in context['optimisation']['variables']};values['specimen.shell_wall_thickness_mm']=.4
        args={'summary':'Measured 50 N.','observations':['Baseline result recorded.'],'next_option_id':'',
              'next_design_values_json':json.dumps(values),'rationale':'Try a joint approved design.','expected_outcome':'A hypothesis.','uncertainties':['Incomplete checks.']}
        provider=FakeProvider([function_reply('record_trial_review',args)])
        reviewer=StudyReviewer(provider,lambda:{'available':False})
        result=reviewer(context,{'model':'qwen3.5:35b','effort':'auto'},cancelled=lambda:False,on_text=lambda _:None)
        self.assertEqual(result['source'],'llm')
        self.assertEqual(len(decision_for(context,result)['changes']),5)

    def test_bad_multi_schema_and_overlapping_legacy_fields_create_no_campaign(self):
        service=self.make_service()
        turn=service.new_turn('Draft only');self.wait(lambda:self.store.read('turns',turn['id']),lambda t:t['worker_stopped'])
        args={'title':'Invalid','example_id':'gyroid_quick_impact','variables_json':json.dumps(five_variables()),
              'design_field':'specimen.topology','values_json':'["gyroid","primitive"]','objective_metric':'peak_contact_force_n','goal':'min','max_evaluations':2}
        # Use requests_json because this fixture does not have checked-in examples.
        args.pop('example_id');args['requests_json']=json.dumps(request())
        with self.assertRaisesRegex(ValueError,'not both'):service._tool('plan_optimisation',args,turn)
        args.pop('design_field');args.pop('values_json');args['constraints_json']='{}'
        with self.assertRaisesRegex(ValueError,'constraints_json'):service._tool('plan_optimisation',args,turn)
        self.assertEqual(self.store.list('campaigns'),[])


if __name__=='__main__':unittest.main()
