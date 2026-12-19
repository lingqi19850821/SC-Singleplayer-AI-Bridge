#ifndef SCAPI_STAGE5_DEPOT_SIGHT_H
#define SCAPI_STAGE5_DEPOT_SIGHT_H

/* Optional read-only companion to own overview, inside its existing serial
   guard. Only operation 38 writes this export. The frame loop updates private
   memory so a camera pan cannot erase an observation between two requests. */
enum { S5_DEPOT_UNKNOWN=0, S5_DEPOT_ROUGH=1, S5_DEPOT_EXACT=2 };
enum { S5_DEPOT_HAS_EXACT=1, S5_WORKER_IN_VIEW=2 };
typedef struct {
    DWORD identity,precision,observed_tick_ms,mineral,gas,total_floor,last_exact_tick_ms,flags;
} S5DepotSightRow;
typedef struct {
    DWORD magic,epoch,serial,operation,count;
    S5DepotSightRow rows[1700];
} S5DepotSight;
__declspec(dllexport) S5DepotSight SCAPI_DepotSightV1;

typedef struct {
    S5DepotSightRow memory;
    DWORD epoch,frame,active,started,required_ms;
} S5DepotWatch;
typedef struct {
    DWORD epoch,frame,identity,mineral,gas;
} S5DepotTotals;
static S5DepotWatch stage5_depots[1700];
static S5DepotTotals stage5_depot_totals[1700];
static WORD stage5_depot_slots[1700];
static DWORD stage5_depot_count,stage5_previous_depot_count;

/* Workers can precede or follow their receiver in the unit pool. Only
   aggregate already validated return links, never construction or repair. */
static void stage5_depot_tally(BYTE *base,DWORD identity,DWORD kind) {
    S5DepotTotals *t=&stage5_depot_totals[(base-AT(0x5b2e68))/0x148u];
    if(t->epoch!=SCAPI_State.epoch || t->frame!=SCAPI_State.scene_frame_count ||
       t->identity!=identity) {
        t->epoch=SCAPI_State.epoch;t->frame=SCAPI_State.scene_frame_count;
        t->identity=identity;t->mineral=t->gas=0;
    }
    if(kind==S5_MINERAL)++t->mineral;else ++t->gas;
}

static void stage5_depot_register(BYTE *u,DWORD local,DWORD identity) {
    DWORD slot=(u-AT(0x5b2e68))/0x148u;
    S5DepotWatch *watch=&stage5_depots[slot];
    if(!identity || !stage5_receiving_base(u,local))return;
    /* A gap includes lifting and landing the same command center. Keep
       continuous hatchery upgrades, but never join two lives by location. */
    if(watch->epoch!=SCAPI_State.epoch || watch->memory.identity!=identity ||
       (DWORD)(SCAPI_State.scene_frame_count-watch->frame)>1u) {
        memset(watch,0,sizeof(*watch));
        watch->epoch=SCAPI_State.epoch;watch->memory.identity=identity;
        harvest_changed=1;
    }
    watch->frame=SCAPI_State.scene_frame_count;
    stage5_depot_slots[stage5_depot_count++]=(WORD)slot;
}

static int stage5_depot_centered(DWORD slot) {
    BYTE *u=AT(0x5b2e68)+slot*0x148u,*sp=*(BYTE**)(u+12);
    int width=SCAPI_State.width_tiles*32,height=SCAPI_State.height_tiles*32;
    int cx,cy;
    int x=*(short*)(sp+20),y=*(short*)(sp+22);
    short *edges=(short*)(AT(0x6af898)+*(WORD*)(u+0x64)*8u);
    /* in_camera already requires the legal on-screen anchor. Use the
       actual center and inclusive signed extents, not that hit-test point. */
    if(!scene_tracks[slot].in_camera || (sp[14]&0x20u) ||
       !SCAPI_State.width_tiles || SCAPI_State.width_tiles>256 ||
       !SCAPI_State.height_tiles || SCAPI_State.height_tiles>256 ||
       SCAPI_State.camera_x<0 || SCAPI_State.camera_y<0 ||
       SCAPI_State.camera_x>SCAPI_State.camera_max_x || SCAPI_State.camera_max_x>=width ||
       SCAPI_State.camera_y>SCAPI_State.camera_max_y || SCAPI_State.camera_max_y>=height ||
       x<0 || y<0 || x>=width || y>=height || !readable(edges,8) ||
       edges[0]<0 || edges[1]<0 || edges[2]<0 || edges[3]<0 ||
       edges[0]>=width || edges[2]>=width || edges[1]>=height || edges[3]>=height)return 0;
    cx=SCAPI_State.camera_x+(width-SCAPI_State.camera_max_x)/2;
    cy=SCAPI_State.camera_y+(height-SCAPI_State.camera_max_y)/2;
    return cx>=x-edges[0] && cy>=y-edges[1] && cx<=x+edges[2] && cy<=y+edges[3] &&
           point_on_screen(cx,cy)==SC_OK;
}

static void stage5_depot_observe(S5DepotWatch *watch,DWORD now,DWORD mineral,DWORD gas) {
    S5DepotSightRow *row=&watch->memory;
    DWORD tens=(mineral+gas)/10u,elapsed;
    if(!watch->active || stage5_depot_interrupted) {
        watch->active=1;watch->started=now;watch->required_ms=tens*1000u;
    }
    elapsed=now-watch->started;
    if(elapsed>=watch->required_ms) {
        watch->required_ms=0; /* stay exact until interrupted, even across tick wrap */
        if(row->precision==S5_DEPOT_EXACT && row->mineral==mineral && row->gas==gas)return;
        row->precision=S5_DEPOT_EXACT;row->mineral=mineral;row->gas=gas;
        row->total_floor=0;row->last_exact_tick_ms=now;row->flags=S5_DEPOT_HAS_EXACT;
    } else {
        DWORD previous=row->precision==S5_DEPOT_EXACT?(row->mineral+row->gas)/10u:row->total_floor/10u;
        if(elapsed<1000u || tens<2u || tens==previous)return;
        /* Keep any last exact pair and its original clock as history. */
        row->precision=S5_DEPOT_ROUGH;row->total_floor=tens*10u;
    }
    row->observed_tick_ms=now;
    harvest_changed=1;
}

static void stage5_depot_finish(DWORD now,int configured) {
    DWORD i;
    /* Only current receivers, no second worker or pool scan. */
    for(i=0;i<stage5_depot_count;++i) {
        DWORD slot=stage5_depot_slots[i];
        S5DepotWatch *watch=&stage5_depots[slot];
        S5DepotTotals *t=&stage5_depot_totals[slot];
        if(!configured || SCAPI_State.pause || !stage5_depot_centered(slot)) {
            watch->active=0;
            continue;
        }
        if(t->epoch==watch->epoch && t->frame==watch->frame && t->identity==watch->memory.identity)
            stage5_depot_observe(watch,now,t->mineral,t->gas);
        else stage5_depot_observe(watch,now,0,0);
    }
    if(stage5_depot_count!=stage5_previous_depot_count)harvest_changed=1;
    stage5_previous_depot_count=stage5_depot_count;
    stage5_depot_count=0;stage5_depot_interrupted=0;
}

static void stage5_depot_snapshot(BYTE *u,DWORD identity) {
    S5DepotWatch *watch=&stage5_depots[(u-AT(0x5b2e68))/0x148u];
    S5DepotSightRow *row=&SCAPI_DepotSightV1.rows[SCAPI_DepotSightV1.count++];
    if(watch->epoch==SCAPI_State.epoch && watch->memory.identity==identity)
        *row=watch->memory;
    else {
        memset(row,0,sizeof(*row));row->identity=identity;
    }
}
#endif
