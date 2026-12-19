#ifndef SCAPI_STAGE5_ENTITY_IDENTITY_H
#define SCAPI_STAGE5_ENTITY_IDENTITY_H
#include "stage4_attention_clock.h"
/* This table is private. Only qualified public observations allocate a
   serial. Identity can survive an observation gap, but never a target,
   a position, a current contact or permission to report a death. */
typedef struct S5EntityIdentity {
    DWORD identity,unique,sprite,continuous,seen,owned,own_seen;
    DWORD enemy,owner,building;
    ScapiAttentionClock missing;
} S5EntityIdentity;
static S5EntityIdentity stage5_entities[1700];
static DWORD stage5_entity_epoch,stage5_entity_serial,stage5_entity_fault;
static void stage5_entity_scope(void) {
    if(stage5_entity_epoch!=SCAPI_State.epoch) {
        memset(stage5_entities,0,sizeof(stage5_entities));
        stage5_entity_epoch=SCAPI_State.epoch;stage5_entity_serial=stage5_entity_fault=0;
    }
}
static DWORD stage5_entity_next(void) {
    /* Fits flags bits5..31. Exhaustion is explicit and never wraps. */
    if(stage5_entity_serial>=0x07ffffffu) {
        stage5_entity_fault=1;SCAPI_State.enable_actions=0;return 0;
    }
    return ++stage5_entity_serial;
}
static DWORD stage5_entity_observe(BYTE *u,int owned) {
    DWORD slot,sprite,building=0;S5EntityIdentity *entry;
    stage5_entity_scope();
    if(!valid_unit(u)){stage5_entity_fault=1;return 0;}
    slot=(DWORD)((u-AT(0x5b2e68))/0x148u);
    entry=&stage5_entities[slot];sprite=(DWORD)(uintptr_t)*(BYTE**)(u+12);
    if(entry->enemy)memset(entry,0,sizeof(*entry));
    /* Own actors already have a continuous roster. Allied and neutral
       buildings can leave the entire observation set on a camera pan.
       Match their incarnation only when the view qualifies again. Never
       extend continuous visibility, or identify a replacement by position. */
    if(!owned) {
        DWORD type=*(WORD*)(u+0x64);
        if(type<228)building=U32(0x6b0358+type*4u)&1u;
    }
    if((!entry->continuous && !(building && entry->building && entry->owner==u[0x4c])) ||
       entry->unique!=u[0xa5] || entry->sprite!=sprite) {
        entry->identity=stage5_entity_next();
        if(!entry->identity)return 0;
        entry->unique=u[0xa5];entry->sprite=sprite;
    }
    entry->building=building;entry->owner=u[0x4c];
    entry->continuous=entry->seen=1;entry->owned=owned?1u:0u;
    if(owned)entry->own_seen=1;
    return entry->identity;
}
/* Called only after lawful minimap visibility or a current screen anchor.
   Reacquisition precedes both public dwell gates. Never follow a hidden
   pointer or infer an absence reason from an empty or changed pool slot. */
static void stage5_enemy_sight(DWORD slot,BYTE *u,BYTE *sp,DWORD owner,DWORD type) {
    S5EntityIdentity *entry=&stage5_entities[slot];
    if(!entry->enemy || entry->owner!=owner || entry->unique!=u[0xa5] ||
       entry->sprite!=(DWORD)(uintptr_t)sp) {
        memset(entry,0,sizeof(*entry));
        entry->enemy=1;entry->owner=owner;entry->unique=u[0xa5];
        entry->sprite=(DWORD)(uintptr_t)sp;
    }
    entry->building=U32(0x6b0358+type*4u)&1u; /* includes lifted buildings */
    entry->seen=1;entry->continuous=0;
    scapi_attention_reset(&entry->missing);
}
static DWORD stage5_enemy_identity(DWORD slot,int in_view) {
    S5EntityIdentity *entry=&stage5_entities[slot];
    if(!entry->enemy || !entry->seen){stage5_entity_fault=1;return 0;}
    if(!entry->identity)entry->identity=stage5_entity_next();
    entry->continuous=in_view && entry->identity;
    return entry->identity;
}
static void stage5_entity_frame_begin(DWORD now) {
    DWORD i;stage5_entity_scope();
    for(i=0;i<1700;++i) {
        S5EntityIdentity *entry=&stage5_entities[i];
        /* Expire before processing a sighting on the boundary tick, even
           when no intermediate sample was taken. DWORD subtraction wraps. */
        if(entry->missing.active && now-entry->missing.since>=10000u)
            memset(entry,0,sizeof(*entry));
        entry->seen=0;
    }
}
static void stage5_entity_frame_end(DWORD now) {
    DWORD i;
    for(i=0;i<1700;++i)if(!stage5_entities[i].seen) {
        S5EntityIdentity *entry=&stage5_entities[i];
        entry->continuous=0;
        if(entry->enemy && !entry->building)scapi_attention_elapsed(&entry->missing,now,1);
    }
}
static void stage5_entity_own_begin(void) {
    DWORD i;stage5_entity_scope();
    for(i=0;i<1700;++i)stage5_entities[i].own_seen=0;
}
static void stage5_entity_own_end(void) {
    DWORD i;
    for(i=0;i<1700;++i)if(stage5_entities[i].owned && !stage5_entities[i].own_seen) {
        stage5_entities[i].continuous=stage5_entities[i].owned=0;
    }
}
#endif
