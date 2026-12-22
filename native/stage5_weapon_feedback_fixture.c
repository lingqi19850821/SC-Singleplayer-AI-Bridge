/* Synthetic 1.05 memory. Run the bridge's own-victim gate, caption reader
   and native event writer without a game process or installed hooks. */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
static BYTE *fixture_address(DWORD va);
#define AT(va) fixture_address(va)
#include "stage5_bridge.c"

#define CHECK(v) do {if(!(v)){fprintf(stderr,"line %d: %s\n",__LINE__,#v);return 1;}} while(0)
static BYTE memory[0x2c0000],labels[4096];
static BYTE *visible;
static DWORD WINAPI test_tick(void){return 246;}
static int FAST test_ui(int x,int y){return 0;}
static void *FAST test_hit(int x,int y){return visible;}
static BYTE *fixture_address(DWORD va){
    if(va==0x43f2b0)return (BYTE*)test_ui;
    if(va==0x4c10d0)return (BYTE*)test_hit;
    return memory+(va-0x400000u);
}

static void set_label(DWORD weapon,WORD label,const char *name){
    *(BYTE**)AT(0x68d344)=labels;
    *(WORD*)labels=1539;
    U16(0x6b1ca0+2*weapon)=label;
    *(WORD*)(labels+2*label)=3200;
    strcpy((char*)labels+3200,name);
}

static int check_label(DWORD weapon,WORD label,const char *raw,const char *expected){
    BYTE output[SCAPI_EVENT_TEXT_BYTES];DWORD n=0;
    set_label(weapon,label,raw);
    return stage5_weapon_label(weapon,output,&n)==SCAPI_EVENT_OK &&
        n==strlen(expected) && !memcmp(output,expected,n);
}

int main(void){
    const char *storm="t\003Psionic S\003t\001orm";
    BYTE output[SCAPI_EVENT_TEXT_BYTES],stack[64]={0};
    BYTE *u=AT(0x5b2e68),*sprite=AT(0x580000);
    char large[SCAPI_EVENT_TEXT_BYTES+2];
    DWORD n,bytes=scapi_event_required_bytes(16);
    ScapiHookRegisters regs={0};
    FILE *out;
    CHECK(check_label(84,400,storm,"Psionic Storm"));
    CHECK(check_label(83,403,"t\003S\003t\001asis Field","Stasis Field"));
    CHECK(check_label(34,342,"i\003\003I\001rradiate","Irradiate"));
    CHECK(check_label(59,376,"w\003Dark S\003w\001arm","Dark Swarm"));
    CHECK(check_label(0,229,"Gauss Rifle","Gauss Rifle"));
    CHECK(check_label(84,400,"tPsionic Storm","tPsionic Storm"));
    CHECK(check_label(84,400,"t\003Text","tText"));
    CHECK(check_label(84,400,"t\003\003X\001yz","tXyz"));
    CHECK(check_label(84,400,"t\002\003T\001est","tTest"));
    CHECK(check_label(84,399,storm,"tPsionic Storm"));
    CHECK(check_label(0,400,storm,"tPsionic Storm"));
    CHECK(check_label(84,400,"\xb5\xe7\xc1\xa6","\xb5\xe7\xc1\xa6"));
    CHECK(check_label(84,400,"t\003\xb5\xe7\xc1\xa6 (\003T\001)","\xb5\xe7\xc1\xa6 (T)"));
    CHECK(check_label(0,229,"T\003iger\tRifle\n","Tiger\tRifle\n"));
    memset(large,'t',sizeof(large));
    large[SCAPI_EVENT_TEXT_BYTES]=0;
    CHECK(check_label(84,400,large,large));
    large[SCAPI_EVENT_TEXT_BYTES]='t';large[SCAPI_EVENT_TEXT_BYTES+1]=0;
    set_label(84,400,large);
    CHECK(stage5_weapon_label(84,output,&n)==SCAPI_EVENT_E_OVERSIZE);
    set_label(84,400,"");
    CHECK(stage5_weapon_label(84,output,&n)==SCAPI_EVENT_E_ARGUMENT);
    CHECK(stage5_weapon_label(130,output,&n)==SCAPI_EVENT_E_ARGUMENT);

    real_tick=test_tick;
    SCAPI_State.epoch=1;
    SCAPI_State.width_tiles=U16(0x4fef3c)=64;
    SCAPI_State.height_tiles=U16(0x4fef3e)=64;
    SCAPI_State.camera_max_x=I32(0x51bcd0)=1408;
    SCAPI_State.camera_max_y=I32(0x51bcac)=1672;
    SCAPI_State.minimap_width=SCAPI_State.minimap_height=128;
    SCAPI_State.minimap_scale=16;SCAPI_State.minimap_top=300;SCAPI_State.minimap_left=10;
    U32(0x65098c)=1;U32(0x6b28dc)=1;U32(0x63b310)=376;
    event_stream=calloc(1,bytes);CHECK(event_stream);
    CHECK(scapi_event_init(event_stream,bytes,16,1)==SCAPI_EVENT_OK);
    *(BYTE**)(u+12)=sprite;u[0x4d]=3;u[0xa5]=8;
    *(short*)(sprite+20)=160;*(short*)(sprite+22)=104;sprite[12]=1;
    regs.edi=regs.esi=(DWORD)(uintptr_t)u;
    regs.saved_esp=(DWORD)(uintptr_t)stack;stack[0x1c]=84;
    set_label(84,400,storm);
    visible=u;
    u[0x4c]=1;stage5_weapon_impact(S5_HOOK_WEAPON_DAMAGE,&regs);u[0x4c]=0;
    visible=NULL;stage5_weapon_impact(S5_HOOK_WEAPON_DAMAGE,&regs);
    CHECK(event_stream->write_seq==1);
    visible=u;stage5_weapon_impact(S5_HOOK_WEAPON_DAMAGE,&regs);
    CHECK(event_stream->write_seq==2);
    set_label(0,229,"Gauss Rifle");regs.ebx=0;
    stage5_weapon_impact(S5_HOOK_WEAPON_BULLET,&regs);
    CHECK(event_stream->write_seq==3);
    /* No weapon table is available offscreen. A generic location still works. */
    *(BYTE**)AT(0x68d344)=NULL;
    *(short*)(sprite+20)=960;*(short*)(sprite+22)=800;
    stage5_weapon_impact(S5_HOOK_WEAPON_DAMAGE,&regs);
    CHECK(event_stream->write_seq==4 && !SCAPI_State.events_fault);
    out=fopen("weapon-slots.bin","wb");CHECK(out);
    CHECK(fwrite(event_stream+1,sizeof(ScapiEventSlot),3,out)==3);CHECK(!fclose(out));
    free(event_stream);
    return 0;
}
