/* Offline fixture. Exercise the normal location gate, clocks and ring
   against an in-memory image with two actors and one building in one cell. */
#include <stdio.h>
#include <stdlib.h>
#include <windows.h>
#include "stage5_bridge.c"

#define CHECK(v) do {if(!(v)){fprintf(stderr,"line %d: %s\n",__LINE__,#v);return 1;}} while(0)
static DWORD now;
static DWORD WINAPI test_tick(void){return now;}
static BYTE *victim(int slot,WORD type){
    BYTE *u=AT(0x5b2e68)+slot*0x148,*sprite=AT(0x580000)+slot*48;
    *(BYTE**)(u+12)=sprite;
    *(WORD*)(u+0x64)=type;u[0x4d]=3;u[0xa5]=8;
    *(short*)(sprite+20)=960+slot;*(short*)(sprite+22)=800;
    return u;
}
int main(void){
    BYTE *first,*second,*building;FILE *out;
    DWORD bytes=scapi_event_required_bytes(16);
    game=calloc(1,0x300000);CHECK(game);real_tick=test_tick;
    SCAPI_State.epoch=1;SCAPI_State.width_tiles=U16(0x4fef3c)=64;
    SCAPI_State.height_tiles=U16(0x4fef3e)=64;
    I32(0x51bcd0)=1408;I32(0x51bcac)=1704;
    SCAPI_State.minimap_width=SCAPI_State.minimap_height=128;
    SCAPI_State.minimap_scale=16;SCAPI_State.minimap_top=300;SCAPI_State.minimap_left=10;
    event_stream=calloc(1,bytes);CHECK(event_stream);
    CHECK(scapi_event_init(event_stream,bytes,16,1)==SCAPI_EVENT_OK);
    first=victim(0,0);second=victim(1,0);building=victim(2,106);
    U32(0x6b0358+106*4)=1;
    now=100;
    first[0x4c]=1;CHECK(!stage5_attack_generic(first));first[0x4c]=0;
    I32(0x51bce4)=640;I32(0x51bce0)=640;
    CHECK(!stage5_attack_generic(first));
    I32(0x51bce4)=0;I32(0x51bce0)=0;
    CHECK(stage5_attack_generic(first));CHECK(stage5_attack_generic(second));
    now=150;CHECK(stage5_attack_generic(building));CHECK(event_stream->write_seq==4);
    now=2099;CHECK(stage5_attack_generic(first));CHECK(event_stream->write_seq==4);
    now=2100;CHECK(stage5_attack_generic(first));CHECK(stage5_attack_generic(building));
    CHECK(event_stream->write_seq==5);
    now=2150;CHECK(stage5_attack_generic(building));CHECK(event_stream->write_seq==6);
    /* A new lifetime in the same slot should be reported immediately. */
    first[0xa5]++;CHECK(stage5_attack_generic(first));CHECK(event_stream->write_seq==7);
    now=0xffffff00u;CHECK(stage5_attack_generic(second));
    now=1743;CHECK(stage5_attack_generic(second));CHECK(event_stream->write_seq==8);
    now=1744;CHECK(stage5_attack_generic(second));CHECK(event_stream->write_seq==9);
    CHECK(!SCAPI_State.events_fault);
    out=fopen("slots.bin","wb");CHECK(out);
    CHECK(fwrite(event_stream+1,sizeof(ScapiEventSlot),8,out)==8);CHECK(!fclose(out));
    free(event_stream);free(game);
    return 0;
}
