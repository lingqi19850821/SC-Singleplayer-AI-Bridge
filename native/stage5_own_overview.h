#ifndef SCAPI_STAGE5_OWN_OVERVIEW_H
#define SCAPI_STAGE5_OWN_OVERVIEW_H
/* Snapshot of real local-owned entities, independent of the current camera.
   Private identities/name pointers are transport fields, not public handles.
   Protocol25 layout: <IIii13I>, 68 bytes. Reserved queue fields stay zero.
   Only research/upgrade work names are sampled; no production queue or timer.
   Unknown positions have flags bit 1 clear.
   Shared observation identities join the lawful own and view sources. */
typedef struct ScapiOwnOverviewItem {
    DWORD identity,type;
    LONG x,y;
    DWORD flags,name_address,carrier_identity;
    DWORD work_valid,queue_count,queue_name0,queue_name1,queue_name2,queue_name3,queue_name4;
    DWORD research_name,upgrade_name;
    DWORD command_identity; /* private finite native encoding, never public */
} ScapiOwnOverviewItem;
/* Fixed 68-byte own-unit row (same layout as ScapiOwnOverviewItem). */
typedef ScapiOwnOverviewItem ScapiOwnUnit;
enum { S5_OWN_BUILDING=1,S5_OWN_POSITION=2,S5_OWN_CARRIER_POSITION=4,
       S5_OWN_INCOMPLETE=8,S5_OWN_HIDDEN_HEALTH=16,S5_OWN_LOADED=32 };
/* The high bit is outside the finite native carrier identity. A marked worker
   has an optional name in the trailer at the same row index; the low bits
   retain its transport identity. Unmarked rows need no trailer read. */
#define S5_OWN_CARRYING_FOREIGN_ITEM 0x80000000u
typedef struct { DWORD type,name_address; } ScapiHeldItem;
static struct {
    ScapiOwnUnit rows[1700];
    ScapiHeldItem held[1700];
} stage5_own_buffer;
#define stage5_own_items (stage5_own_buffer.rows)

/* The active-work icon tooltip at 4A3D0E..4A3D76 reads exactly the active
   tech/upgrade's loaded name: tech label 69F658, upgrade label 6B0B28.
   4AA3D0 -> 4D5AB0 resolves a one-based index from the loaded 68D344 table.
   These names have no two-byte command-button header. Bound the loaded table
   and offset before returning a private pointer; no whole-table export. */
static DWORD stage5_work_name(DWORD label) {
    BYTE *table=*(BYTE**)AT(0x68d344);DWORD count,offset;
    if(!label || !readable(table,2))return 0;
    count=*(WORD*)table;
    if(label>count || !readable(table,2+2*count))return 0;
    offset=*(WORD*)(table+2*label);
    if(offset<2+2*count || !readable(table+offset,1))return 0;
    return (DWORD)(uintptr_t)(table+offset);
}
static void stage5_own_work(BYTE *u,ScapiOwnOverviewItem *item) {
    DWORD research=u[0xc8],upgrade=u[0xc9];
    DWORD research_name=0,upgrade_name=0;
    /* 421966..421989 initializes these building-only union fields to 44/61;
       43A689/43A862 start a project; native cancellation restores sentinels.
       Reject malformed or simultaneous projects instead of inventing idle. */
    if(research>44 || upgrade>61 || (research<44 && upgrade<61))return;
    if(research<44) {
        research_name=stage5_work_name(U16(0x69f658+2*research));
        if(!research_name)return;
    }
    if(upgrade<61) {
        upgrade_name=stage5_work_name(U16(0x6b0b28+2*upgrade));
        if(!upgrade_name)return;
    }
    item->research_name=research_name;item->upgrade_name=upgrade_name;item->work_valid=1;
}

static DWORD stage5_own_identity(BYTE *u) {
    /* Exact native 424B80..424BB2 encoding; caller already validated pool. */
    return (DWORD)((u-AT(0x5b2e68))/0x148u+1u)|((DWORD)u[0xa5]<<11);
}
static int stage5_own_entity(BYTE *u,DWORD local) {
    DWORD type;
    if(!valid_unit(u) || u[0x4c]!=local)return 0;
    type=*(WORD*)(u+0x64);
    if(type>=228 || (U32(0x6b0358+type*4u)&0x10u))return 0;
    /* Actual target name-index: scanner/map-revealer/disruption/dark-swarm
       are spell or internal entities, not an additional owned actor. */
    return type!=33 && type!=73 && type!=101 && type!=105 && type!=202;
}
static int stage5_own_position(BYTE *u,LONG *x,LONG *y) {
    BYTE *sprite=*(BYTE**)(u+12);
    LONG px=*(short*)(sprite+20),py=*(short*)(sprite+22);
    if(!SCAPI_State.width_tiles || !SCAPI_State.height_tiles || px<0 || py<0 ||
       (DWORD)px>=SCAPI_State.width_tiles*32u ||
       (DWORD)py>=SCAPI_State.height_tiles*32u)return 0;
    *x=px;*y=py;return 1;
}
static BYTE *stage5_own_carrier(BYTE *u,DWORD local) {
    BYTE *carrier=*(BYTE**)(u+0x80);
    DWORD type,cap,i,encoded;
    if(carrier==u || !stage5_own_entity(carrier,local) ||
       (*(DWORD*)(carrier+0xdc)&0x60u))return NULL;
    type=*(WORD*)(carrier+0x64);cap=U8(0x6ace30+type);
    if(!cap || cap>8)return NULL;
    encoded=stage5_own_identity(u);
    /* Same reciprocal cargo identity used by stage5_collect_cargo. Do not
       truncate a corrupt/nonrepresentable identity to a coincidental WORD. */
    if(encoded>0xffffu)return NULL;
    for(i=0;i<cap;++i)if(*(WORD*)(carrier+0xb0+2*i)==encoded)return carrier;
    return NULL;
}
/* The 1.05 own census runs on the game thread. For a Nydus Canal only,
   the never-loaded building uses the carrier word as a tagged peer identity.
   A zero word on older bridges means unsupported, not a verified empty link.
   The game sets both pointers during construction (43BF51/59), but entry
   checks both completed bits (43DE84..43DE9E). No other owner is published. */
#define S5_OWN_NYDUS_LINK 0x40000000u
static DWORD stage5_own_nydus(BYTE *u,DWORD local) {
    BYTE *peer=*(BYTE**)(u+0xd0);
    if(!peer || peer==u || !(u[0xdc]&1u) || !u[0x4d] || *(LONG*)(u+8)<=0 ||
       !stage5_own_entity(peer,local) || *(WORD*)(peer+0x64)!=134 ||
       !(peer[0xdc]&1u) || !peer[0x4d] || *(LONG*)(peer+8)<=0 ||
       *(BYTE**)(peer+0xd0)!=u)return S5_OWN_NYDUS_LINK;
    return S5_OWN_NYDUS_LINK|stage5_own_identity(peer);
}
static int stage5_mission_item(DWORD type) {
    /* Target name table: Uraj/Khalis crystals, Flag through Khaydarin Crystal.
       The mineral chunks and the six gas pickups begin at 220. */
    return type==128 || type==129 || (type>=215 && type<=219);
}
static int stage5_item_worker_type(DWORD type) {
    return type==7 || type==41 || type==64;
}
static void stage5_own_worker_accessory(BYTE *worker,DWORD local,DWORD index) {
    BYTE *held,*sprite,*image;
    DWORD type,overlay,steps=0;
    if((worker[0xe0]&7u)!=4u)return;
    held=*(BYTE**)(worker+0xc0);
    if(!valid_unit(held) || held[0x4c]==local || held[0x4c]>=12)return;
    type=*(WORD*)(held+0x64);
    if(!stage5_mission_item(type) || *(BYTE**)(held+0xd4)!=worker)return;
    /* The target rejects same-owner flags at 43215F..432177. Pickup attaches
       this specific image to the worker at 42385C..42389B and retains the
       item's owner's color. A bare foreign entity never becomes a roster row. */
    overlay=type==128?0x3beu:type==129?0x3bfu:type+0xb1u;
    sprite=*(BYTE**)(worker+12);
    for(image=*(BYTE**)(sprite+0x1c);image;image=*(BYTE**)(image+4)) {
        if(++steps>5220u || !stage4_sprite_chain_image_ok(image,sprite))return;
        if(*(WORD*)(image+8)==overlay && !(*(WORD*)(image+0xc)&0x40u)) {
            DWORD name=(DWORD)(uintptr_t)((UnitNameFn)AT(0x425390))(type);
            if(!name)return;
            stage5_own_buffer.held[index].type=type;
            stage5_own_buffer.held[index].name_address=name;
            stage5_own_items[index].carrier_identity|=S5_OWN_CARRYING_FOREIGN_ITEM;
            return;
        }
    }
}
static void stage5_own_mission_item_position(BYTE *u,DWORD local,ScapiOwnUnit *item) {
    BYTE *worker=*(BYTE**)(u+0xd4),*source;
    DWORD type,status;
    if(!worker) {
        /* On drop the game places the item before clearing both links.
           Report the ground position once the item is unloaded and visible. */
        if(!(item->flags&S5_OWN_LOADED) && !((*(BYTE**)(u+12))[14]&0x20u) &&
           stage5_own_position(u,&item->x,&item->y))item->flags|=S5_OWN_POSITION;
        return;
    }
    if(!stage5_own_entity(worker,local))return;
    type=*(WORD*)(worker+0x64);
    /* Target 1.05 pickup 42388F/4238D8 sets reciprocal links; 4238DE sets
       item carry bit 4. Drop 423A64 excludes mineral/gas bits and 423B5A..
       423B6D clears both links. Coordinates alone never identify a worker. */
    if(!stage5_item_worker_type(type) || *(BYTE**)(worker+0xc0)!=u ||
       (worker[0xe0]&7u)!=4u)return;
    item->carrier_identity=stage5_own_identity(worker);
    item->flags|=S5_OWN_LOADED;
    status=*(DWORD*)(worker+0xdc);
    source=worker;
    if(status&0x40u)source=stage5_own_carrier(worker,local);
    else if(status&0x20u)return;
    if(source && stage5_own_position(source,&item->x,&item->y))
        item->flags|=S5_OWN_POSITION|S5_OWN_CARRIER_POSITION;
}
static DWORD stage5_own_overview(void) {
    DWORD i,count=0,local=U32(0x4f30c0);
    if(SCAPI_State.expected_epoch!=SCAPI_State.epoch)return SC_STALE_EPOCH;
    if(!SCAPI_State.active || !SCAPI_State.tile_pointer || local>=12)return SC_UNINITIALIZED;
    if(SCAPI_State.own_serial>=0xfffffffeu)return SC_INCOMPATIBLE_STATE;
    InterlockedIncrement((LONG*)&SCAPI_State.own_serial);
    stage5_entity_own_begin();
    stage5_harvest_begin();
    SCAPI_State.own_address=(DWORD)(uintptr_t)stage5_own_items;
    SCAPI_State.own_count=0;
    for(i=0;i<1700;++i) {
        BYTE *u=AT(0x5b2e68)+i*0x148u,*source=u;
        ScapiOwnOverviewItem *item;
        DWORD type,status;
        if(!stage5_own_entity(u,local))continue;
        item=&stage5_own_items[count++];memset(item,0,sizeof(*item));
        type=*(WORD*)(u+0x64);status=*(DWORD*)(u+0xdc);
        /* Loaded in a transport/bunker (0x40) or in a hangar (0x20), whether
           or not the special parent chain currently resolves the carrier. */
        if((status&0x40u) || (status&0x20u))item->flags|=S5_OWN_LOADED;
        item->identity=stage5_entity_observe(u,1);item->type=type;
        item->command_identity=stage5_own_identity(u);
        stage5_harvest_row(u,local,item->identity);
        if(U32(0x6b0358+type*4u)&1u) {
            item->flags|=S5_OWN_BUILDING;
            /* Native completed bit0 is the only construction-finished fact. */
            if(!(status&1u))item->flags|=S5_OWN_INCOMPLETE;
        }
        /* Missing current health readout is metadata, not an invented value. */
        if(!panel_health_visible(u))item->flags|=S5_OWN_HIDDEN_HEALTH;
        item->name_address=(DWORD)(uintptr_t)((UnitNameFn)AT(0x425390))(type);
        if(item->flags&S5_OWN_BUILDING)stage5_own_work(u,item);
        if(stage5_mission_item(type)) {
            stage5_own_mission_item_position(u,local,item);
        } else if(status&0x40u) {
            source=stage5_own_carrier(u,local);
            if(source) {
                item->carrier_identity=stage5_own_identity(source);
                if(stage5_own_position(source,&item->x,&item->y))
                    item->flags|=S5_OWN_POSITION|S5_OWN_CARRIER_POSITION;
            }
        } else if(!(status&0x20u)) {
            /* Never use a hidden ammunition sprite as a current position.
               Carrier fighters are only counted in the legal screen view. */
            if(!(type==85 && ((*(BYTE**)(u+12))[14]&0x20u)) &&
               stage5_own_position(u,&item->x,&item->y))item->flags|=S5_OWN_POSITION;
        }
        if(type==134 && (item->flags&S5_OWN_BUILDING) && !(item->flags&S5_OWN_LOADED))
            item->carrier_identity=stage5_own_nydus(u,local);
        if(stage5_item_worker_type(type))stage5_own_worker_accessory(u,local,count-1);
    }
    stage5_entity_own_end();
    SCAPI_State.own_count=stage5_entity_fault?0:count;
    InterlockedIncrement((LONG*)&SCAPI_State.own_serial);
    return stage5_entity_fault?SC_INCOMPATIBLE_STATE:SC_OK;
}
#endif
