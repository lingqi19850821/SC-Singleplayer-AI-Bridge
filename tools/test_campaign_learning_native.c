/* Offline game-shaped UI only. Use the real observation, dwell and snapshot
   writers. Never attach to a process or install a bridge. */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
static BYTE *test_address(DWORD va);
#define AT(va) test_address(va)
#define S5_AUTO_SOURCE_BYTES(base) 4096u
#include "../native/stage5_bridge.c"

#define REQUIRE(test) do { if(!(test)){fprintf(stderr,"%d %s\n",__LINE__,#test);return 1;} }while(0)
static BYTE table[4096],root[80],bar[80],portrait[80],icon[12],status[80],card[80];
static void *FAST fixture_name(unsigned kind) {
    return table+(kind==36?2300:kind==41?2320:kind==37?2340:2360);
}
static DWORD FAST fixture_value(void *u){return 0;}
static BYTE *test_address(DWORD va) {
    if(va==0x425390)return (BYTE*)fixture_name;
    if(va==0x43b220)return (BYTE*)fixture_value;
    return game+(va-0x400000u);
}
static void actor(BYTE *u,WORD kind) {
    *(WORD*)(u+0x64)=kind;*(WORD*)(u+0x94)=kind;U16(0x68c9bc)=kind;
    U8(0x6ae418+kind)=U8(0x6ada90+kind)=130;
    U32(0x6abd38+kind*4)=200*256;
    *(DWORD*)(u+8)=150*256;*(DWORD*)(u+0xdc)=1;
    ++SCAPI_State.selection_generation;
}
static int store(const char *path) {
    FILE *out=fopen(path,"wb");int ok;
    if(!out || !stage5_auto_panel || SCAPI_State.auto_panel_fault)return 0;
    ok=fwrite(stage5_auto_panel,1,stage5_auto_panel->bytes,out)==stage5_auto_panel->bytes;
    fclose(out);SCAPI_State.auto_panel_ack=SCAPI_State.auto_panel_sequence;
    return ok;
}
static void fixture_sample(BYTE *u,DWORD now) {
    DWORD values[14];
    panel_detail_stamp(u,values);stage4_attention(u,values,now);
    if(SCAPI_State.details_ready)stage5_auto_capture(u,values,now);
}
int main(void) {
    BYTE *u,*sp;DWORD percent;
    game=calloc(1,0x300000);REQUIRE(game);
    u=AT(0x5b2e68);sp=AT(0x580000);
    *(BYTE**)(u+12)=sp;sp[12]=1;U32(0x65098c)=1;
    *(BYTE**)AT(0x684940)=*(BYTE**)AT(0x68d2f8)=u;
    SCAPI_State.selection_count=1;SCAPI_State.epoch=1;SCAPI_State.details_wait_ms=2000;
    *(BYTE**)AT(0x68ca68)=root;*(BYTE**)AT(0x68ca50)=card;
    *(BYTE**)AT(0x68d344)=table;*(WORD*)table=1000;
    *(WORD*)(table+2*0x33e)=2400;
    strcpy((char*)table+2300,"Egg");strcpy((char*)table+2320,"Drone");
    strcpy((char*)table+2340,"Zergling");strcpy((char*)table+2360,"Cannon");
    strcpy((char*)table+2400,"\006Unpowered");
    *(BYTE**)(root+0x42)=bar;*(BYTE**)bar=portrait;
    *(WORD*)(bar+0x20)=16;*(WORD*)(portrait+0x20)=17;
    *(DWORD*)(bar+0x18)=*(DWORD*)(portrait+0x18)=8;
    *(WORD*)(bar+0x24)=32;*(WORD*)(portrait+0x24)=2;
    *(BYTE**)(portrait+0x26)=icon;*(WORD*)(icon+6)=3;
    actor(u,36);U8(0x68ca6c)=10;
    *(WORD*)(u+0x98)=*(WORD*)(icon+4)=*(WORD*)(icon+8)=41;
    fixture_sample(u,10);fixture_sample(u,2009);REQUIRE(!SCAPI_State.details_ready);
    fixture_sample(u,2010);REQUIRE(store("egg-1.bin"));
    fixture_sample(u,2020);REQUIRE(SCAPI_State.auto_panel_sequence==1);
    *(WORD*)(u+0x98)=37;REQUIRE(!stage5_egg_target(u,&percent));
    actor(u,36);*(WORD*)(icon+4)=*(WORD*)(icon+8)=37;*(WORD*)(bar+0x24)=89;
    fixture_sample(u,2100);fixture_sample(u,4100);REQUIRE(store("egg-2.bin"));
    U8(0x68c9dc)=1;REQUIRE(!stage5_egg_target(u,&percent));U8(0x68c9dc)=0;
    u[0x4c]=1;REQUIRE(!stage5_egg_target(u,&percent));u[0x4c]=0;
    *(DWORD*)(portrait+0x18)=0;REQUIRE(!stage5_egg_target(u,&percent));
    actor(u,35);REQUIRE(!stage5_egg_target(u,&percent));
    actor(u,162);U32(0x6b0358+162*4)=1;
    *(BYTE**)(root+0x42)=status;*(WORD*)(status+0x20)=0xffec;
    *(DWORD*)(status+0x18)=8;*(BYTE**)(status+0x14)=table+2400;
    REQUIRE(stage4_disabled_label(u)==0x33e);
    fixture_sample(u,5000);fixture_sample(u,7000);REQUIRE(store("unpowered.bin"));
    /* Same actor and empty card, only the visible status changes. */
    *(DWORD*)(status+0x18)=0;fixture_sample(u,7010);fixture_sample(u,9009);
    REQUIRE(!SCAPI_State.details_ready && SCAPI_State.auto_panel_sequence==3);
    fixture_sample(u,9010);REQUIRE(store("powered.bin"));
    *(DWORD*)(status+0x18)=8;fixture_sample(u,9020);fixture_sample(u,11020);
    REQUIRE(store("unpowered-again.bin"));
    actor(u,41);*(DWORD*)(u+0xdc)|=0x10;
    REQUIRE(stage4_card_context(u)==0x10000);
    *(DWORD*)(u+0xdc)&=~0x10;REQUIRE(!stage4_card_context(u));
    U8(0x69f48c)=1;REQUIRE(stage4_card_context(u)==0x10000);
    U8(0x69f48c)=0;U16(0x68c9bc)=239;REQUIRE(stage4_card_context(u)==0x10000);
    actor(u,162);*(DWORD*)(status+0x18)=0;
    U8(0x68c9dc)=1;fixture_sample(u,12000);fixture_sample(u,13990);
    U8(0x68c9dc)=0;fixture_sample(u,14000);fixture_sample(u,15999);
    REQUIRE(!SCAPI_State.details_ready && SCAPI_State.auto_panel_sequence==5);
    fixture_sample(u,16000);REQUIRE(SCAPI_State.details_ready);
    /* Conversely a proven transient redraw must not invalidate the dwell. */
    stage5_card_selection=SCAPI_State.selection_generation;
    stage5_card_epoch=SCAPI_State.epoch;stage5_card_menu=162;
    U8(0x68c9dc)=1;fixture_sample(u,16001);REQUIRE(SCAPI_State.details_ready);
    if(stage5_auto_panel)HeapFree(GetProcessHeap(),0,stage5_auto_panel);
    free(game);return 0;
}
