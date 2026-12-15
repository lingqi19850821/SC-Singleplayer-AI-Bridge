#ifndef SCAPI_STAGE5_LARVA_H
#define SCAPI_STAGE5_LARVA_H

/* Independent optional ABI 27 export. The only public fact is a count for
   each dwell-qualified own mother. No child ID, location or timer leaves it. */
typedef struct { DWORD identity,count; } S5Brood;
typedef struct {
    DWORD magic,epoch,serial,operation,count;
    S5Brood rows[1700];
} S5LarvaView;
__declspec(dllexport) S5LarvaView SCAPI_LarvaV1;

static BYTE *stage5_brood_actor(DWORD i,DWORD local,int mother) {
    WORD slot=scene_view_slots[i];
    ScapiSceneTrack *track;
    S5EntityIdentity *entity;
    BYTE *u;
    if(slot>=1700 || scene_view[i].relation!=1 || local>=12 ||
       scene_epoch!=SCAPI_State.epoch || scene_camera_x!=SCAPI_State.camera_x ||
       scene_camera_y!=SCAPI_State.camera_y)return NULL;
    track=&scene_tracks[slot];
    if(!track->live || !track->in_camera || track->owner!=local ||
       (mother?(track->type<131 || track->type>133):track->type!=35))return NULL;
    entity=&stage5_entities[slot];
    if(!entity->owned || !entity->continuous || !entity->identity ||
       entity->identity!=(scene_view[i].flags>>5))return NULL;
    u=AT(0x5b2e68)+slot*0x148u;
    if(!valid_unit(u) || track->unique!=u[0xa5] || u[0x4c]!=local ||
       track->sprite!=(DWORD)(uintptr_t)*(BYTE**)(u+12) ||
       track->type!=*(WORD*)(u+0x64) || ((*(BYTE**)(u+12))[14]&0x20u))return NULL;
    return u;
}

static void stage5_larva_view(void) {
    WORD by_slot[1700];
    S5LarvaView *view=&SCAPI_LarvaV1;
    DWORD i,n=0,local=U32(0x4f30c0);
    uintptr_t pool=(uintptr_t)AT(0x5b2e68);
    view->magic=0;
    view->epoch=SCAPI_State.epoch;
    view->serial=SCAPI_State.serial;
    view->operation=SCAPI_State.operation;
    view->count=0;
    for(i=0;i<scene_count;++i) {
        if(!stage5_brood_actor(i,local,1))continue;
        if(!n)memset(by_slot,0,sizeof(by_slot));
        view->rows[n].identity=scene_view[i].flags>>5;
        view->rows[n].count=0;
        by_slot[scene_view_slots[i]]=(WORD)++n;
    }
    /* Only on an actual view request with a mother present. The own roster
       may extend beyond the camera. A child at its edge still belongs to its
       mother, but the single-selection path below needs its own legal anchor.
       1.05 43D3C0 writes +80 on spawn. 43D430 and 47A7EA check type 35,
       sprite visibility and this exact pointer. No order, queue or assumed
       limit of three: an Egg ceases to match when its type actually changes. */
    for(i=0;n && i<1700;++i) {
        BYTE *u=AT(0x5b2e68)+i*0x148u,*sp;
        uintptr_t mother;
        DWORD row;
        if(u[0x4c]!=local || *(WORD*)(u+0x64)!=35 ||
           (u[0x4d]==0 && u[0x4e]==1) || !(sp=*(BYTE**)(u+12)))continue;
        mother=(uintptr_t)*(BYTE**)(u+0x80);
        if(!mother)continue; /* Orphan. */
        if(mother<pool || mother-pool>=1700u*0x148u || (mother-pool)%0x148u) {
            n=0;break; /* Broken link. Do not assert any zero. */
        }
        row=by_slot[(mother-pool)/0x148u];
        if(!row)continue;
        if(!readable(sp,0x24))view->rows[row-1].count=0xffffffffu;
        else if(!(sp[14]&0x20u) && view->rows[row-1].count!=0xffffffffu)
            ++view->rows[row-1].count;
    }
    for(i=0;i<n;++i)if(view->rows[i].count!=0xffffffffu)
        view->rows[view->count++]=view->rows[i];
    view->magic=0x31564c53u;
}

static DWORD stage5_select_larva(void) {
    DWORD i,n=0,local=U32(0x4f30c0),wanted=(DWORD)SCAPI_State.x;
    int same=SCAPI_State.operation==SC_SAME_LARVA,x,y;
    BYTE *mother=NULL,*choices[1700],*u;
    if(SCAPI_State.add_selection || SCAPI_State.queued_order || SCAPI_State.x2 ||
       SCAPI_State.y2 || SCAPI_State.y<0 ||
       (same?(wanted || SCAPI_State.y):(!wanted || wanted>0x07ffffffu)))return SC_BAD_ARGUMENT;
    if(stage5_entity_fault || local>=12 || !SCAPI_State.view_wait_ms ||
       !SCAPI_State.dynamic_wait_ms)return SC_UNINITIALIZED;
    if(!same) {
        for(i=0;i<scene_count;++i)if((scene_view[i].flags>>5)==wanted) {
            mother=stage5_brood_actor(i,local,1);break;
        }
        if(!mother || !stage4_view_anchor(mother,&x,&y))return SC_NO_SELECTABLE_UNIT;
    }
    for(i=0;i<scene_count;++i) {
        u=stage5_brood_actor(i,local,0);
        if(!u || (*(DWORD*)(u+0xdc)&0x60u) ||
           (!same && *(BYTE**)(u+0x80)!=mother) || !stage4_view_anchor(u,&x,&y))continue;
        if(same) {
            /* Use the same 1.05 rectangle query and 4C1AD0 owner/type filter
               as a double-click, even for a surviving unparented larva. */
            DWORD result=rectangle_selection(x,y,0,0,1);
            return result==SC_NO_SELECTABLE_UNIT?SC_QUEUE_UNCONFIRMED:result;
        }
        choices[n++]=u;
    }
    if(!n)return SC_NO_SELECTABLE_UNIT;
    {
        void *one[1];
        /* Independent caller entropy. Never advance the game's RNG. */
        one[0]=choices[(DWORD)SCAPI_State.y%n];
        return apply_selection(1,one,1)==SC_OK?SC_OK:SC_QUEUE_UNCONFIRMED;
    }
}
#endif
