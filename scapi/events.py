"""Read only previously captured allowed events with an explicit page size."""
from tools.stage4_event_journal import Journal
from .nuclear_observation import nuclear_event

ATTACK_LOCATION = 20
LOCATED_WEAPON = 21
VESPENE_GEYSER_DEPLETED = 22
VISIBLE_DEATH = 23

class EventLog:
    def __init__(self,path,run_id,*,encoding,weapon_knowledge=None):
        if not isinstance(encoding,str) or not encoding:raise ValueError('explicit text encoding required')
        self._journal=Journal(path);self._run=run_id;self._encoding=encoding
        self._weapon_knowledge=weapon_knowledge
        self._journal.status(run_id)
    def bind_weapon_knowledge(self,knowledge):
        """Use the player's existing knowledge scope for event/panel joins."""
        self._weapon_knowledge=knowledge
    def close(self):self._journal.close()
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
    def head(self):
        s=self._journal.status(self._run)
        return {'last_sequence':s.last_sequence,'event_count':s.event_count,
                'incomplete':s.overflow or s.gap_events!=0,'lost_events':s.lost_max}
    def _visible_impact(self,weapon_id,text,x,y):
        if not 0<=weapon_id<130 or not text or b'\0' in text:
            raise ValueError('invalid captured weapon feedback')
        weapon={'name':text.decode(self._encoding,errors='strict')}
        if self._weapon_knowledge is not None:
            weapon['weapon_token']=self._weapon_knowledge.token('weapon',weapon_id)
        return {'kind':'own_under_attack','feedback':'visible_weapon_impact',
                'minimap_pixel':{'x':x,'y':y},'weapon':weapon}

    def _attack_location(self,e):
        # Both camera axes come from the reported minimap cell. The clock's
        # private slot/incarnation, raw world position and attacker never cross.
        weapon_id=e.x>>20
        camera_x=e.y&0xffff
        camera_y=e.y>>16
        offscreen=bool(e.color&0x80000000)
        if (e.x<0 or e.y<0 or e.color&0x78000000 or
                camera_x>=8192 or camera_y>=8192 or camera_x%8 or camera_y%8 or
                (e.type==ATTACK_LOCATION and weapon_id) or
                (e.type==LOCATED_WEAPON and offscreen)):
            raise ValueError('invalid captured attack location')
        pixel_x=e.x&1023
        pixel_y=(e.x>>10)&1023
        if e.type==LOCATED_WEAPON:
            # v59 combined this old visible observation with a new location
            # alert. Restore exactly the ordinary type 9 observation.
            return self._visible_impact(weapon_id,e.text,pixel_x,pixel_y)
        if e.text and (len(e.text)!=1 or e.text[0]>=228 or e.color!=0x80000000):
            raise ValueError('invalid captured attack victim type')
        if not offscreen:
            # v59 could write this for an occluded or unclassified victim.
            return None
        row={'kind':'own_under_attack','location_alert':True,'offscreen':True,
             'minimap_pixel':{'x':pixel_x,'y':pixel_y},'camera_target':{'x':camera_x,'y':camera_y}}
        # Old empty-body records carried only a lifetime in the low bits.
        # Never infer a type from that number or from the current roster.
        knowledge=self._weapon_knowledge
        if e.text and knowledge is not None:
            kind=e.text[0]
            name=knowledge.name(kind)
            if name:
                row['victim_type_name']=name
            else:
                row['victim_type_token']=knowledge.token('type',kind)
        return row

    def _visible_death(self,e):
        # Same scope, name rules and lifetime tokens as Stage4.observe_view.
        # The four-byte body is private binary data, never display text.
        if len(e.text)!=4 or not 0<e.color<=0x07ffffff:
            raise ValueError('invalid visible death identity')
        visual=int.from_bytes(e.text[:2],'little')
        kind,flags=e.text[2:]
        if (kind>=228 or flags&~3 or
                (kind==35 and ((e.x,e.y)!=(-1,-1) or flags&2)) or
                (kind!=35 and not (0<=e.x<8192 and 0<=e.y<8192))):
            raise ValueError('invalid visible death observation')
        row={'kind':'visible_death','relation':'enemy' if flags&1 else 'own',
             'category':'building' if flags&2 else 'unit','appearance_token':f'sprite:{visual}'}
        if kind!=35:
            row['position']={'x':e.x,'y':e.y}
            row['position_basis']='observed_visible_point'
        knowledge=self._weapon_knowledge
        if knowledge is not None:
            row['entity_token']=knowledge.token('entity',f'lifetime:{e.color}')
            row['type_token']=knowledge.token('type',kind)
            name=knowledge.name(kind)
            if name is not None:row['name']=name
        return row

    def read(self,*,limit,cursor=None):
        page=self._journal.read_events(self._run,limit=limit,cursor=cursor)
        events=[]
        for e in page.events:
            row={'sequence':e.sequence,'observed_tick_ms':e.observed_tick,
                 'received_monotonic_ns':e.received_monotonic_ns}
            if e.type==1:
                row.update(kind='text',text=e.text.decode(self._encoding,errors='strict'))
            elif e.type==2:
                # Native off-screen own-damage alert: the marker is explicit,
                # but no unseen attacker, weapon, HP or world position is added.
                row.update(kind='own_under_attack',offscreen=True,
                           minimap_pixel={'x':e.x,'y':e.y})
            elif e.type==VISIBLE_DEATH:
                row.update(self._visible_death(e))
            elif e.type==9:
                # Only the native onscreen-own-victim gate may produce this
                # kind. Never interpret a legacy generic alert's payload as
                # weapon data, and never expose a raw weapon or attacker id.
                row.update(self._visible_impact(e.color,e.text,e.x,e.y))
            elif e.type in (ATTACK_LOCATION,LOCATED_WEAPON):
                observation=self._attack_location(e)
                if observation is None:
                    continue  # the journal's cursor still advances past this record
                row.update(observation)
            elif e.type==3:
                row.update(kind='offscreen_enemy_contact',contact=e.color)
                if e.x>=0 and e.y>=0:row['minimap_pixel']={'x':e.x,'y':e.y}
                if e.text:
                    identity=int.from_bytes(e.text,'little')
                    if len(e.text)!=4 or not 0<identity<=0x07ffffff:
                        raise ValueError('invalid captured enemy contact identity')
                    if self._weapon_knowledge is not None:
                        row['entity_token']=self._weapon_knowledge.token('entity',f'lifetime:{identity}')
            elif e.type==4:
                row.update(kind='contact_no_longer_current',contact=e.color)
            elif e.type==5:
                row.update(kind='enemy_in_view')
            elif e.type in (14,15,16):
                # Non-enemy minimap contacts are informational, never threats.
                relation={14:'allied',15:'rescuable',16:'neutral'}[e.type]
                row.update(kind='offscreen_non_enemy_contact',relation=relation,contact=e.color)
                if e.x>=0 and e.y>=0:row['minimap_pixel']={'x':e.x,'y':e.y}
            elif e.type==6:
                row.update(kind='research_completed')
            elif e.type==7:
                row.update(kind='upgrade_completed')
            elif e.type==8:
                row.update(kind={1:'production_completed',2:'building_completed'}.get(e.color,'notification'),
                           camera_target={'x':e.x,'y':e.y})
                if e.color in (1,2):
                    # Current capture copies the completing own entity's name.
                    # Older journals did not capture it; preserve that absence.
                    row['unit_name' if e.color==1 else 'building_name']=e.text.decode(self._encoding,errors='strict') if e.text else None
            elif e.type in (10,11,12):
                row.update(nuclear_event(e.type,color=e.color,x=e.x,y=e.y))
            elif e.type==13:
                # Native capture projects only the actually displayed minimap
                # ping cell to an aligned, clamped camera top-left.  Neither
                # trigger identity nor its undisplayed world location is public.
                if e.color!=0 or e.text or e.x<0 or e.y<0 or e.x%8 or e.y%8:
                    raise ValueError('invalid captured minimap ping')
                row.update(kind='minimap_ping',camera_target={'x':e.x,'y':e.y})
            elif e.type in (17,VESPENE_GEYSER_DEPLETED):
                kind='ui_error' if e.type==17 else 'vespene_geyser_depleted'
                # Both kinds reflect only the displayed HUD text.
                if e.color!=0 or e.x!=0 or e.y!=0 or not e.text or b'\0' in e.text:
                    if e.type==17:
                        raise ValueError('invalid captured ui error')
                    raise ValueError('invalid captured vespene depletion notice')
                row.update(kind=kind,text=e.text.decode(self._encoding,errors='replace'))
            else:
                # New raw native record types require a separate permission
                # mapping. Unknown fields are never forwarded by default.
                row.update(kind='unsupported_event')
            if e.type in (6,7) and e.color==1:
                # Protocol 18 captures this at the native Space-target write.
                # Legacy color-zero records carry no verified location.
                row['camera_target']={'x':e.x,'y':e.y}
            events.append(row)
        return {**self.head(),'events':events,'next_cursor':page.next_cursor,'has_more':page.has_more}
