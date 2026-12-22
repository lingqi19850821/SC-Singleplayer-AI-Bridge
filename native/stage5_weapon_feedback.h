#ifndef SCAPI_STAGE5_WEAPON_FEEDBACK_H
#define SCAPI_STAGE5_WEAPON_FEEDBACK_H
/* Exact 1.05 impact observations. Only the owned victim can be identified. */
enum { S5_HOOK_WEAPON_DAMAGE=9,S5_HOOK_WEAPON_MELEE=10,S5_HOOK_WEAPON_BULLET=11 };
static const BYTE stage5_weapon_damage_prefix[]={0x8a,0x54,0x24,0x18,0x33,0xc9};
static const BYTE stage5_weapon_halluc_prefix[]={0x33,0xc9,0x80,0xfb,0x22,0x0f,0x95,0xc1};

static int stage5_weapon_abi_valid(void) {
    return readable(AT(0x41ab52),sizeof(stage5_weapon_damage_prefix)) &&
        !memcmp(AT(0x41ab52),stage5_weapon_damage_prefix,sizeof(stage5_weapon_damage_prefix)) &&
        readable(AT(0x41a0e0),sizeof(stage5_weapon_halluc_prefix)) &&
        !memcmp(AT(0x41a0e0),stage5_weapon_halluc_prefix,sizeof(stage5_weapon_halluc_prefix)) &&
        readable(AT(0x41a7c3),sizeof(stage5_weapon_halluc_prefix)) &&
        !memcmp(AT(0x41a7c3),stage5_weapon_halluc_prefix,sizeof(stage5_weapon_halluc_prefix));
}
static void stage5_weapon_fault(DWORD error) {
    SCAPI_State.events_fault=error;scapi_event_mark_invalid(event_stream,error);
}
static int stage5_weapon_visible(BYTE *u,int *x,int *y) {
    BYTE *sp;int ax,ay,wx,wy;
    DWORD scale=SCAPI_State.minimap_scale,w=SCAPI_State.minimap_width,h=SCAPI_State.minimap_height;
    int left=SCAPI_State.minimap_left,top=SCAPI_State.minimap_top;
    /* Sampling and impacts both run on the engine thread. Refuse a previous
       camera snapshot rather than applying old geometry to the new picture. */
    if(!valid_unit(u) || u[0x4c]!=U32(0x4f30c0) || U32(0x4f30c0)>=12 ||
       SCAPI_State.width_tiles!=U16(0x4fef3c) || SCAPI_State.height_tiles!=U16(0x4fef3e) ||
       SCAPI_State.camera_x!=I32(0x51bce4) || SCAPI_State.camera_y!=I32(0x51bce0) ||
       SCAPI_State.camera_max_x!=I32(0x51bcd0) || SCAPI_State.camera_max_y!=I32(0x51bcac) ||
       !scale || !w || !h || w>128 || h>128 ||
       w*scale!=SCAPI_State.width_tiles*32u || h*scale!=SCAPI_State.height_tiles*32u ||
       !stage4_view_anchor(u,&ax,&ay))return 0;
    sp=*(BYTE**)(u+12);wx=*(short*)(sp+20);wy=*(short*)(sp+22);
    if(wx<0 || wy<0 || (DWORD)wx>=w*scale || (DWORD)wy>=h*scale)return 0;
    *x=left+wx/(int)scale;*y=top+wy/(int)scale;
    return 1;
}

static int stage5_own_entity(BYTE *u,DWORD local);
typedef struct S5AttackLocation {
    int pixel_x,pixel_y,camera_x,camera_y;
    BYTE victim_type;
} S5AttackLocation;
typedef struct S5AttackClock {
    DWORD identity,unique,sprite,sent_tick;
} S5AttackClock;
static S5AttackClock stage5_attack_clocks[1700];
static void stage5_attack_reset(void) {
    memset(stage5_attack_clocks,0,sizeof(stage5_attack_clocks));
}

static int stage5_attack_location(BYTE *u,S5AttackLocation *out) {
    DWORD local=U32(0x4f30c0),width=SCAPI_State.minimap_width,height=SCAPI_State.minimap_height;
    DWORD scale=SCAPI_State.minimap_scale,tiles_x=U16(0x4fef3c),tiles_y=U16(0x4fef3e);
    int max_x=I32(0x51bcd0),max_y=I32(0x51bcac),camera_x=I32(0x51bce4),camera_y=I32(0x51bce0);
    BYTE *sprite;short *extent;int wx,wy,cell_x,cell_y,view_w,view_h;WORD type;
    if(local>=12 || !stage5_own_entity(u,local) || (*(DWORD*)(u+0xdc)&0x60u) ||
       !scale || scale>64 || SCAPI_State.width_tiles!=tiles_x || SCAPI_State.height_tiles!=tiles_y)return 0;
    sprite=*(BYTE**)(u+12);type=*(WORD*)(u+0x64);
    out->victim_type=(BYTE)type; /* stage5_own_entity checked type < 228 */
    if((type==73 || type==85) && (sprite[14]&0x20u))return 0; /* recalled fighter */
    wx=*(short*)(sprite+20);wy=*(short*)(sprite+22);
    if(wx<0 || wy<0 || (DWORD)wx>=tiles_x*32u || (DWORD)wy>=tiles_y*32u)return 0;
    cell_x=wx/(int)scale;cell_y=wy/(int)scale;
    if(!stage5_minimap_ping_project(cell_x-64,cell_y-64,width,height,scale,tiles_x,tiles_y,
            max_x,max_y,&out->camera_x,&out->camera_y))return 0;
    out->pixel_x=SCAPI_State.minimap_left+cell_x;out->pixel_y=SCAPI_State.minimap_top+cell_y;
    if((DWORD)out->pixel_x>1023 || (DWORD)out->pixel_y>1023)return 0;
    /* Mark an own unit as offscreen only when its entire footprint is outside the viewport. */
    extent=(short*)(AT(0x6af898)+type*8u);
    view_w=(int)(tiles_x*32u)-max_x;view_h=(int)(tiles_y*32u)-max_y;
    if(camera_x<0 || camera_y<0 || camera_x>max_x || camera_y>max_y || !readable(extent,8) ||
       extent[0]<0 || extent[1]<0 || extent[2]<0 || extent[3]<0)return 0;
    return wx+extent[2]<camera_x || wy+extent[3]<camera_y ||
           wx-extent[0]>=camera_x+view_w || wy-extent[1]>=camera_y+view_h;
}

/* Report only when this victim has a fresh impact. The interval uses real
   elapsed milliseconds, including unsigned tick wrap, independently per life. */
static void stage5_attack_notice(BYTE *u,const S5AttackLocation *loc) {
    DWORD slot=(DWORD)((u-AT(0x5b2e68))/0x148u),now=real_tick();
    DWORD identity=stage5_entity_observe(u,1),sprite=(DWORD)(uintptr_t)*(BYTE**)(u+12);
    DWORD unique=u[0xa5],packed_pixel,packed_camera;
    S5AttackClock *clock=&stage5_attack_clocks[slot];
    if(clock->sprite==sprite && clock->unique==unique && clock->identity==identity &&
       (DWORD)(now-clock->sent_tick)<2000u)return;
    /* Lifetime stays in the private clock. The sole binary body byte is
       the observed own type, including type 0. Older records had no body. */
    packed_pixel=(DWORD)loc->pixel_x|((DWORD)loc->pixel_y<<10);
    packed_camera=(DWORD)loc->camera_x|((DWORD)loc->camera_y<<16);
    if(stage4_event_append_at(now,S5_EVENT_ATTACK_LOCATION,(int)packed_pixel,(int)packed_camera,
                              0x80000000u,&loc->victim_type,1)==SCAPI_EVENT_OK) {
        clock->identity=identity;clock->unique=unique;clock->sprite=sprite;clock->sent_tick=now;
    }
}
static int stage5_attack_generic(BYTE *u) {
    S5AttackLocation loc;
    if(!stage5_attack_location(u,&loc))return 0;
    stage5_attack_notice(u,&loc);
    return 1;
}
/* 1.05 weapons.dat points these spells to command-card TBL entries.
   The first byte is a hotkey only on a matching category-three label
   with that key highlighted in its caption. Plain and localized names
   without this structure retain their original first byte. */
static const WORD stage5_spell_labels[130]={
    [34]=342,[56]=377,[57]=375,[58]=381,[59]=376,[60]=378,[61]=379,
    [83]=403,[84]=400,[101]=1265,[102]=1248,[106]=1267,[107]=1249
};
static DWORD stage5_weapon_label(DWORD weapon,BYTE *output,DWORD *bytes) {
    BYTE *table,*p;DWORD i,n=0,count,offset;WORD label;
    int hotkey=0;
    if(weapon>=130)return SCAPI_EVENT_E_ARGUMENT;
    label=U16(0x6b1ca0+2u*weapon);table=*(BYTE**)AT(0x68d344);
    if(!readable(table,2))return SCAPI_EVENT_E_ARGUMENT;
    count=*(WORD*)table;
    if(!label || label>count || !readable(table,2u+2u*count))return SCAPI_EVENT_E_ARGUMENT;
    offset=*(WORD*)(table+2u*label);
    if(offset<2u+2u*count || (uintptr_t)table+offset<(uintptr_t)table)return SCAPI_EVENT_E_ARGUMENT;
    p=table+offset;
    /* Keep the existing bound on the raw string, including control bytes.
       Inspect only bytes already validated by the current read. */
    for(i=0;i<=SCAPI_EVENT_TEXT_BYTES;++i) {
        BYTE c;if(!readable(p,i+1u))return SCAPI_EVENT_E_ARGUMENT;c=p[i];
        if(!c){
            if(!n)return SCAPI_EVENT_E_ARGUMENT;
            if(hotkey){--n;memmove(output,output+1,n);}
            *bytes=n;return SCAPI_EVENT_OK;
        }
        if(i==SCAPI_EVENT_TEXT_BYTES)return SCAPI_EVENT_E_OVERSIZE;
        if(c==1 && i>=4 && label==stage5_spell_labels[weapon] && p[1]==3 &&
           p[0]>='a' && p[0]<='z' && p[i-2]==3 && (p[i-1]|32)==p[0])hotkey=1;
        if(c>=32 || c==9 || c==10)output[n++]=c;
    }
    return SCAPI_EVENT_E_OVERSIZE;
}
static void stage5_weapon_impact(DWORD kind,ScapiHookRegisters *r) {
    BYTE *u,*p;BYTE text[SCAPI_EVENT_TEXT_BYTES];DWORD weapon,bytes=0,error,sp;int x,y;
    if(kind==S5_HOOK_WEAPON_DAMAGE || kind==S5_HOOK_WEAPON_MELEE)u=(BYTE*)(uintptr_t)r->edi;
    else if(kind==S5_HOOK_WEAPON_BULLET)u=(BYTE*)(uintptr_t)r->esi;
    else return;
    if(!stage5_weapon_visible(u,&x,&y)) {
        /* Unseen hallucination visuals inflict no damage. The damage path
           also covers shield hits and never reads an unseen weapon/source. */
        if(kind==S5_HOOK_WEAPON_DAMAGE)stage5_attack_generic(u);
        return;
    }
    if(kind==S5_HOOK_WEAPON_DAMAGE) {
        /* 41AB52: four saved registers, second incoming argument. */
        sp=r->saved_esp+4u;
        if(sp<r->saved_esp || sp>0xffffffffu-0x18u) {stage5_weapon_fault(SCAPI_EVENT_E_ARGUMENT);return;}
        p=(BYTE*)(uintptr_t)(sp+0x18u);
        if(!readable(p,1)){stage5_weapon_fault(SCAPI_EVENT_E_ARGUMENT);return;}
        weapon=*p;
    } else weapon=r->ebx&255u;
    error=stage5_weapon_label(weapon,text,&bytes);
    if(error){stage5_weapon_fault(error);return;}
    stage4_event_append(S5_EVENT_WEAPON,x,y,weapon,text,bytes);
}
#endif
