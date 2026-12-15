"""Bind post-command freshness to the charged native request, not host wall time."""

from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from tools.stage3_client import Client
from scapi.automatic_information import AutomaticInformation


class TestNativeMarker(unittest.TestCase):
    def test_charged_action_keeps_exact_finish_across_probes(self):
        client=Client.__new__(Client)
        client._audit_public_request_id='lean-6:step2'
        client.api=SimpleNamespace(k=SimpleNamespace(WaitForSingleObject=lambda *_:0,ReleaseMutex=lambda *_:None))
        client.mutex=0
        client._write=Mock()
        state=dict(state=3,hook_installed=1,epoch=3,serial=5,selection_generation=6,
                   action_count=9,finished_tick=80,result=0,completed_serial=5)
        done=state|dict(serial=6,completed_serial=6,action_count=10,executed_tick=100,finished_tick=105)
        probe=done|dict(serial=7,completed_serial=7,executed_tick=110,finished_tick=119)
        client.peek=Mock(side_effect=[state,done,done,probe])
        client.request('camera',12,4,3)
        self.assertEqual(client._completed_action,('lean-6:step2',3,10,105))
        client.request('probe')
        self.assertEqual(client._completed_action,('lean-6:step2',3,10,105))

    def test_only_exact_scope_and_newer_ticks_are_fresh(self):
        state=dict(state=3,epoch=3,action_count=1,active=1,tile_pointer=1,width_tiles=96,height_tiles=96)
        client=SimpleNamespace(_completed_action=('call',3,1,100),peek=lambda:state.copy())
        def view(tick):
            return {'status':'observed','units':[], 'observed_tick_ms':tick,
                    'terrain':{'entity_identity':'scope_salted_entity_token'}}
        reader=Mock(side_effect=[view(95),view(100),view(101),view(110)])
        api=SimpleNamespace(_epoch=3,_pid=7,_creation=134389552027987844,_client=client,_observe_units=reader)
        a=AutomaticInformation(SimpleNamespace(api=api,run_ref='r'),None,Mock())
        a.configure({'view_wait_ms':500})
        for rid,epoch,count,paused in [('earlier',3,1,0),('call',4,1,0),('call',3,2,0),('call',3,1,1)]:
            state.update(epoch=epoch,action_count=count,pause=paused)
            self.assertIsNone(a.action_observation(rid,.32,tail=True))
        state.update(pause=0)
        reader.assert_not_called()
        self.assertIsNone(a.action_observation('call',.3,tail=False))
        for expected in (False,False,True):
            result=a.action_observation('call',.33,tail=True)
            self.assertEqual(result['after_action'],expected)
        self.assertTrue(a.action_observation('call',.33,tail=False)['after_action'])
        self.assertEqual(reader.call_count,4)
        self.assertLess(reader.call_args.kwargs['timeout'],.33)
