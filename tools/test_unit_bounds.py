"""Offline 1.05 row, position and boundary decoding. No game or fixed-size catalog."""

from types import SimpleNamespace
from unittest.mock import Mock
import struct
import unittest

from scapi.automatic_information import AutomaticInformation
from scapi.panel_knowledge import PanelKnowledge
from scapi.stage4 import Stage4
from scapi.stage5 import Stage5, State
from scapi.unit_bounds import UnitBounds


class TestBounds(unittest.TestCase):
    def stage(self, cls):
        stage = cls.__new__(cls)
        stage._pid, stage._creation, stage._epoch = 11, 134389552027987843, 8
        stage._knowledge = PanelKnowledge("bounds-fixture")
        self.addCleanup(stage._knowledge.close)
        stage._rules = SimpleNamespace(own_completed_grades=lambda: (0, ()),
                                        profiles=lambda *_: {}, shielded=lambda _: False)
        stage._client = SimpleNamespace(protocol_version=27, address=0x1000000)
        return stage

    def test_short_invalid_legacy_and_same_type_reuse(self):
        reader = Mock()
        reader.read.side_effect = [struct.pack('<4h', 11, 12, 18, 15), b'ab',
                                   struct.pack('<4h', -1, 1, 2, 3), OSError('not readable')]
        b = UnitBounds(SimpleNamespace(reader=reader), {'game_base':0x400000})
        for kind in (True, -1, 228, None):
            self.assertIsNone(b.for_kind(kind))
        self.assertIsNone(UnitBounds(SimpleNamespace(reader=reader), {}).for_kind(0))
        for _ in range(20):
            self.assertEqual(b.for_kind(5), [11, 12, 18, 15])
        reader.read.assert_called_once_with(0x6af898+5*8, 8)
        for kind in (6, 7, 8):
            self.assertIsNone(b.for_kind(kind))

    def test_relocated_image_bounds_and_inclusive_pixel_extents(self):
        reader = Mock()
        reader.read.return_value = struct.pack('<4h',16,16,15,15)
        api = SimpleNamespace(reader=reader)
        bounds = UnitBounds(api,{'game_base':0x600000})
        left,top,right,bottom = bounds.for_kind(5)
        reader.read.assert_called_once_with(0x8af898+5*8,8)
        self.assertEqual(left+right+1,32)
        self.assertEqual(top+bottom+1,32)
        self.assertEqual(768+bottom+1,800-top)
        self.assertEqual(592+right+1,616-8)
        self.assertIsNone(UnitBounds(api,{'game_base':0xfffffff0}).for_kind(5))

    def test_current_view_edges_are_relative_to_center_and_never_reveal_a_hidden_center(self):
        stage = self.stage(Stage4)
        chars = [(5, 120, 160), (111, -1, -1), (35, 7, 9), (5, 90, 30), (176, 65, 90)]
        relations = (3, 3, 1, 2, 4)
        state = dict(game_base=0x400000, epoch=8, view_address=0x2000000, view_count=len(chars),
                     camera_x=0, camera_y=0, width_tiles=96, height_tiles=96,
                     view_serial=3, completed_serial=4, executed_tick=100)
        stage._request = lambda *a: {'result':'ok','developer_after':state}
        stage._client.peek = lambda: state.copy()
        stage._view_attachment = lambda r: {'status':'observed','terrain':{
            'cells':[], 'entity_identity':'scope_salted_entity_token'}}
        def read(addr, size):
            if addr == state['view_address']:
                return b''.join(struct.pack('<Iii13IiiiI', 6, 121, 159, relations[index-1], 0, 0, 0, index << 5,
                                             kind, 1, 0, 0, 0, 0, 0, 0, 0, x, y, 0)
                                for index, (kind, x, y) in enumerate(chars, 1))
            self.assertEqual(size, 8)
            return struct.pack('<4h', *{5:(16,16,15,15),111:(48,40,56,32),
                                      35:(4,4,4,4),176:(32,16,31,15)}[(addr-0x6af898)//8])
        stage._client.reader = SimpleNamespace(read=read)
        info = AutomaticInformation(SimpleNamespace(run_ref='run', api=stage), None, None)
        view = stage.observe_view(unit_budget=5)
        tank,building,larva,ally,neutral = view['units']
        self.assertEqual([row['relation'] for row in view['units']], ['enemy','enemy','own','allied','neutral'])
        self.assertEqual(ally['bounds_px'], tank['bounds_px'])
        self.assertEqual(larva['bounds_px'], [4,4,4,4])
        self.assertEqual(neutral['bounds_px'], [32,16,31,15])
        self.assertEqual(tank['position'], {'x':120, 'y':160})
        self.assertEqual(tank['observed_point'], {'x':121, 'y':159})
        self.assertEqual(tank['bounds_px'], [16,16,15,15])
        self.assertEqual(building['position_basis'], 'observed_visible_point')
        self.assertEqual(building['bounds_px'], [48,40,56,32])
        for key in ('position','observed_point','terrain_sample_position','tile_position'):
            self.assertNotIn(key, larva)
        for unit in view['units']:
            self.assertFalse(set(unit) & {'energy','hp','private_type','dimensions_address','footprint'})
        records = []
        info._record(records, 'observe_view', view)
        self.assertEqual(info.last_view['units'][tank['entity_token']]['bounds_px'], [16,16,15,15])
        chars[0]=(5,121,161)
        state['executed_tick']+=300
        records=[]
        info._record(records, 'observe_view', stage.observe_view(unit_budget=5))
        patch=next(r['result'] for r in records if r['source']=='observe_view')
        self.assertIn('/units/'+tank['entity_token']+'/position/x',patch['set'])
        self.assertNotIn('bounds_px',str(patch))
        self.assertEqual(stage.observe_view(unit_budget=2)['required_units'],5)

    def test_legacy_view_does_not_require_a_terrain_attachment_or_budget(self):
        stage = self.stage(Stage5)
        stage._client.protocol_version=16
        stage._client.reader=Mock()
        state=dict(game_base=0x400000, epoch=8, view_count=0, camera_x=0, camera_y=0,
                   width_tiles=96, height_tiles=96, view_serial=3, completed_serial=4,
                   executed_tick=100)
        stage._request=lambda *args: {'result':'ok','developer_after':state}
        stage._client.peek=lambda: state.copy()
        view=stage.observe_view(unit_budget=1)
        self.assertEqual(view['status'],'observed')
        self.assertEqual(view['units'],[])
        self.assertNotIn('terrain',view)

    def test_own_roster_uses_real_own_position_only(self):
        stage = self.stage(Stage5)
        # An old export may include a hangar Interceptor. Keep an
        # independent loaded actor with no witnessed position.
        rows=[(5,2),(5,2|4|32),(35,2),(111,1|2),(73,32),(85,32)]
        state=dict(game_base=0x400000,epoch=8,serial=7,completed_serial=7,state=3,
                   own_count=len(rows),own_address=0x2000000,own_serial=12,
                   width_tiles=96,height_tiles=96,executed_tick=99)
        stage._client.peek=lambda:state.copy()
        stage._request=lambda *a:{'result':'ok','serial':7}
        def read(addr,size):
            if addr==stage._client.address+State.own_serial.offset:
                return struct.pack('<I',12)
            if addr==state['own_address']:
                return b''.join(struct.pack('<IIii13I', i,kind,50,98,flags,0x1000+kind,0,*([0]*9),i)
                                for i,(kind,flags) in enumerate(rows,1))
            if 0x1000<=addr<0x1100:
                return ('Type'+str(addr-0x1000)).encode().ljust(size,b'\0')
            return struct.pack('<4h',*{5:(16,16,15,15),111:(48,40,56,32),
                                      35:(4,4,4,4),85:(8,8,8,8)}[(addr-0x6af898)//8])
        stage._client.reader=SimpleNamespace(read=read)
        data=stage.own_units(unit_budget=5,text_budget_bytes=65536,encoding='cp1252')
        tank,passenger,larva,building,hidden=data['units']
        self.assertEqual(hidden['name'],'Type85')
        self.assertIsNone(hidden['position'])
        self.assertNotIn('Type73',[row['name'] for row in data['units']])
        self.assertIsNone(stage._knowledge.name(73))
        self.assertEqual(tank['bounds_px'],[16,16,15,15])
        self.assertEqual(passenger['position_basis'],'carrier')
        self.assertEqual(passenger['position'],tank['position'])
        self.assertNotIn('position',larva)
        for row in (passenger,larva,hidden):
            self.assertEqual(len(row['bounds_px']),4)
        self.assertEqual(building['bounds_px'],[48,40,56,32])
        self.assertEqual(stage._last_own_tick,99)
        self.assertEqual(stage.own_units(unit_budget=4,text_budget_bytes=65536,encoding='cp1252')['required_units'],5)
