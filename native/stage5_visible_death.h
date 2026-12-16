#ifndef SCAPI_STAGE5_VISIBLE_DEATH_H
#define SCAPI_STAGE5_VISIBLE_DEATH_H
/* In 1.05 the final damage comparison at 41A8B9 sends nonlethal
   hits to 41A987. The lethal path alone clears the victim's HP here,
   then calls 427700 and 40E930. EDI is still the victim. The preceding
   cargo loop, removal, cancellation and morph paths are not observed. */
static const BYTE stage5_death_prefix[]={0xc7,0x47,0x08,0,0,0,0};
static int stage5_death_abi_valid(void) {
    static const BYTE decision[]={0x8b,0x47,0x08,0x3b,0xc8,0x0f,0x8c,0xc6,0,0,0};
    static const BYTE terminal[]={0xe8,0xd2,0xcd,0,0,0x8b,0x54,0x24,0x1c,0x8b,0xcf,0xe8,0xf7,0x3f,0xff,0xff};
    return readable(AT(0x41a8b6),sizeof(decision)) &&
        !memcmp(AT(0x41a8b6),decision,sizeof(decision)) &&
        readable(AT(0x41a922),sizeof(stage5_death_prefix)+sizeof(terminal)) &&
        !memcmp(AT(0x41a922),stage5_death_prefix,sizeof(stage5_death_prefix)) &&
        !memcmp(AT(0x41a929),terminal,sizeof(terminal));
}

static void stage5_visible_death(BYTE *u) {
    DWORD local=U32(0x4f30c0),owner,type,slot,now,flags;
    BYTE *sp,payload[4];int x,y;
    const ScapiSceneTrack *track;
    S5EntityIdentity *entity;
    /* The event callback already checked the UI thread and stream epoch.
       Require a qualified view identity AND a fresh visible point before
       deletion. Never allocate an identity merely because something died. */
    if(local>=12 || !SCAPI_State.active || !SCAPI_State.tile_pointer ||
       (SCAPI_State.pause && !U8(0x6b0cf8)) || scene_epoch!=SCAPI_State.epoch ||
       stage5_entity_epoch!=SCAPI_State.epoch || !valid_unit(u))return;
    owner=u[0x4c];type=*(WORD*)(u+0x64);sp=*(BYTE**)(u+12);
    if(type>=228 || owner>=12 || !*(DWORD*)(u+8) || (sp[14]&0x20u) ||
       (*(DWORD*)(u+0xdc)&0x60u))return;
    if(owner!=local && (owner>=8 || stage4_rescuable_owner(owner) ||
       U8(0x50d39c+12*local+owner)))return;
    slot=(DWORD)((u-AT(0x5b2e68))/0x148u);
    track=&scene_tracks[slot];entity=&stage5_entities[slot];now=real_tick();
    if(!track->live || !track->in_camera || !track->screen.active ||
       !SCAPI_State.view_wait_ms || now-track->screen.since<SCAPI_State.view_wait_ms ||
       track->unique!=u[0xa5] || track->owner!=owner || track->type!=type ||
       track->sprite!=(DWORD)(uintptr_t)sp || !entity->continuous || !entity->identity ||
       entity->unique!=track->unique || entity->sprite!=track->sprite ||
       SCAPI_State.width_tiles!=U16(0x4fef3c) || SCAPI_State.height_tiles!=U16(0x4fef3e) ||
       SCAPI_State.camera_x!=I32(0x51bce4) || SCAPI_State.camera_y!=I32(0x51bce0) ||
       SCAPI_State.camera_max_x!=I32(0x51bcd0) || SCAPI_State.camera_max_y!=I32(0x51bcac) ||
       !stage4_view_anchor(u,&x,&y) ||
       (owner!=local && stage4_footprint_vision(sp,type,U32(0x65098c))==S4_VISION_FOG))return;
    /* Private journal body: sprite (LE16), type for learned-name lookup,
       bit 0 enemy, bit 1 building. Larvae never expose coordinates. */
    flags=(owner!=local?1u:0u)|((U32(0x6b0358+type*4u)&1u)?2u:0u);
    payload[0]=sp[8];payload[1]=sp[9];payload[2]=(BYTE)type;payload[3]=(BYTE)flags;
    if(type==35)x=y=-1;
    stage4_event_append_at(now,S5_EVENT_VISIBLE_DEATH,x,y,entity->identity,payload,sizeof(payload));
    if(owner!=local)memset(entity,0,sizeof(*entity));
}
#endif
