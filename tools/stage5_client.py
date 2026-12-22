"""Development transport for the fixed stage-five candidate; never public data."""
import ctypes as C
from pathlib import Path
import struct
from tools.stage4_client import Client as BaseClient,State as BaseState,EXTRA_FIELDS as S4_EXTRA
from tools.stage2_readprobe import ProbeError
from tools.native_episode_artifacts import (TEMPLATE, LEGACY_V68_TEMPLATE, LEGACY_V68_NEXT_TEMPLATE,
                                            LEGACY_V67_TEMPLATE, LEGACY_V67_NEXT_TEMPLATE,
                                            LEGACY_V66_TEMPLATE, LEGACY_V66_NEXT_TEMPLATE,
                                            LEGACY_V65_TEMPLATE, LEGACY_V65_NEXT_TEMPLATE,
                                            LEGACY_V64_TEMPLATE, LEGACY_V64_NEXT_TEMPLATE,
                                            LEGACY_V63_TEMPLATE, LEGACY_V63_NEXT_TEMPLATE)
from tools.stage3_client import FIELDS as S3_FIELDS,RESULTS,dll_export_rva

_HARVEST_HINT_OFFSET = 20 + 1700*20

EXTRA_FIELDS='''command_slot expected_command_generation command_generation command_address command_count command_phase
queue_serial expected_queue_serial train_slot queue_count queue_type0 queue_type1 queue_type2 queue_type3 queue_type4
action_qpc_low action_qpc_high finished_qpc_low finished_qpc_high qpc_frequency_low qpc_frequency_high
target_serial expected_target_serial cargo_address cargo_count cargo_serial expected_cargo_serial cargo_slot command_sample_serial queued_order group_slot pending_queued_order own_address own_count own_serial building_address building_bytes building_capacity building_epoch building_enabled building_fault building_ack placement_address placement_bytes placement_serial terrain_address terrain_bytes terrain_serial auto_panel_address auto_panel_bytes auto_panel_sequence auto_panel_ack auto_panel_fault queue_names_address build_sites_address build_sites_bytes build_sites_serial menu_open'''.split()
class State(BaseState):
    _fields_=[(name,C.c_uint32) for name in EXTRA_FIELDS]

ROOT=Path(__file__).resolve().parents[1]
CANDIDATE=TEMPLATE
PRIOR_CANDIDATES=(LEGACY_V68_TEMPLATE, LEGACY_V68_NEXT_TEMPLATE,
                  LEGACY_V67_TEMPLATE, LEGACY_V67_NEXT_TEMPLATE,
                  LEGACY_V66_TEMPLATE, LEGACY_V66_NEXT_TEMPLATE,
                  LEGACY_V65_TEMPLATE, LEGACY_V65_NEXT_TEMPLATE,
                  LEGACY_V64_TEMPLATE, LEGACY_V64_NEXT_TEMPLATE,
                  LEGACY_V63_TEMPLATE, LEGACY_V63_NEXT_TEMPLATE,
                  ROOT/'build/stage5/scapi_stage5_v62_selected_path.dll',
                  ROOT/'build/stage5/scapi_stage5_v62_next_episode.dll',
                  ROOT/'build/stage5/scapi_stage5_v61_gas_depletion.dll',
                  ROOT/'build/stage5/scapi_stage5_v61_next_episode.dll',
                  ROOT/'build/stage5/scapi_stage5_v60_offscreen_alerts.dll',
                  ROOT/'build/stage5/scapi_stage5_v60_next_episode.dll',
                  ROOT/'build/stage5/scapi_stage5_v59_placement_alerts.dll',
                  ROOT/'build/stage5/scapi_stage5_v59_next_episode.dll',
                  ROOT/'build/stage5/scapi_stage5_v58_game_api.dll',
                  ROOT/'build/stage5/scapi_stage5_v58_next_episode.dll',
                  ROOT/'build/stage5/scapi_stage5_v57_damage_overlay.dll',
                  ROOT/'build/stage5/scapi_stage5_v57_next_episode.dll',
                  ROOT/'build/stage5/scapi_stage5_v56_ui_error.dll',
                  ROOT/'build/stage5/scapi_stage5_v56_next_episode.dll',
                  ROOT/'build/stage5/scapi_stage5_v55_stability.dll',
                  ROOT/'build/stage5/scapi_stage5_v55_next_episode.dll',
                  ROOT/'build/stage5/scapi_stage5_v54_stability.dll',
                  ROOT/'build/stage5/scapi_stage5_v53_stability.dll',
                  ROOT/'build/stage5/scapi_stage5_v52_cargo_stationary.dll',
                  ROOT/'build/stage5/scapi_stage5_v51_perception_fixes.dll',
                  ROOT/'build/stage5/scapi_stage5_v49_minimap_ping.dll')

class Client(BaseClient):
    dll_path=CANDIDATE
    state_type=State
    fields=S3_FIELDS+S4_EXTRA+EXTRA_FIELDS
    protocol_version=27
    operations={**BaseClient.operations,'command-card':16,'command-button':17,'command-target':18,
        'cancel-train-slot':19,'attack-point':20,'patrol-point':21,'attack-minimap':22,'patrol-minimap':23,
        'halt-construction':24,'cancel-construction':25,'cancel-research':26,'cancel-upgrade':27,
        'cancel-morph':28,'cancel-addon':29,'resume-construction':30,'right-click':31,
        'cancel-pending':32,'unload-one':33,'group-assign':34,'group-select':35,'focus-selected':36,'save-view':37,'own-overview':38,
        'building-start':39,'building-stop':40,'terrain-view':41,'placement-preview':42,
        'build-sites':43,'menu-state':45,'menu-open':46,'menu-close':47,'resource-sites':48,'select-gatherer':49,
        'select-larva':50,'same-larva':51}
    result_names=RESULTS+'''command_unavailable stale_command incompatible_state no_pending_target
not_applied pending_target queue_changed cargo_changed observation_pending
queue_not_supported_on_button'''.split()

    def _bind_optional_tables(self,base,image_size):
        from scapi.visible_effects import bind_visible_effects
        bind_visible_effects(self,base,image_size)
        self.larva_address=None
        larvae=C.c_ubyte*(20+1700*8)
        try:
            offset=dll_export_rva('SCAPI_LarvaV1',self.dll_path,larvae)
        except ValueError as exc:
            if str(exc)!='missing mailbox export':raise
        else:
            if offset+C.sizeof(larvae)>image_size:raise ValueError('larva table outside DLL')
            self.larva_address=base+offset
        # Separate export. A previously installed ABI 27 DLL keeps its
        # unchanged observations and cannot receive a new selection opcode.
        self.harvest_address=None
        self.depot_sight_address=None
        table=C.c_ubyte*(_HARVEST_HINT_OFFSET+4)
        try:
            offset=dll_export_rva('SCAPI_HarvestV1',self.dll_path,table)
        except ValueError as exc:
            if str(exc)=='missing mailbox export':return
            raise
        if offset+C.sizeof(table)>image_size:raise ValueError('harvest table outside DLL')
        self.harvest_address=base+offset
        from scapi.depot_observation import bind_depot_sight
        bind_depot_sight(self,base,image_size,dll_export_rva)

    def harvest_revision(self):
        # A missed 4-byte hint is harmless. The ordinary census still runs.
        address = getattr(self, 'harvest_address', None)
        if address is None:
            return None
        try:
            return struct.unpack('<I', self.reader.read(address+_HARVEST_HINT_OFFSET, 4))[0]
        except (OSError, ProbeError, struct.error):
            return None

    def arm(self,enabled,interval_ms=None):
        if interval_ms is not None and (type(interval_ms) is not int or not 334<=interval_ms<2**31):
            raise ValueError('stage five requires an interval of at least 334 milliseconds')
        return super().arm(enabled,interval_ms)

    def _request_extra(self,extra):
        allowed={'command_slot','expected_command_generation','expected_queue_serial','train_slot','expected_target_serial',
                 'expected_cargo_serial','cargo_slot','queued_order','group_slot'}
        extra=extra or {}
        if not isinstance(extra,dict) or set(extra)-allowed:raise ValueError('unsupported request fields')
        for name,value in extra.items():
            if type(value) is not int or not 0<=value<2**32:raise ValueError('invalid fixed request field')
        if extra.get('queued_order',0)>1 or extra.get('group_slot',0)>9:raise ValueError('invalid queue flag or group slot')
        for name in allowed:self._write(getattr(State,name).offset,struct.pack('<I',extra.get(name,0)))
