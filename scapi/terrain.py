"""Current lawful viewport terrain and current native placement preview.

No unseen terrain, engine addresses/types, hidden blockers or arbitrary type
queries cross this public decoder. Tile/mini-tile coordinates use the same
world pixel origin as unit observations. Budgets are explicit, never truncated.
"""
import sqlite3
import struct
from .actions import action_result

TERRAIN_MAGIC=0x31525453
PLACEMENT_MAGIC=0x31504C53
TERRAIN_HEADER=64
TERRAIN_CELL=20
PLACEMENT_BYTES=108
NATIVE_REASON={0:'valid',1:'native_placement_rejected',2:'native_placement_rejected',
               3:'outside_map',4:'terrain_or_unit_obstruction',5:'creep_rule',
               6:'requires_power',7:'unreachable',8:'requires_geyser',
               9:'not_visible',10:'unexplored'}

def _changed():
    return {'status':'rejected','reason':'observation_changed_during_read'}

def _buffer(api,result,prefix,minimum,extra_guard=(),maximum=68+21*14*36):
    if not result:return None,{'status':'outcome_unknown','automatic_retry':False},None
    if result['result']!='ok':return None,action_result(result),None
    client=api._client
    state=client.peek()
    serial=state[prefix+'_serial']
    if serial&1:return None,_changed(),None
    if (state['epoch']!=api._epoch or state['state']!=3 or
        state['serial']!=result['serial'] or state['completed_serial']!=result['serial']):
        return None,_changed(),None
    size=state[prefix+'_bytes']
    if not minimum<=size<=maximum:raise RuntimeError('invalid terrain observation bytes')
    raw=client.reader.read(state[prefix+'_address'],size)
    after=client.peek()
    guard=('epoch','serial','completed_serial','camera_x','camera_y','selection_generation','target_serial',
           prefix+'_serial',prefix+'_address',prefix+'_bytes')+extra_guard
    if after['state']!=3 or any(after[k]!=state[k] for k in guard):return None,_changed(),None
    return raw,None,state

def terrain_view(api,*,tile_budget):
    """Return the whole current 32px grid, with sixteen 8px samples per tile.

    Explored fog retains ground geometry and the last observed creep state.
    Power is specific to the actual active placement type,
    and is unknown unless its complete candidate footprint is legally visible.
    """
    if type(tile_budget) is not int or tile_budget<1:raise ValueError('positive tile_budget required')
    if api._client.protocol_version<17:
        return {'status':'rejected','reason':'terrain_requires_protocol_17'}
    result=api._request('terrain-view',0,0,api._epoch)
    return terrain_from_reply(api,result,tile_budget=tile_budget)

def terrain_from_reply(api,result,*,tile_budget,metadata_only=False):
    """Decode the terrain attachment committed by observe-view's same request."""
    if type(tile_budget) is not int or tile_budget<1:raise ValueError('positive tile_budget required')
    raw,error,state=_buffer(api,result,'terrain',TERRAIN_HEADER)
    if error:return error
    h=struct.unpack_from('<16I',raw)
    if h[0]!=TERRAIN_MAGIC or h[1] not in (1,2,3,4) or h[2]!=len(raw) or h[3]!=api._epoch:
        raise RuntimeError('invalid terrain observation header')
    semantic=h[1]>=2
    expected_version=3 if api._client.protocol_version>=20 else 2 if api._client.protocol_version>=19 else 1
    if h[1]!=expected_version and not (h[1]==4 and api._client.protocol_version>=23):
        raise RuntimeError('terrain protocol/layout mismatch')
    header,cell_bytes=(68,36 if h[1]==4 else 32 if h[1]==3 else 28) if semantic else (TERRAIN_HEADER,TERRAIN_CELL)
    tileset=struct.unpack_from('<I',raw,64)[0] if semantic and len(raw)>=68 else None
    if semantic and tileset not in range(8) and tileset!=0xffffffff:raise RuntimeError('invalid tileset')
    count=h[11]
    if count>21*14 or len(raw)!=header+count*cell_bytes:
        raise RuntimeError('invalid terrain observation count')
    if (h[5],h[6])!=(state['camera_x'],state['camera_y']):return _changed()
    base={'status':'observed' if h[12] else 'observation_not_ready',
          'epoch':h[3],'observed_frame':h[4],'observed_tick_ms':h[13],
          'camera':{'x':h[5],'y':h[6],'width':h[7],'height':h[8]},
          'coordinate_system':'world_pixels','tile_size':32,'walk_tile_size':8,
          'geometry_source':'native_known_rendered_megatiles_and_vf4',
          'selection_generation':h[9],'target_generation':h[10]}
    if h[1]==4:base['entity_identity']='scope_salted_entity_token'
    if api._client.protocol_version>=25:
        base['entity_identity_semantics']='lawful_observation_lifetimes; hidden_gaps_not_linked'
    if semantic:
        from .terrain_semantics import HEIGHT_NAMES
        base['height_levels']={str(i):name for i,name in enumerate(HEIGHT_NAMES)}
        base['height_semantics']='ordinal_ground_layers; independent_of_water_or_material'
        base['classification_source']='known_rendered_megatile_inverse_cv5_editor_palette'
        base['movement_semantics']='walkable_8px_is_ground_terrain_only; air_can_cross_ground_obstacles; route_and_unit_clearance_not_guaranteed'
        if h[1]>=3:base['geometry_source']='native_visible_ground_vf4_and_legally_observed_fog_cache'
        if api._client.protocol_version>=21:
            base['geometry_source']='native_visible_ground_and_explored_static_ground'
            base['fog_semantics']='static_ground_retained; creep_is_last_observed_until_visible_refresh; dynamic_occupancy_not_current'
    if not h[12]:return base
    if count>tile_budget:return {**base,'status':'larger_observation_budget_required','required_tiles':count}
    base['placement_addon_offset']={'x':h[14],'y':h[15]}
    if metadata_only:
        # Unit refreshes also replace current placement metadata. Read the
        # actual power bits in this same snapshot so a skipped geometry scan
        # neither deletes a valid overlay nor keeps an obsolete one alive.
        from .terrain_reference import _placement_power
        power=[]
        for x,y,flags in struct.iter_unpack('<III%dx' % (cell_bytes-12),memoryview(raw)[header:]):
            if flags&~(131071 if api._client.protocol_version>=21 else 32767):
                raise RuntimeError('unsupported terrain flags')
            if flags&32:
                power.append({'x':x,'y':y,'power':bool(flags&64)})
        _placement_power(base,power)
        return base
    cells=[]
    for i in range(count):
        fields=struct.unpack_from('<9I' if h[1]==4 else '<8I' if h[1]==3 else '<7I' if semantic else '<5I',raw,header+i*cell_bytes)
        x,y,flags,walk,height=fields[:5]
        if flags&~(131071 if api._client.protocol_version>=21 else 32767):raise RuntimeError('unsupported terrain flags')
        known=bool(flags&128);mini=bool(flags&512)
        mini_mask=fields[7] if h[1]>=3 else 65535 if mini else 0
        if mini_mask>65535 or bool(mini_mask)!=mini:raise RuntimeError('invalid mini geometry validity mask')
        if walk>65535 or any((height>>(2*j))&3==3 for j in range(16)):
            raise RuntimeError('invalid native terrain geometry')
        cell={'x':x,'y':y,'explored':bool(flags&1),'currently_visible':bool(flags&2),
              'terrain_buildable':bool(flags&4) if known else None,
              'creep':bool(flags&16) if flags&(8|65536) else None,
              'power_for_current_placement':bool(flags&64) if flags&32 else None,
              'blocks_view':bool(flags&256) if known else None,
              'walkable_8px':[[bool(walk&(1<<(row*4+col))) if mini_mask&(1<<(row*4+col)) else None for col in range(4)] for row in range(4)] if mini else None,
              'ground_height_8px':[[(height>>(2*(row*4+col)))&3 if mini_mask&(1<<(row*4+col)) else None for col in range(4)] for row in range(4)] if mini else None}
        cell['observed_ground_occupants']=[name for bit,name in (
            (1024,'own'),(2048,'ally'),(4096,'enemy'),(8192,'neutral')) if flags&bit]
        cell['observed_ground_building']=bool(flags&16384)
        if h[1]>=3:
            cell['tile_summary_status']='observed' if known else 'tile_summary_not_observed'
            # This mask qualifies each complete, legally explored 8px square
            # independently of the representative point used by the summary.
            cell['ground_geometry_known_8px']=[[bool(mini_mask&(1<<(row*4+col)))
                                              for col in range(4)] for row in range(4)]
            if not known:
                cell['explored']=cell['currently_visible']=None
                cell['observed_ground_building']=None
        if api._client.protocol_version>=21:
            if flags&65536 and (flags&8 or flags&2):raise RuntimeError('invalid remembered creep observation')
            cell['creep_observation']='current' if flags&8 else 'last_observed' if flags&65536 else 'unknown'
            cell['ground_geometry_source']='explored_static_ground' if flags&32768 else 'visible_or_previously_observed_ground' if mini else 'unknown'
        if h[1]==4:
            static_walk=fields[8]
            if static_walk>65535 or static_walk&~mini_mask:
                raise RuntimeError('invalid fixed terrain passage mask')
            cell['static_walkable_8px']=[[bool(static_walk&(1<<(row*4+col))) if mini_mask&(1<<(row*4+col)) else None for col in range(4)] for row in range(4)] if mini else None
        if semantic:
            from .terrain_semantics import terrain_label
            ramp,kind=fields[5:7]
            if ramp>65535:raise RuntimeError('invalid ramp mask')
            if kind>65535 and kind not in (0xffffffff,0xfffffffe):raise RuntimeError('invalid terrain classification')
            cell['terrain']=terrain_label(tileset,kind) if known else {'status':'unknown','reason':'not_currently_observed'}
            if cell['creep'] is True:
                cell['terrain']={'status':'identified','name':'Creep-covered ground','category':'creep_covered_ground'}
            cell['ramp_marked_8px']=[[bool(ramp&(1<<(row*4+col))) if mini_mask&(1<<(row*4+col)) else None for col in range(4)] for row in range(4)] if mini else None
            cell['contains_ramp_marker']=bool(ramp&mini_mask) if mini else None
            cell['ground_terrain_passage']=('open' if walk==65535 else 'blocked' if walk==0 else 'partly_walkable') if mini_mask==65535 else 'partly_observed' if mini_mask else 'unknown'
        cells.append(cell)
    base['cells']=cells
    base['occupancy_semantics']='positive_observed_ground_collision_overlap; absence_does_not_prove_clear'
    return base

def placement_preview(api,ticket,x,y,*,anchor='main_building_top_left'):
    """Validate one actual placement without issuing a command or spending APM.

    x/y are tile-aligned world pixels. The default uses the main building's
    top left; engine_anchor preserves target_at's existing click semantics.
    Submit a successful preview using its engine_click_point to target_at.
    That click may differ from the footprint's world origin when the camera
    is aligned to 8 pixels but not 32; it inverts the actual native snap.
    """
    if any(type(v) is not int or not 0<=v<2**31 for v in (x,y)) or x%32 or y%32:
        raise ValueError('tile-aligned nonnegative world pixel coordinates required')
    if anchor not in ('main_building_top_left','engine_anchor'):raise ValueError('invalid placement anchor')
    if api._client.protocol_version<17:return {'status':'rejected','reason':'terrain_requires_protocol_17'}
    if (ticket.pid!=api._pid or ticket.process_creation!=api._creation or
        ticket.epoch!=api._epoch):return {'status':'rejected','reason':'stale_target_ticket'}
    result=api._request('placement-preview',x,y,ticket.epoch,ticket.generation,
                        x2=int(anchor=='main_building_top_left'),
                        extra={'expected_target_serial':ticket.target_generation,'queued_order':ticket.queued_order})
    raw,error,state=_buffer(api,result,'placement',PLACEMENT_BYTES)
    if error:return error
    if len(raw)!=PLACEMENT_BYTES:raise RuntimeError('invalid placement observation bytes')
    h=struct.unpack('<27I',raw)
    if h[0]!=PLACEMENT_MAGIC or h[1]!=1 or h[2]!=len(raw) or h[3]!=ticket.epoch:
        raise RuntimeError('invalid placement observation header')
    if ((h[5],h[6])!=(state['camera_x'],state['camera_y']) or
        h[7]!=ticket.generation or h[8]!=ticket.target_generation or
        h[7]!=state['selection_generation'] or h[8]!=state['target_serial']):
        return _changed()
    def footprint(start,reason):
        return {'x':h[start],'y':h[start+1],'width':h[start+2],'height':h[start+3],
                'valid':None if api._client.protocol_version>=21 and reason==9 else reason==0,
                'reason':'explored_fog_revalidated_on_arrival' if api._client.protocol_version>=21 and reason==9 else NATIVE_REASON.get(reason,'native_placement_rejected')}
    answer={'status':'ok','valid':h[23]==0 and h[24]==0,'epoch':h[3],
            'observed_frame':h[4],'observed_tick_ms':h[9],
            'camera':{'x':h[5],'y':h[6]},'coordinate_system':'world_pixels',
            'anchor':anchor,'engine_click_point':{'x':h[12],'y':h[13]},
            'main_footprint':footprint(15,h[23]),
            'addon_footprint':footprint(19,h[24]) if h[14] else None,
            'power_required':bool(h[25]),'powered':bool(h[26]) if h[25] else None,
            'command_issued':False}
    if api._client.protocol_version>=21:
        reasons=(h[23],h[24]) if h[14] else (h[23],)
        deferred=9 in reasons
        known_failure=any(reason not in (0,9) for reason in reasons)
        answer.update(valid=False if known_failure else None if deferred else True,
                      can_issue_target=not known_failure,
                      validation='game_revalidates_on_arrival' if deferred else 'native_current_preview')
        if deferred:answer['powered']=None
    return answer


_GRID_HEADER = struct.Struct('<5I2i5I2i4I2i3I2i')
_GRID_VIEW = ('width_tiles', 'height_tiles', 'camera_max_x', 'camera_max_y',
              'selection_count', 'pending_queued_order')
_GRID_REASONS = {**NATIVE_REASON, 11:'unexplored', 12:'outside_view',
                 13:'ui_obscured', 14:'fixed_terrain_unbuildable',
                 15:'observed_ground_unit_obstruction', 16:'explored_fog_revalidate',
                 17:'fixed_terrain_requires_observed_geyser'}


def _remembered_geysers(api, anchors, width, height):
    """Use only this episode's recorded free geysers, never a new resource census."""
    knowledge = getattr(api, '_knowledge', None)
    store = getattr(knowledge, 'terrain_reference', None)
    scope = f'{api._pid}:{api._creation}:{getattr(api._client,"address",None)}:{api._epoch}'
    if store is None or store.scope != scope or knowledge.scope != scope:
        return set()
    xs, ys = zip(*anchors)
    half_x, half_y = width//2, height//2
    # The same scope/position index as terrain_reference.read(layer=resources).
    # Group centers by native footprint origin. Even a modified map with many
    # historical resource records returns at most one row per viewport cell.
    try:
        rows = store.db.execute('''
            SELECT (x-?)/32, (y-?)/32 FROM terrain_resource_sites_v1
            WHERE scope=? AND y>=? AND y<? AND x>=? AND x<?
              AND json_extract(payload,'$.resource_kind')='gas'
            GROUP BY 1,2 HAVING min(CASE WHEN json_extract(payload,'$.form')='geyser'
              AND json_extract(payload,'$.presence')='observed_present' THEN 1 ELSE 0 END)=1
        ''', (half_x,half_y,scope,min(ys)+half_y,max(ys)+half_y+32,
              min(xs)+half_x,max(xs)+half_x+32))
        return {(x*32,y*32) for x,y in rows} & anchors
    except sqlite3.Error:
        return set()


def _decode_placement_grid(raw, state, ticket, known_geysers=None):
    (magic, version, size, epoch, frame, cx, cy, width, height, selection, target, tick,
     left, top, columns, rows, mw, mh, click_dx, click_dy, dual, aw, ah, dx, dy) = _GRID_HEADER.unpack_from(raw)
    if (magic != 0x31475053 or version != 1 or size != len(raw)
            or size != _GRID_HEADER.size + 2*columns*rows or not 1 <= columns <= 21 or not 1 <= rows <= 14):
        raise ValueError('invalid placement grid layout')
    if (epoch, selection, target, cx, cy) != (ticket.epoch, ticket.generation, ticket.target_generation,
                                            state['camera_x'], state['camera_y']):
        return {**_changed(), 'command_issued':False}
    if (not 0 < width <= 640 or not 0 < height <= 400 or left != cx//32 or top != cy//32
            or columns != (cx+width-1)//32-left+1 or rows != (cy+height-1)//32-top+1
            or width != state['width_tiles']*32-state['camera_max_x']
            or height != state['height_tiles']*32-state['camera_max_y']
            or not 0 <= cx <= state['camera_max_x'] or not 0 <= cy <= state['camera_max_y']):
        raise ValueError('invalid placement grid viewport')
    if (not 32 <= mw <= 192 or not 32 <= mh <= 256 or mw%32 or mh%32 or dual not in (0,1)
            or (not dual and (aw or ah or dx or dy))
            or (dual and (not 32 <= aw <= 192 or not 32 <= ah <= 256 or aw%32 or ah%32 or dx%32 or dy%32))):
        raise ValueError('invalid placement grid footprint')
    count = columns*rows
    outcomes, terrain = raw[_GRID_HEADER.size:_GRID_HEADER.size+count], raw[_GRID_HEADER.size+count:]
    if any(code not in _GRID_REASONS for code in outcomes) or any(
            bits not in (0, 1) and (bits > 15 or bits & 3 not in (2,3)) for bits in terrain):
        raise ValueError('invalid placement grid codes')
    footprints = [(0, 0, mw//32, mh//32)]
    if dual:
        footprints.append((dx//32, dy//32, aw//32, ah//32))
    gas_candidates = {}
    for index, code in enumerate(outcomes):
        if code not in (0, 16, 17):
            continue
        x, y = index%columns, index//columns
        wx, wy = (left+x)*32, (top+y)*32
        if not (cx <= wx+click_dx < cx+width and cy <= wy+click_dy < cy+height):
            raise ValueError('placement grid click outside viewport')
        fog = fixed = False
        for ox, oy, w, h in footprints:
            if not (0 <= x+ox <= columns-w and 0 <= y+oy <= rows-h
                    and cx <= wx+ox*32 and cy <= wy+oy*32
                    and wx+(ox+w)*32 <= cx+width and wy+(oy+h)*32 <= cy+height):
                raise ValueError('placement grid footprint outside viewport')
            for yy in range(y+oy, y+oy+h):
                for bits in terrain[yy*columns+x+ox:yy*columns+x+ox+w]:
                    if bits & 3 < 2:
                        raise ValueError('placement grid exposed a masked footprint')
                    fog |= bits & 3 == 3
                    fixed |= bool(bits & 4)
        if (code in (16,17)) != fog or (code==16 and fixed) or (code==17 and (not fixed or dual)):
            raise ValueError('placement grid visibility mismatch')
        if code==17:
            gas_candidates[index] = (wx,wy)
    def grid_rows(characters):
        return [characters[i:i+columns] for i in range(0,count,columns)]
    known = known_geysers(set(gas_candidates.values()),mw,mh) if known_geysers and gas_candidates else set()
    grid = ''.join('G' if code == 0 else 'F' if code == 16 or gas_candidates.get(i) in known else 'R'
                   for i,code in enumerate(outcomes))
    tile_keys = ('X','B','V','F')
    ground = ''.join(tile_keys[bits & 3].lower() if bits & 4 else tile_keys[bits & 3] for bits in terrain)
    answer = {'status':'observed','epoch':epoch,'observed_frame':frame,'observed_tick_ms':tick,
              'selection_generation':selection,'target_generation':target,
              'camera':{'x':cx,'y':cy,'width':width,'height':height},
              'coordinate_system':'world_pixels','anchor':'main_building_top_left','tile_size':32,
              'grid_origin':{'x':left*32,'y':top*32},'columns':columns,'rows':rows,
              'footprint':{'width':mw,'height':mh},'engine_click_offset':{'x':click_dx,'y':click_dy},
              'legend':{'G':'green: native visible placement valid', 'R':'red: blocked',
                        'F':'explored fog: direct attempt allowed, current hidden conditions unknown'},
              'grid':grid_rows(grid),'counts':{key:grid.count(key) for key in 'GFR'},
              'terrain_grid':grid_rows(ground),
              'terrain_legend':{'V':'visible buildable terrain','v':'visible fixed obstacle',
                                'F':'explored buildable terrain','f':'explored fixed obstacle',
                                'B':'unexplored','X':'outside view or obscured by UI'},
              'command_issued':False}
    if dual:
        answer['addon_footprint'] = {'width':aw,'height':ah,'offset':{'x':dx,'y':dy}}
    if gas_candidates:
        answer['refinery_exception'] = 'A last-observed free geyser can qualify its fogged origin on otherwise unsuitable ground.'
    if any(bits & 8 for bits in terrain):
        answer['creep_grid'] = grid_rows(''.join('C' if bits & 8 and bits & 3 == 2 else
                                                  'M' if bits & 8 else '.' for bits in terrain))
        answer['creep_legend'] = {'C':'visible creep','M':'last observed creep in fog','.':'no positive observation'}
    return answer


def placement_grid(api, ticket):
    """Observe every top-left placement origin on the current screen for this pending ticket."""
    def unavailable(reason, **extra):
        return {'status':'unavailable','reason':reason,'command_issued':False,**extra}
    if api._client.protocol_version < 27:
        return unavailable('placement_grid_unsupported')
    if (ticket.pid, ticket.process_creation, ticket.epoch) != (api._pid, api._creation, api._epoch):
        return {'status':'rejected','reason':'stale_target_ticket','command_issued':False}
    before = api._client.peek()
    if (ticket.epoch, ticket.generation, ticket.count, ticket.target_generation, ticket.queued_order) != (
            before['epoch'], before['selection_generation'], before['selection_count'],
            before['target_serial'], before['pending_queued_order']):
        return {'status':'rejected','reason':'stale_target_ticket','command_issued':False}
    reply = api._request('placement-preview', 0, 0, ticket.epoch, ticket.generation, x2=2,
                         extra={'expected_target_serial':ticket.target_generation,'queued_order':ticket.queued_order})
    if reply and reply['result'] == 'bad_argument':
        return unavailable('placement_grid_unsupported', native_reason=reply['result'])
    if reply and reply['result'] == 'uninitialized':
        return unavailable('placement_grid_not_ready', native_reason=reply['result'])
    if reply and reply.get('operation') != 'placement-preview':
        return {**_changed(),'command_issued':False}
    try:
        raw, error, state = _buffer(api, reply, 'placement', _GRID_HEADER.size, ('operation',)+_GRID_VIEW,
                                    _GRID_HEADER.size+2*21*14)
    except (OSError, RuntimeError):
        return unavailable('placement_grid_read_failed')
    if error:
        return {**error,'command_issued':False}
    if state.get('operation') != 42 or any(before[key] != state[key] for key in
            ('epoch','selection_generation','target_serial','camera_x','camera_y') + _GRID_VIEW):
        return {**_changed(),'command_issued':False}
    try:
        result = _decode_placement_grid(raw, state, ticket,
                                        lambda anchors,w,h: _remembered_geysers(api,anchors,w,h))
    except (ValueError, struct.error):
        return unavailable('invalid_placement_grid_payload')
    if 'refinery_exception' in result:
        after = api._client.peek()
        if after['state'] != 3 or any(state[key] != after[key] for key in
                ('epoch','operation','serial','completed_serial','placement_serial','selection_generation',
                 'target_serial','camera_x','camera_y')+_GRID_VIEW):
            return {**_changed(),'command_issued':False}
    return result
