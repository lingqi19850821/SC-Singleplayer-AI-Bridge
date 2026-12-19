/* Isolated x86 scene, event ring and visibility samples. No game or hooks. */
#include <stdio.h>
#include <stdlib.h>
#include <windows.h>
static BYTE *fixture_address(DWORD va);
#define AT(va) fixture_address(va)
#include "stage5_bridge.c"

#define CHECK(v) do {if(!(v)){fprintf(stderr,"line %d: %s\n",__LINE__,#v);exit(1);}} while(0)
static DWORD tick,tiles[64*64];
static BYTE *actor,*sprite;
static DWORD WINAPI fixture_tick(void){return tick;}
static int FAST fixture_mask(int x,int y){return 0;}
static void *FAST fixture_hit(int x,int y){return actor;}
static DWORD FAST fixture_armor(void *unit){return 0;}
static void *FAST fixture_name(unsigned type){return NULL;}
static BYTE *fixture_address(DWORD va){
    if(va==0x43f2b0)return (BYTE*)fixture_mask;
    if(va==0x4c10d0)return (BYTE*)fixture_hit;
    if(va==0x43b220)return (BYTE*)fixture_armor;
    if(va==0x425390)return (BYTE*)fixture_name;
    return game+(va-0x400000u);
}
static void step(DWORD delta){
    tick+=delta;stage4_view_sample();
}
static void camera(int x){
    SCAPI_State.camera_x=I32(0x51bce4)=x;
}
static void fog(DWORD value){
    int i;for(i=0;i<64*64;++i)tiles[i]=value;
}
static void death(void){
    ScapiHookRegisters regs={0};
    regs.edi=(DWORD)actor;
    stage4_event_callback(S5_EVENT_VISIBLE_DEATH,&regs);
}
static DWORD view_id(void){
    CHECK(scene_count==1 && (scene_view[0].flags>>5));
    return scene_view[0].flags>>5;
}
static DWORD reenter(void){
    step(0);CHECK(!scene_count);step(499);CHECK(!scene_count);step(1);
    return view_id();
}
static ScapiEventRecord *last(DWORD expected){
    ScapiEventSlot *slots=(ScapiEventSlot*)(event_stream+1);
    CHECK(event_stream->write_seq>=2 && !SCAPI_State.events_fault);
    CHECK(slots[event_stream->write_seq-2].record.type==expected);
    return &slots[event_stream->write_seq-2].record;
}
static DWORD contact_id(void){
    ScapiEventRecord *r=last(S4_EVENT_CONTACT);
    DWORD value;CHECK(r->text_bytes==4);
    memcpy(&value,r->text,4);return value;
}
static void save(const char *name,const void *rows,DWORD bytes){
    FILE *file=fopen(name,"wb");CHECK(file);
    CHECK(fwrite(rows,1,bytes,file)==bytes);CHECK(!fclose(file));
}
static void mobile(void){
    DWORD first,second,episode,seq;
    first=reenter();CHECK(first && stage4_view()==SC_OK);
    save("view.bin",view_items,sizeof(*view_items));
    camera(1024);step(1);CHECK(!scene_count);
    step(4999);CHECK(event_stream->write_seq==2);
    step(1);CHECK(contact_id()==first);episode=last(S4_EVENT_CONTACT)->color;
    step(30000);CHECK(!scene_count && event_stream->write_seq==3);
    fog(1);step(1);CHECK(last(S4_EVENT_STALE)->color==episode);
    seq=event_stream->write_seq;
    *(short*)(sprite+20)=384;
    death();step(4000);CHECK(!scene_count && event_stream->write_seq==seq);
    fog(0);step(5999); /* 9999 ms absent, no contact yet */
    step(4999);CHECK(event_stream->write_seq==seq);
    step(1);CHECK(contact_id()==first && last(S4_EVENT_CONTACT)->color!=episode);
    camera(0);CHECK(reenter()==first);
    /* The sprite and hit test are stale before the next scene sample. */
    seq=event_stream->write_seq;fog(0x101);death();step(1);
    CHECK(!scene_count && event_stream->write_seq==seq);
    fog(0);step(10000);CHECK(!scene_count);
    step(500);second=view_id();CHECK(first!=second);
    death();CHECK(last(S5_EVENT_VISIBLE_DEATH)->color==second);
    step(1);CHECK(view_id()!=second); /* no reuse after witnessed death */
    save("slots.bin",event_stream+1,(event_stream->write_seq-1)*sizeof(ScapiEventSlot));
    puts("PASS: screen, minimap, immediate stale, 9999/10000 ms, hidden and visible death");
}
static void building_and_ownership(void){
    DWORD id,seq,episode;
    *(WORD*)(actor+0x64)=106;U32(0x6b0358+106*4)=1;actor[0xa5]++;
    camera(1024);step(1);seq=event_stream->write_seq;step(4999);
    CHECK(event_stream->write_seq==seq);
    step(1);id=contact_id();CHECK(id);
    episode=last(S4_EVENT_CONTACT)->color;sprite[12]=0;step(1);
    CHECK(last(S4_EVENT_STALE)->color==episode);
    seq=event_stream->write_seq;camera(0);*(DWORD*)(actor+0xdc)=4;
    *(short*)(sprite+20)=100;step(60000);death();
    CHECK(!scene_count && event_stream->write_seq==seq);
    sprite[12]=1;CHECK(reenter()==id);
    *(DWORD*)(actor+0xdc)=0;step(1);CHECK(view_id()==id);
    sprite[12]=0;step(1);actor[0xa5]++;step(20000);
    sprite[12]=1;CHECK(reenter()!=id);id=view_id();
    memcpy(sprite+64,sprite,48);sprite+=64;*(BYTE**)(actor+12)=sprite;
    CHECK(reenter()!=id);id=view_id();
    actor[0x4c]=2;CHECK(reenter()!=id);id=view_id();
    camera(1024);step(1);step(5000);CHECK(contact_id()==id);
    U8(0x50d39e)=1;step(1);last(S4_EVENT_STALE);
    step(5000);CHECK(last(S5_EVENT_ALLIED_CONTACT)->text_bytes==0);
    episode=last(S5_EVENT_ALLIED_CONTACT)->color;
    camera(0);CHECK(reenter()!=id && scene_view[0].relation==2);
    CHECK(last(S4_EVENT_STALE)->color==episode);
    id=view_id();camera(1024);step(1);camera(0);CHECK(reenter()==id);
    camera(1024);step(1);actor[0x4c]=11;step(1);step(5000);
    CHECK(last(S5_EVENT_NEUTRAL_CONTACT)->text_bytes==0);
    actor[0x4c]=0;step(1);last(S4_EVENT_STALE);
    id=stage5_entity_observe(actor,1);CHECK(id);
    step(40000);CHECK(stage5_entity_observe(actor,1)==id);
    CHECK(stage4_events_stop()==SC_OK);
    puts("PASS: map-first lifted Terran building, reuse, allied and neutral contacts, own roster");
}
static void building_screen_roundtrips(void){
    /* A lifetime in the legal view is separate from the minimap contact. */
    BYTE owners[4]={0,2,1,11};
    U8(0x50d39e)=1;
    ScapiViewItem samples[4][4];
    DWORD i,first,second,third,replacement;
    for(i=0;i<4;i++){
        actor[0x4c]=owners[i];actor[0xa5]++;
        *(WORD*)(actor+0x64)=106;U32(0x6b0358+106*4)=1;
        *(short*)(sprite+20)=200;
        camera(0);first=reenter();samples[i][0]=scene_view[0];
        CHECK(scene_view[0].relation==i+1);
        camera(1024);step(1);step(60000);CHECK(!scene_count);
        camera(0);second=reenter();samples[i][1]=scene_view[0];
        camera(1024);sprite[12]=0;step(1);step(20000);CHECK(!scene_count);
        *(DWORD*)(actor+0xdc)=4;*(short*)(sprite+20)=232;
        camera(0);sprite[12]=1;third=reenter();samples[i][2]=scene_view[0];
        *(DWORD*)(actor+0xdc)=0;step(1);CHECK(view_id()==third);
        /* Same slot, player, type, sprite and site. New native generation. */
        actor[0xa5]++;replacement=reenter();samples[i][3]=scene_view[0];
        printf("building relation=%lu original=%lu pan=%lu fog_lift=%lu rebuilt=%lu\n",
               i+1,first,second,third,replacement);
        CHECK(replacement!=third);
    }
    save("buildings.bin",samples,sizeof(samples));
    /* The extra retention must not apply to mobile allied/neutral actors. */
    for(i=1;i<=3;i+=2){
        actor[0x4c]=owners[i];actor[0xa5]++;*(WORD*)(actor+0x64)=37;
        first=reenter();camera(1024);step(1);camera(0);CHECK(reenter()!=first);
    }
    U8(0x50d39e)=0;actor[0x4c]=1;
    camera(1024);step(1);
}
static void boundaries(void){
    DWORD id,i;
    actor[0x4c]=1;*(WORD*)(actor+0x64)=37;
    camera(0);id=reenter();camera(1024);step(1);step(30000);
    camera(0);CHECK(reenter()==id); /* no active contact stream */
    camera(1024);fog(1);tiles[3*64+2]=0;
    *(short*)AT(0x6af898+37*8)=16; /* only the left edge remains visible */
    step(1);step(20000);fog(0);camera(0);CHECK(reenter()==id);
    camera(1024);SCAPI_State.tile_pointer=1;step(1);step(10000);
    CHECK(!stage5_entities[0].identity);
    SCAPI_State.tile_pointer=(DWORD)tiles;camera(0);CHECK(reenter()!=id);
    id=view_id();
    for(i=0;i<256;++i) {
        actor[0xa5]++;step(1);step(500);CHECK(view_id()!=id);
    }
    id=view_id();
    puts("PASS: partial vision, unavailable minimap, witnessed native incarnation wrap");
    tick=0xfffffff0u;*(DWORD*)(actor+0xdc)=0x300;step(0);
    CHECK(!scene_count);step(9999);*(DWORD*)(actor+0xe4)=1;
    CHECK(reenter()==id); /* clock wrap, reacquire before screen dwell */
    *(DWORD*)(actor+0xe4)=0;step(1);CHECK(!scene_count);
    step(10000);CHECK(!stage5_entities[0].identity);
    *(DWORD*)(actor+0xdc)=0;CHECK(reenter()!=id);id=view_id();
    *(DWORD*)(actor+0xdc)=0x40;step(1);step(10000);CHECK(!scene_count);
    *(DWORD*)(actor+0xdc)=0;CHECK(reenter()!=id);
    id=view_id();U32(0x653940)=1;sample_lifecycle();step(1);
    CHECK(!scene_count && SCAPI_State.pause);
    U32(0x653940)=0;sample_lifecycle();CHECK(reenter()==id);
    /* Epoch reset discards history even with an unchanged actor pointer. */
    sprite[12]=0;SCAPI_State.epoch++;step(1);
    CHECK(stage5_entity_epoch==SCAPI_State.epoch && !stage5_entities[0].identity);
    sprite[12]=1;CHECK(reenter()==1);
    /* Exercise every slot without publishing any extra events. */
    camera(1024);
    for(i=1;i<1700;++i)memcpy(actor+i*0x148,actor,0x148);
    step(1);step(15000);
    CHECK(!scene_count && stage5_entity_serial==1);
    for(i=1;i<1700;++i)CHECK(stage5_entities[i].seen && !stage5_entities[i].identity);
    memset(actor+0x148,0,1699*0x148);
    stage5_entity_serial=0x07fffffeu;actor[0xa5]++;camera(0);
    CHECK(reenter()==0x07ffffffu);
    actor[0xa5]++;step(1);step(500);
    CHECK(stage5_entity_fault && stage4_view()==SC_INCOMPATIBLE_STATE);
    puts("PASS: detection, loaded, tick wrap, pause, epoch, all slots and serial exhaustion");
}
int main(void){
    DWORD bytes=scapi_event_required_bytes(64);
    game=calloc(1,0x300000);CHECK(game);real_tick=fixture_tick;
    actor=AT(0x5b2e68);sprite=AT(0x580000);
    *(BYTE**)(actor+12)=sprite;*(DWORD*)(actor+8)=256;
    *(WORD*)(actor+0x64)=37;actor[0x4c]=1;actor[0x4d]=3;actor[0xa5]=8;
    sprite[12]=1;*(WORD*)(sprite+8)=330;*(short*)(sprite+20)=200;*(short*)(sprite+22)=100;
    U8(0x63c548)=1;U32(0x63c568)=(DWORD)tiles;U32(0x65098c)=1;
    U32(0x6b28dc)=1;I32(0x63b310)=1;
    SCAPI_State.width_tiles=U16(0x4fef3c)=64;SCAPI_State.height_tiles=U16(0x4fef3e)=64;
    SCAPI_State.camera_max_x=I32(0x51bcd0)=1408;SCAPI_State.camera_max_y=I32(0x51bcac)=1704;
    SCAPI_State.minimap_scale=16;SCAPI_State.minimap_width=SCAPI_State.minimap_height=128;
    SCAPI_State.ui_thread=GetCurrentThreadId();SCAPI_State.view_wait_ms=500;
    SCAPI_State.dynamic_wait_ms=2000;SCAPI_State.contact_wait_ms=5000;
    sample_lifecycle();CHECK(SCAPI_State.epoch==1);
    event_stream=calloc(1,bytes);CHECK(event_stream);
    CHECK(scapi_event_init(event_stream,bytes,64,SCAPI_State.epoch)==SCAPI_EVENT_OK);
    SCAPI_State.events_enabled=1;
    mobile();building_screen_roundtrips();building_and_ownership();boundaries();
    free(event_stream);free(game);return 0;
}
