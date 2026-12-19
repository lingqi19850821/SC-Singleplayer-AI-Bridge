#ifndef SCAPI_STAGE5_HARVEST_H
#define SCAPI_STAGE5_HARVEST_H

/* Optional companion to protocol 27. Existing mailbox and row layouts stay
   identical. This table has no write API. It is filled only for requested
   own/view rows and is bound to that observation's epoch and serial. */
enum { S5_MINERAL=1, S5_GAS=2, S5_BUILDING_SCV=4, S5_REPAIRING=5 };
typedef struct { DWORD identity, resource; LONG x,y; DWORD depot; } S5Gatherer;
typedef struct {
    DWORD magic, epoch, serial, operation, count;
    S5Gatherer rows[1700];
    /* Live wake-up hint only. Never interpret this as a snapshot or count. */
    volatile DWORD revision;
} S5Harvest;
__declspec(dllexport) S5Harvest SCAPI_HarvestV1;

/* The target's 43966D order dispatch uses 41FEA0/420020/420140 for
   gas and 4204B0/420790/420870 for minerals. The two return orders
   share 420AC0. A worker carrying a load under another order does
   not qualify. No foreign orders, queue contents or income are exposed. */
static DWORD stage5_harvest_order(BYTE *u,DWORD local) {
    WORD type;
    DWORD status;
    if(local>=12 || u[0x4c]!=local)return 0;
    type=*(WORD*)(u+0x64);
    if(type!=7 && type!=41 && type!=64)return 0;
    status=*(DWORD*)(u+0xdc);
    if(!(status&1u) || (status&0x40u) || ((status&0x20u) && u[0x4d]!=0x53))return 0;
    switch(u[0x4d]) {
    /* 1.05: 43949D dispatches 33 to 415E10 and 34 to 415930.
       A queued order / walk to the site is not work. The building acquires
       its builder at 415EBB or 416869. Repair starts at 415BA0 (state 8)
       and leaves that state on approach, loss of range or interruption. */
    case 33: {
        BYTE *site=*(BYTE**)(u+0x5c);
        if(type==7 && site && valid_unit(site) && site[0x4c]==local &&
           (*(DWORD*)(site+0xdc)&3u)==2u && *(BYTE**)(site+0x80)==u)
            return S5_BUILDING_SCV;
        return 0;
    }
    case 34: {
        BYTE *target=*(BYTE**)(u+0x5c);
        return type==7 && u[0x4e]==8 && target && valid_unit(target)?S5_REPAIRING:0;
    }
    case 0x4f: case 0x51: {
        /* Shared move handler can redirect a mineral target to order 55. */
        BYTE *target=*(BYTE**)(u+0x5c);
        if(target && valid_unit(target)) {
            WORD site=*(WORD*)(target+0x64);
            if(site>=176 && site<=178)return S5_MINERAL;
            if((site==110 || site==149 || site==157) && target[0x4c]==local &&
               (*(DWORD*)(target+0xdc)&1u))return S5_GAS;
        }
        return 0;
    }
    case 0x52: case 0x53: case 0x54:return S5_GAS;
    case 0x55: case 0x56: case 0x57: case 0x5a:return S5_MINERAL;
    default:return 0;
    }
}

/* 420B14..420B5E requires an actual grounded receiving structure.
   Hatchery upgrades retain the existing drop-off (43BBB0). */
static int stage5_receiving_base(BYTE *u,DWORD local) {
    DWORD status,type,slot;
    if(!u || local>=12 || u[0x4c]!=local || !*(BYTE**)(u+12) ||
       (u[0x4d]==0 && u[0x4e]==1))return 0;
    type=*(WORD*)(u+0x64);
    if(type>=228 || !(U32(0x6b0358+type*4u)&0x1000u))return 0;
    status=*(DWORD*)(u+0xdc);
    if(!(status&2u) || (status&4u))return 0;
    if((status&1u) || type==132 || type==133)return 1;
    slot=u[0xa4];
    if(type!=131 || slot>=5)return 0;
    type=*(WORD*)(u+0x98+slot*2);
    return type==132 || type==133;
}

/* Observe the actual return target in the ordinary own-unit frame walk.
   A short trip can end between two census requests. Do not guess by range.
   The cached pointer is only ever a validated slot of this epoch's pool. */
typedef struct {
    DWORD epoch,worker,kind,depot,unique,frame;
    BYTE *base,*sprite;
} S5Delivery;
static S5Delivery stage5_deliveries[1700];

static DWORD stage5_harvest_track(BYTE *u,DWORD local,DWORD identity) {
    DWORD kind=stage5_harvest_order(u,local);
    S5Delivery *link=&stage5_deliveries[(u-AT(0x5b2e68))/0x148u];
    BYTE *base;
    if(!identity || !kind || link->epoch!=SCAPI_State.epoch ||
       (DWORD)(SCAPI_State.scene_frame_count-link->frame)>1u ||
       link->worker!=identity || link->kind!=kind) {
        link->epoch=SCAPI_State.epoch;link->worker=identity;link->kind=kind;
        link->base=NULL;link->depot=0;
    }
    link->frame=SCAPI_State.scene_frame_count;
    if(!kind || !identity)return 0;
    if(kind==S5_REPAIRING)return 0;
    if(kind==S5_BUILDING_SCV) {
        /* Reuse the receiver column only for the verified own building. */
        link->depot=stage5_entity_observe(*(BYTE**)(u+0x5c),1);
        return link->depot;
    }
    base=link->base;
    if(base && (base[0xa5]!=link->unique || *(BYTE**)(base+12)!=link->sprite ||
                !stage5_receiving_base(base,local))) {
        link->base=NULL;link->depot=0;
    }
    if(u[0x4d]==0x54 || u[0x4d]==0x5a) {
        base=*(BYTE**)(u+0x5c);
        /* The engine briefly clears +5C between choosing a return order
           and acquiring its target. Preserve an otherwise valid assignment. */
        if(base && base!=link->base && valid_unit(base) && stage5_receiving_base(base,local)) {
            link->base=base;link->unique=base[0xa5];link->sprite=*(BYTE**)(base+12);
            link->depot=stage5_entity_observe(base,1);
        }
    }
    return link->depot;
}

/* Wake the existing owner of the mailbox on actual job/receiver changes,
   including a departing worker in an ordinary mixed selection. Selecting,
   issuing a queued order, walking, waiting and returning alone are silent. */
static DWORD harvest_changed,harvest_count;
#include "stage5_depot_sight.h"

static DWORD stage5_harvest_sample(BYTE *u,DWORD local,DWORD identity) {
    S5Delivery *link=&stage5_deliveries[(u-AT(0x5b2e68))/0x148u];
    DWORD old=link->kind,previous=link->depot,worker=link->worker;
    DWORD depot=stage5_harvest_track(u,local,identity);
    if(depot && link->base && (link->kind==S5_MINERAL || link->kind==S5_GAS))
        stage5_depot_tally(link->base,depot,link->kind);
    if(old!=link->kind || previous!=depot || (link->kind && worker!=identity))
        harvest_changed=1;
    return link->kind?1u:0u;
}

static void stage5_harvest_frame_end(DWORD count) {
    /* A lost unit may have no final sample at all. */
    if(harvest_changed || count!=harvest_count)++SCAPI_HarvestV1.revision;
    harvest_changed=0;harvest_count=count;
}

static DWORD stage5_harvest_site(BYTE *target,DWORD local,LONG *x,LONG *y) {
    BYTE *sp;
    DWORD kind,resource,mask,*tiles,count;
    int bounds[4];
    if(!target || !valid_unit(target))return 0;
    kind=*(WORD*)(target+0x64);
    resource=stage5_resource_class(kind);
    if(!resource || kind==188 || target[0x4c]>=12)return 0;
    if(resource==S5_GAS && (target[0x4c]!=local || !(*(DWORD*)(target+0xdc)&1u)))return 0;
    /* Same positive visibility criteria as the legal resource census. */
    sp=*(BYTE**)(target+12);
    mask=U32(0x65098c);
    if(!mask || mask>255 || !(sp[12]&mask) ||
       ((*(DWORD*)(target+0xdc)&0x300u) && !(*(DWORD*)(target+0xe4)&mask)))return 0;
    if(!SCAPI_State.width_tiles || !SCAPI_State.height_tiles ||
       SCAPI_State.width_tiles>256 || SCAPI_State.height_tiles>256)return 0;
    count=SCAPI_State.width_tiles*SCAPI_State.height_tiles;
    tiles=(DWORD*)(uintptr_t)SCAPI_State.tile_pointer;
    if(!tiles || (uintptr_t)tiles>0xffffffffu-count*4u || !readable(tiles,count*4u) ||
       stage5_resource_visible(target,sp,bounds,tiles,mask)!=SC_OK)return 0;
    *x=*(short*)(sp+20);
    *y=*(short*)(sp+22);
    return resource;
}

static DWORD stage5_gatherer(BYTE *u,DWORD local,LONG *x,LONG *y) {
    DWORD order,kind,found;
    BYTE *site;
    kind=stage5_harvest_order(u,local);
    *x=*y=-1;
    if(!kind)return 0;
    if(kind==S5_REPAIRING)return kind;
    if(kind==S5_BUILDING_SCV) {
        BYTE *sp=*(BYTE**)(*(BYTE**)(u+0x5c)+12);
        *x=*(short*)(sp+20);*y=*(short*)(sp+22);
        return kind;
    }
    order=u[0x4d];
    /* 420009 and 42063A/4206DE save the resource. 420BE5 retrieves it
       on return. The current return target at +5C is the depot, not a site. */
    if(order==0x54 || order==0x5a)site=*(BYTE**)(u+0xc8);
    else site=*(BYTE**)(u+0x5c);
    found=stage5_harvest_site(site,local,x,y);
    if(!found && (order==0x52 || order==0x53 || order==0x56 || order==0x57))
        found=stage5_harvest_site(*(BYTE**)(u+0xc8),local,x,y);
    if(found!=kind)*x=*y=-1;
    return kind;
}

static void stage5_harvest_row(BYTE *u,DWORD local,DWORD identity) {
    LONG x,y;
    DWORD kind=stage5_gatherer(u,local,&x,&y);
    S5Gatherer *row;
    DWORD depot=0;
    if(!identity)return;
    if(SCAPI_State.operation==SC_OWN_OVERVIEW) {
        if(kind)depot=stage5_harvest_track(u,local,identity);
        else if(stage5_receiving_base(u,local)) {
            kind=3;
            stage5_depot_snapshot(u,identity);
        }
    }
    if(!kind)return;
    /* Caller visits at most 1700 distinct rows in the original snapshot. */
    row=&SCAPI_HarvestV1.rows[SCAPI_HarvestV1.count++];
    row->identity=identity;row->resource=kind;row->x=x;row->y=y;row->depot=depot;
}

/* Use only the current, already dwell-qualified own screen entries.
   Recheck their incarnation and camera before any observation or click. */
static BYTE *stage5_screen_worker(DWORD index,DWORD local) {
    WORD slot=scene_view_slots[index];
    ScapiSceneTrack *track;
    BYTE *u;
    if(slot>=1700 || scene_view[index].relation!=1 || scene_epoch!=SCAPI_State.epoch ||
       scene_camera_x!=SCAPI_State.camera_x || scene_camera_y!=SCAPI_State.camera_y)return NULL;
    track=&scene_tracks[slot];
    if(!track->live || !track->in_camera || track->owner!=local ||
       (track->type!=7 && track->type!=41 && track->type!=64))return NULL;
    u=AT(0x5b2e68)+slot*0x148u;
    if(!valid_unit(u) || u[0x4c]!=local || track->unique!=u[0xa5] ||
       track->type!=*(WORD*)(u+0x64) || track->sprite!=(DWORD)(uintptr_t)*(BYTE**)(u+12))return NULL;
    return u;
}

static void stage5_harvest_begin(void) {
    DWORD i,local;
    SCAPI_HarvestV1.magic=0x31564853u;
    SCAPI_HarvestV1.epoch=SCAPI_State.epoch;
    SCAPI_HarvestV1.serial=SCAPI_State.serial;
    SCAPI_HarvestV1.operation=SCAPI_State.operation;
    SCAPI_HarvestV1.count=0;
    if(SCAPI_State.operation!=SC_OWN_OVERVIEW)return;
    SCAPI_DepotSightV1.magic=0x31534453u;
    SCAPI_DepotSightV1.epoch=SCAPI_State.epoch;
    SCAPI_DepotSightV1.serial=SCAPI_State.serial;
    SCAPI_DepotSightV1.operation=SC_OWN_OVERVIEW;
    SCAPI_DepotSightV1.count=0;
    if(SCAPI_State.pause || !SCAPI_State.view_wait_ms || !SCAPI_State.dynamic_wait_ms)return;
    /* Only the current dwell-qualified scene. Never use the resource
       coordinates of the harvest table to infer worker visibility. */
    local=U32(0x4f30c0);
    for(i=0;i<scene_count;++i) {
        BYTE *u=stage5_screen_worker(i,local);
        DWORD id=scene_view[i].flags>>5;
        if(u && id && !(*(DWORD*)(u+0xdc)&0x60u) && !((*(BYTE**)(u+12))[14]&0x20u)) {
            S5DepotSightRow *row=&SCAPI_DepotSightV1.rows[SCAPI_DepotSightV1.count++];
            memset(row,0,sizeof(*row));row->identity=id;row->flags=S5_WORKER_IN_VIEW;
        }
    }
}

static void stage5_harvest_view(void) {
    DWORD i,local=U32(0x4f30c0);
    stage5_harvest_begin();
    for(i=0;i<scene_count;++i) {
        BYTE *u=stage5_screen_worker(i,local);
        if(u)stage5_harvest_row(u,local,scene_view[i].flags>>5);
    }
}

static DWORD stage5_select_gatherer(void) {
    DWORD i,count=0,local=U32(0x4f30c0),kind=(DWORD)SCAPI_State.x;
    BYTE *choices[1700],*u;
    int x,y;
    if((kind!=S5_MINERAL && kind!=S5_GAS) || SCAPI_State.y<0 || SCAPI_State.add_selection ||
       SCAPI_State.x2 || SCAPI_State.y2 || SCAPI_State.queued_order)return SC_BAD_ARGUMENT;
    if(stage5_entity_fault || local>=12 || !SCAPI_State.view_wait_ms ||
       !SCAPI_State.dynamic_wait_ms)return SC_UNINITIALIZED;
    for(i=0;i<scene_count;++i) {
        u=stage5_screen_worker(i,local);
        if(!u || stage5_harvest_order(u,local)!=kind || (*(DWORD*)(u+0xdc)&0x60u) ||
           ((*(BYTE**)(u+12))[14]&0x20u) || !stage4_view_anchor(u,&x,&y))continue;
        choices[count++]=u;
    }
    if(!count)return SC_NO_SELECTABLE_UNIT;
    /* Python supplies one independent random draw. Never advance game RNG. */
    u=choices[(DWORD)SCAPI_State.y%count];
    if(stage5_harvest_order(u,local)!=kind || !stage4_view_anchor(u,&x,&y))
        return SC_NO_SELECTABLE_UNIT;
    /* Same replacement path as the normal point click. If application
       itself is uncertain, never report an empty pre-click candidate set. */
    {
        void *one[1];
        one[0]=u;
        return apply_selection(1,one,1)==SC_OK?SC_OK:SC_QUEUE_UNCONFIRMED;
    }
}
#endif
