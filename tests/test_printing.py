"""Solid geometry, provenance, package and HTTP contracts; no FE solver/LLM calls."""
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import struct
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

from local_sim import printing
from local_sim.printing import thicken, audit_solid, _intersects, PrintExportService
from tests import test_web_server as web_fixtures


def plane():
    return {"vertices_mm": [[0,0,0],[2,0,0],[2,3,0],[0,3,0]], "triangles": [[1,2,3],[1,3,4]],
            "index_base": 1, "shell_wall_thickness_mm": .4, "loading_axis": "z",
            "dimensions_mm": [2,3,1], "topology": "fixture", "cells_per_axis": [1,1,1], "phase_radians": [0,0,0]}


class SolidTests(unittest.TestCase):
    def test_atomic_save_retries_windows_file_locks_and_removes_temporary_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'status.json';path.write_text('{"old":true}')
            replace=Path.replace;attempts=[]
            def sharing_lock(source,target):
                attempts.append(1)
                if len(attempts)<3:raise PermissionError('Windows sharing violation')
                return replace(source,target)
            with patch.object(Path,'replace',sharing_lock),patch.object(printing.time,'sleep'):
                printing.save(path,{'status':'completed'})
            self.assertEqual(json.loads(path.read_text()),{'status':'completed'})
            self.assertEqual(len(attempts),3)
            self.assertEqual(list(Path(tmp).glob('*.tmp')),[])
            with patch.object(Path,'replace',side_effect=PermissionError('Locked')),patch.object(printing.time,'sleep'):
                with self.assertRaises(PermissionError):printing.save(path,{'bad':'new'})
            self.assertEqual(json.loads(path.read_text()),{'status':'completed'})
            self.assertEqual(list(Path(tmp).glob('*.tmp')),[])

    def test_audit_reports_measured_work_and_eta_scope(self):
        v,f,_=thicken(plane());updates=[]
        audit_solid(v,f,lambda p,s,**fields:updates.append((p,s,fields)))
        self.assertEqual(updates[-1][2]['activity']['completed'],len(f))
        self.assertEqual(updates[-1][2]['activity']['total'],len(f))
        self.assertIn('file generation follows',updates[-1][2]['activity']['scope'])
        self.assertIsNone(updates[0][2]['activity']['eta_seconds'])

    def test_planar_sheet_has_exact_thickness_volume_and_oriented_caps(self):
        mesh=plane();before=deepcopy(mesh)
        v,f,construction=thicken(mesh)
        checks=audit_solid(v,f)
        self.assertEqual(mesh,before)
        self.assertTrue(checks['watertight']);self.assertTrue(checks['consistent_orientation'])
        self.assertEqual(checks['connected_components'],1)
        self.assertAlmostEqual(checks['volume_mm3'],2*3*.4)
        self.assertEqual(construction['boundary_edge_count'],4)
        self.assertAlmostEqual(construction['source_face_normal_separation_mm']['minimum'],.4)
        self.assertAlmostEqual(np.ptp(v,axis=0)[2],.4)

    def test_solid_audit_rejects_open_geometry(self):
        m=plane()
        with self.assertRaisesRegex(ValueError,'watertight'):
            audit_solid(np.array(m['vertices_mm'],float),np.array(m['triangles'])-1)

    def test_invalid_input_is_rejected_without_repair(self):
        cases=[]
        a=plane();a['triangles']=[[1,1,2]];cases.append(a)
        a=plane();a['triangles']=[[1,2,9]];cases.append(a)
        a=plane();a['triangles']=[[1.,2.,3.]];cases.append(a)
        a=plane();a['vertices_mm'][0][0]=float('nan');cases.append(a)
        a=plane();a['shell_wall_thickness_mm']=-.2;cases.append(a)
        a=plane();a['shell_wall_thickness_mm']=True;cases.append(a)
        a=plane();a['triangles'].append([1,2,3]);cases.append(a)
        for mesh in cases:
            with self.subTest(mesh=str(mesh)[:50]),self.assertRaises(ValueError):thicken(mesh)

    def test_coplanar_and_crossing_triangle_intersections(self):
        a=np.array([[[0.,0,0],[2,0,0],[0,2,0]]])
        coplanar=np.array([[[.3,.3,0],[1,.3,0],[.3,1,0]]])
        outside=coplanar+[4,4,0]
        crossing=np.array([[[.5,.5,-1],[.5,.5,1],[1,1,0]]])
        self.assertTrue(_intersects(a,coplanar,1e-8)[0])
        self.assertTrue(_intersects(a,crossing,1e-8)[0])
        self.assertFalse(_intersects(a,outside,1e-8)[0])

    def test_disconnected_solids_are_rejected(self):
        v,f,_=thicken(plane())
        with self.assertRaisesRegex(ValueError,'disconnected'):
            audit_solid(np.concatenate([v,v+[8,0,0]]),np.concatenate([f,f+len(v)]))

    def test_nozzle_profile_is_explicit_and_does_not_reject_thin_walls(self):
        self.assertFalse(printing.options()['nozzle_confirmed'])
        self.assertEqual(printing.options()['nozzle_diameter_mm'],.4)
        for value in [True,.3,float('nan'),'0.4']:
            with self.assertRaises(ValueError):printing.options({'nozzle_diameter_mm':value})
        with self.assertRaises(ValueError):printing.options({'nozzle_confirmed':'yes'})
        with self.assertRaises(ValueError):printing.options({'printer':'other'})

    def test_geometry_budget_checked_before_expansion(self):
        with patch.object(printing,'MAX_TRIANGLES',1),self.assertRaisesRegex(ValueError,'budget'):
            thicken(plane())


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.source=self.root/'curated';self.source.mkdir()
        (self.source/'mesh.json').write_text(json.dumps(plane()))
        (self.source/'case.json').write_text(json.dumps({'material':{'density_kg_m3':1240}}))
        self.detail={'id':'saved','name':'Saved <lattice>','state':{'status':'prepared'},'request':{'name':'Saved lattice'},
                     'case':{'material':{'density_kg_m3':1240}},'read_only':True}
        def directory(key):
            if key!='saved':raise FileNotFoundError('Unknown run')
            return self.source
        self.app=SimpleNamespace(jobs=self.root/'jobs',run_detail=lambda key: deepcopy(self.detail) if key=='saved' else directory(key),directory=directory)
        self.service=PrintExportService(self.app);self.addCleanup(self.service.close)

    def wait(self,key):
        deadline=time.monotonic()+8
        while time.monotonic()<deadline:
            r=self.service.status(key)
            if r['status'] in ['completed','failed']:return r
            time.sleep(.015)
        self.fail('Export worker timed out')

    def generate(self):
        r=self.service.submit('saved');done=self.wait(r['id'])
        self.assertEqual(done['status'],'completed',done.get('error'));return done

    def test_zip_formats_manifest_and_source_immutability(self):
        before={p.name:p.read_bytes() for p in self.source.iterdir()}
        r=self.generate();path=self.service.file(r['id'],'printing-package.zip')
        with zipfile.ZipFile(path) as z:
            self.assertEqual(set(z.namelist()),printing.FILES)
            m=json.loads(z.read('manifest.json'))
            for name,h in m['files'].items():self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(),h)
            parameters=json.loads(z.read('design_parameters.json'))
            self.assertEqual(parameters['source']['run_id'],'saved')
            self.assertEqual(parameters['source']['mesh_sha256'],hashlib.sha256(before['mesh.json']).hexdigest())
            self.assertEqual(parameters['geometry_status'],'checks_passed_review_required')
            self.assertEqual(parameters['slicing_status'],'not_sliced')
            self.assertEqual(parameters['trial_print_status'],'not_verified')
            self.assertAlmostEqual(parameters['solid_estimated_mass_kg'],2.4*1240/1e9)
            stl=z.read('specimen.stl');count=struct.unpack('<I',stl[80:84])[0]
            self.assertEqual(len(stl),84+50*count)
            self.assertEqual(count,parameters['checks']['triangle_count'])
            with zipfile.ZipFile(io.BytesIO(z.read('specimen.3mf'))) as inner:
                model=ET.fromstring(inner.read('3D/3dmodel.model'))
                self.assertEqual(model.attrib['unit'],'millimeter')
                ns={'m':'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'}
                self.assertEqual(len(model.findall('.//m:triangle',ns)),count)
                self.assertEqual(len(model.findall('.//m:vertex',ns)),parameters['checks']['vertex_count'])
                xyz=np.array([[float(v.attrib[k]) for k in ['x','y','z']] for v in model.findall('.//m:vertex',ns)])
                self.assertTrue(np.all(xyz>=0));self.assertTrue(np.allclose(xyz.ptp(axis=0) if hasattr(xyz,'ptp') else np.ptp(xyz,axis=0),parameters['outer_dimensions_mm']))
            pdf=z.read('manufacturing_report.pdf')
            self.assertTrue(pdf.startswith(b'%PDF-1.4'))
            self.assertIn(b'REVIEW REQUIRED',pdf)
            self.assertNotIn('Saved <lattice>',z.read('manufacturing_report.html').decode())
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.source.iterdir()})
        self.assertEqual(self.service.submit('saved')['id'],r['id'])
        self.assertTrue(self.service.submit('saved')['reused'])
        self.assertEqual(len(self.service.list_for_run('saved')['exports']),1)

    def test_failed_export_releases_no_artifact_and_keeps_run_intact(self):
        m=plane();m['triangles']=[[1,2,3],[1,2,4]]
        (self.source/'mesh.json').write_text(json.dumps(m));before=(self.source/'mesh.json').read_bytes()
        r=self.service.submit('saved');done=self.wait(r['id'])
        self.assertEqual(done['status'],'failed')
        with self.assertRaises(FileNotFoundError):self.service.file(r['id'],'specimen.stl')
        self.assertEqual((self.source/'mesh.json').read_bytes(),before)

    def test_cache_integrity_is_checked(self):
        r=self.generate();path=self.service.file(r['id'],'printing-package.zip');path.write_bytes(b'changed')
        with self.assertRaisesRegex(RuntimeError,'checksum'):self.service.file(r['id'],'printing-package.zip')

    def test_paths_and_in_progress_source_are_rejected(self):
        with self.assertRaises(FileNotFoundError):self.service.status('../saved')
        r=self.generate()
        with self.assertRaises(FileNotFoundError):self.service.file(r['id'],'../case.json')
        self.detail['state']['status']='solving'
        with self.assertRaisesRegex(ValueError,'prepared or completed'):self.service.submit('saved')

    def test_options_material_case_hash_and_nozzle_do_not_mutate_design(self):
        a=self.generate()
        b=self.service.submit('saved',{'nozzle_diameter_mm':.2,'nozzle_confirmed':True})
        done=self.wait(b['id']);self.assertEqual(done['status'],'completed')
        self.assertNotEqual(a['id'],b['id'])
        self.assertEqual(a['report']['outer_dimensions_mm'],done['report']['outer_dimensions_mm'])
        self.assertEqual(a['report']['construction'],done['report']['construction'])
        self.assertEqual(done['profile']['nozzle_diameter_mm'],.2)

    def test_an_active_export_rejects_another_profile_without_touching_simulations(self):
        self.service.active='f'*24
        with self.assertRaisesRegex(RuntimeError,'Another printing export'):self.service.submit('saved')
        self.assertEqual(self.detail['state']['status'],'prepared')

    def test_low_disk_space_rejects_before_queueing(self):
        with patch.object(printing.shutil,'disk_usage',return_value=SimpleNamespace(free=1024)):
            with self.assertRaisesRegex(RuntimeError,'256 MiB'):self.service.submit('saved')
        self.assertIsNone(self.service.active)
        self.assertEqual(list(self.service.root.glob('*/status.json')),[])

    def test_restart_marks_unfinished_export_failed(self):
        with patch.object(self.service.executor,'submit'):
            queued=self.service.submit('saved')
        restored=PrintExportService(self.app)
        try:
            state=restored.status(queued['id'])
            self.assertEqual(state['status'],'failed')
            self.assertIn('restart',state['error'])
            self.assertEqual(self.detail['state']['status'],'prepared')
        finally:restored.close()

    def test_polling_uses_memory_snapshots_and_completed_elapsed_time_is_fixed(self):
        done=self.generate()
        with patch.object(printing,'read',side_effect=AssertionError('Status polling must not reopen files')):
            a=self.service.status(done['id']);a['stage']='mutated copy'
            b=self.service.status(done['id'])
        self.assertNotEqual(b['stage'],'mutated copy')
        self.assertFalse(b['timing']['worker_alive'])
        self.assertEqual(a['timing']['elapsed_seconds'],b['timing']['elapsed_seconds'])
        self.assertGreater(b['timing']['elapsed_seconds'],0)

    def test_failure_is_visible_even_if_failure_status_cannot_be_saved(self):
        with patch.object(self.service.executor,'submit'):
            queued=self.service.submit('saved')
        mesh=json.loads((self.source/'mesh.json').read_text())
        with patch.object(printing,'save',side_effect=PermissionError('Windows status file locked')):
            self.service._work(queued['id'],mesh,{'profile':printing.options()},self.detail)
        value=self.service.status(queued['id'])
        self.assertEqual(value['status'],'failed')
        self.assertIn('locked',value['error'])
        self.assertIn('persistence_warning',value)
        self.assertIsNone(self.service.active)

    def test_stopped_worker_cannot_leave_nonterminal_status_forever(self):
        with patch.object(self.service.executor,'submit'):
            queued=self.service.submit('saved')
        self.service.active=None
        value=self.service.status(queued['id'])
        self.assertEqual(value['status'],'failed')
        self.assertIn('worker stopped',value['error'])


class PrintingAgentTests(unittest.TestCase):
    def test_chat_tool_creates_live_export_artifact_without_simulation_permission(self):
        from local_sim.web import SimulationApp
        from local_sim.agent import AgentService
        from local_sim.config import resolve_case
        from tests.test_agent import FakeProvider, function_reply, request
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'saved';source.mkdir()
            req=request();req['specimen'].update(dimensions_mm=[2,3,1],shell_wall_thickness_mm=.4)
            (source/'request.json').write_text(json.dumps(req))
            (source/'case.json').write_text(json.dumps(resolve_case(req)))
            (source/'mesh.json').write_text(json.dumps(plane()))
            (source/'summary.json').write_text(json.dumps({'numerical_status':'fixture','metrics':{}}))
            app=SimulationApp(root);app.curated['saved']=('Saved lattice',source)
            provider=FakeProvider([function_reply('generate_print_package',{'run_id':'saved'}),{'text':'The geometry export is queued; its card tracks progress.','calls':[],'tokens':10}])
            app._agent=AgentService(app,app.jobs/'_agent',provider=provider)
            try:
                turn=app.agent.new_turn('Generate a printing package for the saved run.',run_id='saved')
                deadline=time.monotonic()+8
                while time.monotonic()<deadline:
                    value=app.agent.turn_snapshot(turn['id'])
                    if value.get('worker_stopped'):break
                    time.sleep(.02)
                self.assertEqual(value['status'],'completed',value.get('error'))
                artifact=next(a for a in value['artifacts'] if a['kind']=='printing_export')
                self.assertEqual(artifact['run_id'],'saved')
                self.assertIsNone(app.active_job_id)
                self.assertEqual(list(app.jobs.glob('*/job.json')),[])
                deadline=time.monotonic()+8
                while time.monotonic()<deadline:
                    exported=app.printing.status(artifact['export_id'])
                    if exported['status'] in ['completed','failed']:break
                    time.sleep(.02)
                self.assertEqual(exported['status'],'completed',exported.get('error'))
                current=app.agent._tool('read_print_export',{'export_id':artifact['export_id']},{'id':turn['id']})
                self.assertEqual(current['manufacturing']['slicing_status'],'not_sliced')
            finally:app.close()


class PrintingHTTPTests(unittest.TestCase):
    # Reuse setup helpers explicitly; unrelated HTTP tests run in their own class.
    setUp=web_fixtures.WebServerTests.setUp
    stop_server=web_fixtures.WebServerTests.stop_server
    request=web_fixtures.WebServerTests.request
    tiny_case=web_fixtures.WebServerTests.tiny_case
    prepare=web_fixtures.WebServerTests.prepare
    wait_status=web_fixtures.WebServerTests.wait_status


def printing_http_flow(self):
    identifier,detail=self.prepare()
    source=self.app.directory(identifier)
    before={p.name:p.read_bytes() for p in source.iterdir() if p.is_file()}
    code,r=self.request('POST',f'/api/runs/{identifier}/printing-export',{'nozzle_diameter_mm':.4})
    self.assertEqual(code,202,r)
    key=r['id'];deadline=time.monotonic()+12
    while time.monotonic()<deadline:
        code,r=self.request('GET',f'/api/printing/exports/{key}')
        self.assertEqual(code,200,r)
        if r['status'] in ['completed','failed']:break
        time.sleep(.04)
    self.assertEqual(r['status'],'completed',r.get('error'))
    code,data=self.request('GET',r['download_url']);self.assertEqual(code,200)
    with zipfile.ZipFile(io.BytesIO(data)) as z:self.assertIn('specimen.3mf',z.namelist())
    code,items=self.request('GET',f'/api/runs/{identifier}/printing-exports')
    self.assertEqual(items['exports'][0]['id'],key)
    self.assertEqual(self.app.state(identifier)['status'],'prepared');self.assertIsNone(self.app.active_job_id)
    self.assertEqual(before,{p.name:p.read_bytes() for p in source.iterdir() if p.is_file()})
    code,_=self.request('GET',f'/api/printing/exports/{key}/../case.json');self.assertEqual(code,404)
    code,_=self.request('POST',f'/api/runs/{identifier}/printing-export',{},headers={'Origin':'https://evil.example'})
    self.assertEqual(code,403)
    code,_=self.request('POST',f'/api/runs/{identifier}/printing-export',{'nozzle_diameter_mm':.3})
    self.assertEqual(code,400)

PrintingHTTPTests.test_printing_zip_isolated_worker_and_same_origin=printing_http_flow


if __name__=='__main__':unittest.main()
