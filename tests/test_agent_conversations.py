"""Conversation lifecycle and contextual chat modes, without cloud inference."""
from pathlib import Path
import tempfile
import threading
import time
import unittest

from local_sim.agent import AgentService
from local_sim.web import SimulationApp
from tests.test_agent import FakeProvider, function_reply
from tests.test_agent_models import RecordingProvider
from tests.test_agent_stage34 import ResearchProvider


class ConversationTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.app=SimulationApp(Path(temporary.name));self.addCleanup(self.app.close)
        self.service=AgentService(self.app,self.app.jobs/'_agent',provider=FakeProvider())
        self.app._agent=self.service

    def finish(self,key):
        deadline=time.monotonic()+4
        while time.monotonic()<deadline:
            turn=self.service.store.read('turns',key)
            if turn['worker_stopped']:
                self.assertEqual(turn['status'],'completed',turn.get('text'))
                return turn
            time.sleep(.01)
        self.fail('Turn did not finish')

    def test_manual_rename_survives_first_message_and_restart(self):
        session=self.service.session()
        result=self.service.post('sessions/'+session['id']+'/rename',{'title':'  My   study  '})
        self.assertEqual(result['title'],'My study')
        turn=self.service.new_turn('A different first-message title',session_id=session['id'])
        self.finish(turn['id'])
        self.assertEqual(self.service.session(session['id'])['title'],'My study')
        self.service.close()
        reopened=AgentService(self.app,self.service.store.root,provider=FakeProvider())
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.session(session['id'])['title'],'My study')

    def test_deleted_chat_is_hidden_and_cannot_be_used_until_restored(self):
        turn=self.service.new_turn('A chat to delete');self.finish(turn['id'])
        key=turn['session_id'];memory=self.service.store.memory()
        self.assertTrue(self.service.post('sessions/'+key+'/delete',{})['deleted'])
        self.assertNotIn(key,[item['id'] for item in self.service.bootstrap()['sessions']])
        with self.assertRaises(FileNotFoundError):self.service.session(key)
        with self.assertRaises(FileNotFoundError):self.service.new_turn('Continue deleted chat',session_id=key)
        self.assertEqual(self.service.store.memory(),memory)
        self.assertEqual(len(self.service.store.list('turns')),1)
        self.assertFalse(self.service.post('sessions/'+key+'/restore',{})['deleted'])
        self.assertEqual(len(self.service.session(key)['messages']),2)

    def test_delete_does_not_remove_imports_research_or_campaign_records(self):
        session=self.service.session()
        for kind in ('imports','research','campaigns'):
            self.service.store.save(kind,{'id':'a12345678901','title':'Independent evidence','created_at':'2026-10-15'})
        self.service.edit_session(session['id'],'delete')
        for kind in ('imports','research','campaigns'):
            self.assertEqual(self.service.store.read(kind,'a12345678901')['title'],'Independent evidence')

    def test_active_chat_can_be_renamed_but_cannot_be_deleted(self):
        gate=threading.Event();self.addCleanup(gate.set)
        self.service.provider=RecordingProvider(gate=gate)
        turn=self.service.new_turn('A delayed reply')
        self.service.edit_session(turn['session_id'],'rename','Renamed while responding')
        with self.assertRaises(RuntimeError):self.service.edit_session(turn['session_id'],'delete')
        self.assertTrue(self.service.bootstrap()['sessions'][0]['active_turn_id'])
        gate.set();self.finish(turn['id'])
        self.assertEqual(self.service.session(turn['session_id'])['title'],'Renamed while responding')
        self.service.edit_session(turn['session_id'],'delete')

    def test_invalid_chat_actions_titles_and_identifiers_are_rejected(self):
        session=self.service.session()
        for title in ('   ','a'*121,None,['title']):
            with self.subTest(title=title),self.assertRaises(ValueError):self.service.edit_session(session['id'],'rename',title)
        with self.assertRaises(ValueError):self.service.edit_session(session['id'],'purge')
        with self.assertRaises(ValueError):self.service.edit_session('../../memory','delete')
        self.assertEqual(self.service.session(session['id'])['title'],'New chat')

    def test_research_mode_keeps_followup_files_and_same_conversation(self):
        first=self.service.new_turn('The material is PLA.');self.finish(first['id'])
        imported=self.service.import_file('notes.txt','Measured printing temperature: 205 degrees C.')
        provider=ResearchProvider([function_reply('research_web',{'query':'PLA gyroid compression published experiments'}),
                                   {'text':'Published evidence is retained with sources.','calls':[],'tokens':2}])
        self.service.provider=provider
        turn=self.service.post('chat',{'message':'Find public studies about that material.', 'mode':'research',
                                       'session_id':first['session_id'],'import_ids':[imported['id']]})
        done=self.finish(turn['id'])
        self.assertEqual(done['session_id'],first['session_id'])
        self.assertTrue(done['allow_web']);self.assertEqual(done['mode'],'research')
        self.assertEqual(done['artifacts'][0]['kind'],'research')
        self.assertIn('RESEARCH MODE',provider.last_system)
        self.assertIn(imported['id'],provider.last_system)
        self.assertIn('The material is PLA.',str(provider.messages))
        self.assertEqual(len(self.service.session(first['session_id'])['messages']),4)
        self.assertIsNone(self.app.active_job_id)

    def test_analysis_mode_requires_existing_run_and_adds_analysis_instructions(self):
        with self.assertRaises(ValueError):self.service.new_turn('Diagnose this',mode='analysis')
        with self.assertRaises(ValueError):self.service.new_turn('Unsupported mode',mode='autonomous')
        with self.assertRaises(FileNotFoundError):self.service.new_turn('Unknown run',mode='analysis',run_id='a12345678901')
        self.assertEqual(self.service.store.list('turns'),[])
        # A saved preparation is inspectable without starting a solver.
        directory=self.app.jobs/'a12345678901';directory.mkdir(parents=True)
        from local_sim.pipeline import _save
        _save(directory/'job.json',{'id':'a12345678901','status':'prepared'})
        turn=self.service.new_turn('Explain the recorded run',mode='analysis',run_id='a12345678901')
        done=self.finish(turn['id'])
        self.assertEqual(done['mode'],'analysis');self.assertFalse(done['allow_web'])
        self.assertIn('RUN ANALYSIS MODE',self.service.provider.last_system)
        self.assertIn('a12345678901',self.service.provider.last_system)
        self.assertIsNone(self.app.active_job_id)


if __name__=='__main__':unittest.main()
