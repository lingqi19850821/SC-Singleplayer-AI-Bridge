/* Compile the real dispatcher, GUI selection and card code against an
   isolated pool and fake engine functions. Never start or attach the bridge. */
#include <windows.h>
#include <stdio.h>
static BYTE *fixture_address(DWORD);
#define AT(a) fixture_address(a)
#include "stage5_bridge.c"
#define CHECK(test) do { if(!(test)) { printf("line %d: %s\n",__LINE__,#test);return 1; } } while(0)
#define UNIT(n) (AT(0x5b2e68)+(n)*0x148u)
#define TYPE(p) (*(WORD*)((BYTE*)(p)+0x64))
#define PARENT(p) (*(BYTE**)((BYTE*)(p)+0x80))
#define GUI ((BYTE**)AT(0x684940))
#define PRIMARY (*(BYTE**)AT(0x68d2f8))
static BYTE arena[0x300000],sprites[32][48],root[80],node[80],record[24],labels[40];
static void *hits[33];
static int applied,filtered,released,button_calls,ignore_apply;
enum { IMMEDIATE, DEFERRED, NO_REFRESH, WRONG_PRIMARY, MIXED_BROOD, MIXED_TYPE, EMPTY, UNCHANGED };
static int button_mode,morph_calls;
static int FAST mask_pixel(int x,int y) { return 0; }
static void *FAST hit_test(int x,int y) {
    DWORD i;
    for(i=0;i<scene_count;++i)
        if(x==20*(int)i+8 && y==12 && !(sprites[i][14]&0x20))return UNIT(i);
    return NULL;
}
static void **FAST query_rect(const short *r) {
    int i,n=0;
    for(i=0;i<(int)scene_count;++i) {
        int x=*(short*)(sprites[i]+20);
        if(x>=r[0] && x<=r[2] && !(sprites[i][14]&0x20))hits[n++]=UNIT(i);
    }
    hits[n]=NULL;
    return hits;
}
static void FAST pop_query(void **p) { if(p==hits)++released; }
static int FAST filter(void **in,void **out,void *preferred) {
    int n=0;
    ++filtered;
    if(!preferred)return 0;
    out[n++]=preferred;
    for(;*in && n<12;++in)if(*in!=preferred && TYPE(*in)==TYPE(preferred) &&
        ((BYTE*)*in)[0x4c]==((BYTE*)preferred)[0x4c])out[n++]=*in;
    return n;
}
static void FAST select_list(int n,void **list,int replace,int notify) {
    int i;
    if(!replace || !notify || ignore_apply)return;
    ++applied;
    for(i=0;i<12;++i)GUI[i]=i<n?list[i]:NULL;
    PRIMARY=GUI[0];
    SCAPI_State.selection_count=n;
    ++SCAPI_State.selection_generation;
}
static void FAST button(unsigned arg,unsigned queued) {
    DWORD i,n=0;
    void *list[12];
    ++button_calls;
    for(i=0;i<scene_count && n<12;++i)if(TYPE(UNIT(i))==35 && PARENT(UNIT(i))==PRIMARY &&
        !(sprites[i][14]&0x20))list[n++]=UNIT(i);
    if(!n || button_mode==UNCHANGED)return;
    if(button_mode==IMMEDIATE) { select_list(n,list,1,1);return; }
    /* As in 1.05: the selection changes now. The HUD primary changes on
       the UI pass, after the bridge has sampled the new selection. */
    for(i=0;i<12;++i)GUI[i]=i<n?list[i]:NULL;
    U8(0x68d2fc)=button_mode!=NO_REFRESH;
    U8(0x68c9dc)=1;
    if(button_mode==WRONG_PRIMARY)PRIMARY=UNIT(1);
    if(button_mode==MIXED_BROOD)GUI[1]=UNIT(5);
    if(button_mode==MIXED_TYPE)GUI[1]=UNIT(2);
    if(button_mode==EMPTY)memset(GUI,0,12*sizeof(*GUI));
}
static void FAST morph(unsigned arg,unsigned queued) {
    ++morph_calls;
    U32(0x650ce0)+=3;
}
static void FAST sync_selected(unsigned n,void **list) {}
static unsigned FAST encode(void *u) { return 1; }
static void FAST queue_bytes(const void *p,unsigned n) { U32(0x650ce0)+=n; }
static BYTE *fixture_address(DWORD a) {
    switch(a) {
        case 0x43f2b0:return (BYTE*)mask_pixel;
        case 0x4c10d0:return (BYTE*)hit_test;
        case 0x41e010:return (BYTE*)query_rect;
        case 0x41dd50:return (BYTE*)pop_query;
        case 0x4c1ad0:return (BYTE*)filter;
        case 0x49d8d0:return (BYTE*)select_list;
        case 0x47a770:return (BYTE*)button;
        case 0x47adf0:return (BYTE*)morph;
        case 0x470420:return (BYTE*)sync_selected;
        case 0x424b80:return (BYTE*)encode;
        case 0x4740f0:return (BYTE*)queue_bytes;
        default:return arena+(a-0x400000);
    }
}
static BYTE *actor(DWORD i,WORD type,BYTE *mother) {
    BYTE *u=UNIT(i),*sp=sprites[i];
    ScapiSceneTrack *t=&scene_tracks[i];
    TYPE(u)=type;PARENT(u)=mother;
    *(BYTE**)(u+12)=sp;u[0x4c]=1;u[0xa5]=i+1;u[0x4d]=3;
    *(DWORD*)(u+0xdc)=1;
    *(short*)(sp+20)=20*i+8;*(short*)(sp+22)=12;sp[12]=1;
    t->live=t->in_camera=1;t->unique=i+1;t->owner=1;t->type=type;
    t->sprite=(DWORD)(uintptr_t)sp;
    scene_view_slots[i]=i;scene_view[i].relation=1;
    scene_view[i].flags=stage5_entity_observe(u,1)<<5;
    if(scene_count<=i)scene_count=i+1;
    return u;
}
static DWORD request(DWORD op,int x,int y) {
    SCAPI_State.operation=op;SCAPI_State.x=x;SCAPI_State.y=y;
    SCAPI_State.expected_selection=SCAPI_State.selection_generation;
    return run_request();
}
static DWORD brood(DWORD id) {
    DWORD i;
    SCAPI_State.operation=SC_OBSERVE_VIEW;stage5_larva_view();
    for(i=0;i<SCAPI_LarvaV1.count;++i)
        if(SCAPI_LarvaV1.rows[i].identity==id)return SCAPI_LarvaV1.rows[i].count;
    return 0xffffffffu;
}
static int card(DWORD handler) {
    /* One live card row in the format consumed by stage5_collect_card. */
    *(BYTE**)AT(0x68ca50)=root;*(BYTE**)AT(0x68d344)=labels;
    *(BYTE**)(root+0x42)=node;*(DWORD*)(node+0x18)=8;
    *(WORD*)(node+0x20)=1;*(BYTE**)(node+0x26)=record;
    *(DWORD*)(record+8)=handler;*(WORD*)(record+16)=1;
    *(WORD*)labels=1;*(WORD*)(labels+2)=4;
    stage5_sample();
    return request(SC_COMMAND_CARD,0,0)==SC_OK && SCAPI_State.command_count==1 &&
        stage5_buttons[0].enabled && stage5_buttons[0].handler==handler;
}
static int check_button_refresh(void) {
    DWORD selection,command,i,result;
    static const int modes[]={NO_REFRESH,WRONG_PRIMARY,MIXED_BROOD,MIXED_TYPE,EMPTY,UNCHANGED};
    real_tick=GetTickCount;
    U8(0x63c548)=previous_active=1;
    U32(0x63c568)=previous_pointer=1;
    U16(0x4fef3c)=20;U16(0x4fef3e)=12;
    button_mode=DEFERRED;
    CHECK(request(SC_SELECT_POINT,8,12)==SC_OK && PRIMARY==UNIT(0));
    sample();
    /* Sampling resets the view cache used by the synthetic engine. */
    scene_count=6;
    CHECK(card(0x47a770));
    selection=SCAPI_State.selection_generation;
    command=SCAPI_State.expected_command_generation=SCAPI_State.command_generation;
    SCAPI_State.command_slot=1;
    result=request(SC_COMMAND_BUTTON,0,0);
    printf("Select Larva result=%lu (ok=%d, queue_unconfirmed=%d), calls=%d, pending=%u, primary_is_mother=%d\n",
           (unsigned long)result,SC_OK,SC_QUEUE_UNCONFIRMED,button_calls,(unsigned)U8(0x68d2fc),PRIMARY==UNIT(0));
    CHECK(result==SC_OK && button_calls==2);
    CHECK(PRIMARY==UNIT(0) && GUI[0]==UNIT(3) && GUI[1]==UNIT(4) && !GUI[2]);
    sample();
    scene_count=6;
    CHECK(SCAPI_State.selection_count==2 && SCAPI_State.selection_generation!=selection);
    CHECK(!SCAPI_State.command_count && SCAPI_State.command_generation!=command);
    CHECK(run_request()==SC_STALE_SELECTION);
    CHECK(request(SC_COMMAND_BUTTON,0,0)==SC_STALE_COMMAND);
    U8(0x68c9dc)=0;
    CHECK(!card(0x47a770) && !SCAPI_State.command_count);
    PRIMARY=GUI[0];U8(0x68d2fc)=0;
    CHECK(card(0x47adf0));
    SCAPI_State.expected_command_generation=SCAPI_State.command_generation;
    CHECK(request(SC_COMMAND_BUTTON,0,0)==SC_OK && morph_calls==1 && button_calls==2);
    for(i=0;i<sizeof(modes)/sizeof(modes[0]);++i) {
        button_mode=modes[i];
        U8(0x68d2fc)=U8(0x68c9dc)=0;
        CHECK(request(SC_SELECT_POINT,8,12)==SC_OK && PRIMARY==UNIT(0));
        CHECK(card(0x47a770));
        SCAPI_State.expected_command_generation=SCAPI_State.command_generation;
        CHECK(request(SC_COMMAND_BUTTON,0,0)==
              (button_mode==UNCHANGED?SC_NOT_APPLIED:SC_QUEUE_UNCONFIRMED));
        CHECK(button_calls==(int)i+3 && morph_calls==1);
    }
    puts("PASS: deferred two-larva selection, expired tickets, fresh morph once, invalid selections rejected");
    return 0;
}
int main(void) {
    DWORD i,before;
    BYTE *a,*b,*h,*one,*two,*other;
    game=(BYTE*)0x400000;
    SCAPI_State.hook_installed=SCAPI_State.enable_actions=SCAPI_State.active=1;
    SCAPI_State.tile_pointer=1;SCAPI_State.epoch=SCAPI_State.expected_epoch=scene_epoch=7;
    SCAPI_State.width_tiles=20;SCAPI_State.height_tiles=12;
    SCAPI_State.view_wait_ms=SCAPI_State.dynamic_wait_ms=500;
    U32(0x4f30c0)=U32(0x65098c)=U32(0x51bcdc)=U32(0x51bc78)=1;
    U32(0x6b28dc)=U32(0x63b310)=1;U32(0x650b88)=4096;
    CHECK(sizeof(SCAPI_LarvaV1)==13620 && is_player_action(SC_SELECT_LARVA) &&
          is_player_action(SC_SAME_LARVA) && !is_player_action(SC_OBSERVE_VIEW));
    a=actor(0,131,NULL);b=actor(1,132,NULL);h=actor(2,133,NULL);
    CHECK(brood(1)==0 && brood(2)==0 && brood(3)==0);
    one=actor(3,35,a);two=actor(4,35,a);other=actor(5,35,b);
    CHECK(brood(1)==2 && brood(2)==1 && brood(3)==0);
    one[0x4d]=42; /* Morph requested. Still a larva. */
    CHECK(brood(1)==2);
    TYPE(one)=36;
    CHECK(brood(1)==1 && request(SC_SELECT_LARVA,1,0)==SC_OK && GUI[0]==two);
    TYPE(one)=35;
    *(DWORD*)(a+0xdc)=2;*(WORD*)(a+0x98)=132;
    *(DWORD*)(b+0xdc)=2;*(WORD*)(b+0x98)=133;
    CHECK(brood(1)==2 && brood(2)==1);
    CHECK(request(SC_SELECT_LARVA,1,0)==SC_OK && GUI[0]==one && !GUI[1]);
    CHECK(request(SC_SELECT_LARVA,1,1)==SC_OK && GUI[0]==two && !GUI[1]);
    CHECK(request(SC_SELECT_LARVA,2,0)==SC_OK && GUI[0]==other);
    CHECK(card(0x47adf0));
    before=applied;
    CHECK(request(SC_SELECT_LARVA,3,0)==SC_NO_SELECTABLE_UNIT && GUI[0]==other);
    scene_tracks[0].in_camera=0;
    CHECK(brood(1)==0xffffffffu && request(SC_SELECT_LARVA,1,0)==SC_NO_SELECTABLE_UNIT);
    scene_tracks[0].in_camera=1;
    scene_tracks[5].in_camera=0;
    CHECK(brood(2)==1 && request(SC_SELECT_LARVA,2,0)==SC_NO_SELECTABLE_UNIT);
    scene_tracks[5].in_camera=1;
    sprites[5][14]=0x20;
    CHECK(!brood(2) && request(SC_SELECT_LARVA,2,0)==SC_NO_SELECTABLE_UNIT);
    sprites[5][14]=0;
    b[0xa5]++;
    CHECK(request(SC_SELECT_LARVA,2,0)==SC_NO_SELECTABLE_UNIT);
    b[0xa5]--;b[0x4c]=2;
    CHECK(request(SC_SELECT_LARVA,2,0)==SC_NO_SELECTABLE_UNIT && brood(2)==0xffffffffu);
    b[0x4c]=1;
    SCAPI_State.camera_x=1;
    CHECK(request(SC_SELECT_LARVA,2,0)==SC_NO_SELECTABLE_UNIT);
    SCAPI_State.camera_x=0;SCAPI_State.pause=1;
    CHECK(request(SC_SELECT_LARVA,1,0)==SC_PAUSED);
    SCAPI_State.pause=0;U8(0x6b0cf8)=1;
    CHECK(request(SC_SAME_LARVA,0,0)==SC_SCRIPT_CONTROLLED);
    U8(0x6b0cf8)=0;SCAPI_State.enable_actions=0;
    CHECK(request(SC_SAME_LARVA,0,0)==SC_DISABLED);
    SCAPI_State.enable_actions=1;SCAPI_State.expected_epoch++;
    CHECK(request(SC_SELECT_LARVA,1,0)==SC_STALE_EPOCH);
    SCAPI_State.expected_epoch--;SCAPI_State.auto_panel_sequence=1;
    CHECK(request(SC_SELECT_LARVA,1,0)==SC_OBSERVATION_PENDING);
    SCAPI_State.auto_panel_ack=1;
    CHECK(request(SC_SELECT_LARVA,0,0)==SC_BAD_ARGUMENT && applied==before);
    ignore_apply=1;
    CHECK(request(SC_SELECT_LARVA,1,0)==SC_QUEUE_UNCONFIRMED);
    ignore_apply=0;
    actor(6,35,a);
    CHECK(brood(1)==3 && request(SC_SELECT_POINT,8,12)==SC_OK && GUI[0]==a);
    CHECK(card(0x47a770));
    SCAPI_State.command_slot=1;
    SCAPI_State.expected_command_generation=SCAPI_State.command_generation;
    CHECK(request(SC_COMMAND_BUTTON,0,0)==SC_OK && button_calls==1);
    CHECK(GUI[0]==one && GUI[1]==two && GUI[2]==UNIT(6) && !GUI[3]);
    CHECK(card(0x47adf0));
    CHECK(request(SC_SAME_LARVA,0,0)==SC_OK && GUI[0]==one && GUI[2]==other && !GUI[4]);
    PARENT(one)=NULL;
    CHECK(brood(1)==2 && request(SC_SAME_LARVA,0,0)==SC_OK && GUI[0]==one);
    for(i=7;i<23;++i)actor(i,35,h);
    UNIT(7)[0x4c]=2;
    *(short*)(sprites[8]+20)=680;
    CHECK(request(SC_SAME_LARVA,0,0)==SC_OK && filtered==3 && released==3);
    CHECK(GUI[11] && card(0x47adf0));
    for(i=0;i<12;++i)CHECK(TYPE(GUI[i])==35 && GUI[i]!=UNIT(7) && GUI[i]!=UNIT(8));
    PARENT(two)=a+3;
    CHECK(brood(1)==0xffffffffu);
    PARENT(one)=PARENT(two)=a;
    scene_count=6;
    CHECK(check_button_refresh()==0);
    puts("PASS: real request dispatcher, counts, button, group, single, HUD and safety gates (synthetic engine)");
    return 0;
}
