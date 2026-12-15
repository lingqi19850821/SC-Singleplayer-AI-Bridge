/* Isolated fake game data. Exercise the actual callback, pixel gates and
   ring without installing anything or accessing another process. */
#include <stdio.h>
#include <stdlib.h>
#include <windows.h>
static BYTE *test_address(DWORD va);
#define AT(va) test_address(va)
#include "stage5_bridge.c"

#define CHECK(v) do {if(!(v)){fprintf(stderr,"line %d: %s\n",__LINE__,#v);return 1;}} while(0)
static int blocked,occluded;
static DWORD WINAPI test_tick(void){return 1000;}
static int FAST test_mask(int x,int y){return blocked;}
static void *FAST test_hit(int x,int y){return occluded?NULL:AT(0x5b2e68);}
static BYTE *test_address(DWORD va){
    if(va==0x43f2b0)return (BYTE*)test_mask;
    if(va==0x4c10d0)return (BYTE*)test_hit;
    return game+(va-0x400000u);
}
static ScapiHookRegisters regs;
static void victim(DWORD owner,DWORD type,DWORD id){
    BYTE *u=AT(0x5b2e68),*sp=AT(0x580000);
    ScapiSceneTrack *t=&scene_tracks[0];
    S5EntityIdentity *e=&stage5_entities[0];
    memset(u,0,0x148);memset(sp,0,48);
    *(BYTE**)(u+12)=sp;*(DWORD*)(u+8)=256;
    *(WORD*)(u+0x64)=(WORD)type;u[0x4c]=(BYTE)owner;u[0x4d]=3;u[0xa5]=8;
    sp[12]=1;*(WORD*)(sp+8)=330;*(short*)(sp+20)=200;*(short*)(sp+22)=100;
    t->live=t->in_camera=t->screen.active=1;t->screen.since=100;
    t->sprite=e->sprite=(DWORD)sp;t->unique=e->unique=8;t->owner=owner;t->type=type;
    e->identity=id;e->continuous=1;e->owned=(owner==0);regs.edi=(DWORD)u;
}
#define CAPTURE() stage4_event_callback(S5_EVENT_VISIBLE_DEATH,&regs)
#define EXCLUDE(change,reset) do {change;CAPTURE();CHECK(event_stream->write_seq==1);reset;} while(0)
int main(void){
    BYTE *u,*sp;DWORD bytes=scapi_event_required_bytes(8);FILE *out;
    game=calloc(1,0x300000);CHECK(game);real_tick=test_tick;
    u=AT(0x5b2e68);sp=AT(0x580000);
    U8(0x63c548)=1;U32(0x63c568)=1;U32(0x65098c)=1;
    U32(0x6b28dc)=1;I32(0x63b310)=1;
    SCAPI_State.width_tiles=U16(0x4fef3c)=64;SCAPI_State.height_tiles=U16(0x4fef3e)=64;
    SCAPI_State.camera_max_x=I32(0x51bcd0)=1408;SCAPI_State.camera_max_y=I32(0x51bcac)=1704;
    SCAPI_State.ui_thread=GetCurrentThreadId();SCAPI_State.view_wait_ms=200;
    sample_lifecycle();scene_epoch=stage5_entity_epoch=SCAPI_State.epoch;
    event_stream=calloc(1,bytes);CHECK(event_stream);
    CHECK(scapi_event_init(event_stream,bytes,8,scene_epoch)==SCAPI_EVENT_OK);
    SCAPI_State.events_enabled=1;
    victim(1,42,101); /* enemy Overlord */
    EXCLUDE(SCAPI_State.events_enabled=0,SCAPI_State.events_enabled=1);
    EXCLUDE(U32(0x653940)=1,U32(0x653940)=0);
    EXCLUDE(U8(0x50d39d)=1,U8(0x50d39d)=0);
    EXCLUDE(U8(0x6509e0+36)=3,U8(0x6509e0+36)=0);
    EXCLUDE(scene_tracks[0].type=41,scene_tracks[0].type=42);
    EXCLUDE(scene_tracks[0].screen.since=999,scene_tracks[0].screen.since=100);
    EXCLUDE(stage5_entities[0].continuous=0,stage5_entities[0].continuous=1);
    EXCLUDE(u[0xa5]++,u[0xa5]--);
    EXCLUDE(sp[12]=0,sp[12]=1);
    EXCLUDE(sp[14]=0x20,sp[14]=0);
    EXCLUDE(*(DWORD*)(u+0xdc)=0x20,*(DWORD*)(u+0xdc)=0);
    EXCLUDE(*(DWORD*)(u+0xdc)=0x40,*(DWORD*)(u+0xdc)=0);
    EXCLUDE(*(DWORD*)(u+0xdc)=0x300,*(DWORD*)(u+0xdc)=0);
    EXCLUDE(I32(0x51bce4)=16,I32(0x51bce4)=0);
    EXCLUDE(*(short*)(sp+20)=800,*(short*)(sp+20)=200);
    EXCLUDE(blocked=1,blocked=0);
    EXCLUDE(occluded=1,occluded=0);
    EXCLUDE(*(DWORD*)(u+8)=0,*(DWORD*)(u+8)=256);
    EXCLUDE(scene_epoch++,scene_epoch--);
    victim(11,42,101);CAPTURE();CHECK(event_stream->write_seq==1);
    victim(1,42,101);CAPTURE();
    victim(0,41,102);CAPTURE(); /* Drone */
    U32(0x6b0358+131*4)=1;
    victim(0,131,103);CAPTURE();victim(1,131,104);CAPTURE();
    victim(0,35,105);CAPTURE(); /* Larva */
    victim(1,37,106);*(DWORD*)(u+0xdc)=0x300;*(DWORD*)(u+0xe4)=1;CAPTURE();
    CHECK(event_stream->write_seq==7 && !SCAPI_State.events_fault);
    CHECK(stage4_events_stop()==SC_OK);CAPTURE();CHECK(event_stream->write_seq==7);
    out=fopen("slots.bin","wb");CHECK(out);
    CHECK(fwrite(event_stream+1,sizeof(ScapiEventSlot),6,out)==6);CHECK(!fclose(out));
    free(event_stream);free(game);
    return 0;
}
