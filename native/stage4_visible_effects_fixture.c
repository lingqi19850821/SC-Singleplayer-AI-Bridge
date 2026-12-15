/* Offline x86 fixture: synthetic memory and engine calls. No game process. */
#include <windows.h>
#include <stdio.h>
static BYTE *fixture_address(DWORD va);
#define AT(va) fixture_address(va)
#define SCAPI_STAGE4 1
#define SCAPI_STAGE5 1
#define S4_VISUAL_FIND_IMAGE(sp,lo,hi) NULL
#include "stage3_bridge.c"

#define CHECK(expr) do { if(!(expr)){printf("failed line %u: %s\n",__LINE__,#expr);return 1;} } while(0)
static BYTE memory[0x2c0000],grp[14],lines[]={4,0,10,0,0x82,3,1,2,3,0x81,0x81,0x42,1,0x83};
static DWORD tiles[64*64],tick;
static int blocked_from=640;
static BYTE *hit;
static DWORD WINAPI fixture_tick(void) {return tick;}
static int FAST fixture_ui(int x,int y) {return x>=blocked_from;}
static void *FAST fixture_hit(int x,int y) {return hit;}
static void *FAST fixture_name(unsigned type) {return NULL;}
static BYTE *fixture_address(DWORD va) {
    if(va==0x43f2b0)return (BYTE*)fixture_ui;
    if(va==0x4c10d0)return (BYTE*)fixture_hit;
    if(va==0x425390)return (BYTE*)fixture_name;
    return memory+(va-0x400000u);
}
static BYTE *image_for(BYTE *sp,int slot,int id,int x,int y) {
    BYTE *im=AT(0x52eba0)+slot*0x40;
    int clip=x<32?32-x:0;
    memset(im,0,0x40);
    *(WORD*)(im+8)=id;
    *(short*)(im+0x1c)=x;*(short*)(im+0x1e)=y;
    *(short*)(im+0x20)=x+clip-32;*(short*)(im+0x22)=y-32;
    *(short*)(im+0x24)=clip;
    *(short*)(im+0x28)=6-clip;*(short*)(im+0x2a)=2;
    *(BYTE**)(im+0x2c)=grp;*(BYTE**)(im+0x3c)=sp;
    return im;
}
static BYTE *make_sprite(int slot,int id,int number,int x,int y) {
    BYTE *sp=AT(0x587ee0)+slot*0x24;
    memset(sp,0,0x24);
    *(WORD*)(sp+8)=id;sp[12]=1;
    *(short*)(sp+20)=x+2;*(short*)(sp+22)=y;
    U16(0x68be88+id*2)=number;
    *(BYTE**)(sp+0x20)=*(BYTE**)(sp+0x18)=*(BYTE**)(sp+0x1c)=image_for(sp,slot,number,x,y);
    return sp;
}
static int test_areas(void) {
    BYTE *a=make_sprite(0,0x11e,0x151,30,64),*b=make_sprite(1,0x153,0x20d,30,64);
    BYTE *im=*(BYTE**)(a+0x18),**heads=(BYTE**)AT(0x59e080);
    ScapiEffectTable *t=&SCAPI_VisibleEffectsV1;
    int i;
    CHECK(sizeof(*t)==50024 && sizeof(ScapiViewItem)==80);
    heads[2]=a;*(BYTE**)(a+4)=b;
    CHECK(stage4_view()==SC_OK && SCAPI_State.view_count==0 && t->count==2);
    CHECK(t->magic==0x31454653u && t->serial==17 && t->epoch==4);
    CHECK(t->rows[0].left==32 && t->rows[0].top==64 &&
          t->rows[0].right==34 && t->rows[0].bottom==65);
    CHECK(t->rows[0].kind==1 && t->rows[1].kind==2);
    FILE *output=fopen("areas.bin","wb");
    CHECK(output && fwrite(t,1,64,output)==64);fclose(output);
    blocked_from=2;stage4_effect_snapshot();
    CHECK(t->count==2 && t->rows[0].right==33);
    blocked_from=0;stage4_effect_snapshot();CHECK(!t->count);
    blocked_from=640;
    *(BYTE**)(a+0x20)=NULL;stage4_effect_snapshot();CHECK(t->count==1 && t->rows[0].kind==2);
    *(BYTE**)(a+0x20)=im;
    im[0xc]=2;stage4_effect_snapshot();CHECK(t->count==2 && t->rows[0].right==34);
    im[0xc]=0x40;stage4_effect_snapshot();CHECK(t->count==1 && t->rows[0].kind==2);
    im[0xc]=0;b[12]=0;a[14]=0x20;stage4_effect_snapshot();CHECK(!t->count);
    a[14]=0;tiles[2*64+1]=1;stage4_effect_snapshot();CHECK(!t->count);
    image_for(a,0,0x151,60,64);stage4_effect_snapshot();
    CHECK(t->count==1 && t->rows[0].left==64 && t->rows[0].right==64 && t->rows[0].bottom==64);
    im[0xc]=2;stage4_effect_snapshot();CHECK(t->count==1 && t->rows[0].top==65);
    im[0xc]=0;
    tiles[2*64+1]=0;
    ++im[0x20];stage4_effect_snapshot();CHECK(!t->count);--im[0x20];
    im[0x1a]=1;stage4_effect_snapshot();CHECK(!t->count);im[0x1a]=0;
    lines[4]=0;stage4_effect_snapshot();CHECK(!t->count);lines[4]=0x82;
    *(WORD*)(im+8)=0x183;stage4_effect_snapshot();CHECK(!t->count);
    heads[2]=NULL;stage4_effect_snapshot();CHECK(!t->count && t->magic);
    for(i=0;i<2500;++i) {
        BYTE *sp=make_sprite(i,0x153,0x20d,65,64);
        *(BYTE**)(sp+4)=heads[2];heads[2]=sp;
    }
    stage4_effect_snapshot();CHECK(t->magic && t->count==2500);
    *(BYTE**)(heads[2]+4)=heads[2];stage4_effect_snapshot();CHECK(!t->magic);
    heads[2]=NULL;
    puts("PASS: empty-ground areas, clipping, transparency, fog, UI, overlap, expiry, pool bounds");
    return 0;
}
static int test_units(void) {
    BYTE *sp=make_sprite(0,0x32,0x110,65,64),*u=AT(0x5b2e68);
    BYTE *sub=make_sprite(1,0x33,0x111,65,64),*turret=u+0x148;
    BYTE *cold=image_for(sp,2,0x16d,65,64),*red=image_for(sub,3,0x184,65,64);
    BYTE *lock=image_for(sp,4,0x169,65,64),*radiation=image_for(sp,5,0x17c,65,64);
    BYTE *matrix=image_for(sp,6,0x176,65,64),*base=*(BYTE**)(sp+0x18);
    DWORD i,damage;
    *(BYTE**)(u+12)=sp;*(BYTE**)(turret+12)=sub;*(BYTE**)(u+0x70)=turret;
    *(WORD*)(turret+0x64)=6;U32(0x6b0358+6*4)=0x10;
    *(BYTE**)(base+4)=lock;*(BYTE**)(lock+4)=radiation;
    *(BYTE**)(radiation+4)=matrix;*(BYTE**)(matrix+4)=cold;
    *(BYTE**)(*(BYTE**)(sub+0x18)+4)=red;
    hit=u;
    for(i=0;i<3;++i) {
        *(WORD*)(cold+8)=0x16d+i;*(WORD*)(red+8)=0x184+i;
        CHECK(stage4_spell_sample(u,sp)==0x9f && stage4_selected_spell_bits(u)==0x9f000000u);
    }
    hit=NULL;CHECK(stage4_selected_spell_bits(u)==0);
    *(WORD*)(cold+8)=0x16c;*(WORD*)(red+8)=0x183;CHECK(stage4_spell_sample(u,sp)==0x87);
    *(WORD*)(cold+8)=0x16d;*(WORD*)(red+8)=0x184;
    cold[0x16]=1;red[0xc]=0x40;CHECK(stage4_spell_sample(u,sp)==0x87);
    cold[0x16]=0;red[0xc]=0;blocked_from=0;CHECK(stage4_spell_sample(u,sp)==0x87);
    blocked_from=640;sub[12]=0;CHECK(stage4_spell_sample(u,sp)==0x8f);
    *(BYTE**)(base+4)=NULL;*(BYTE**)(u+0x70)=NULL;
    CHECK(stage4_spell_sample(u,sp)==0x80);
    *(WORD*)(base+8)=0x68;
    for(i=131;i<=133;++i) {
        U32(0x6b0358+i*4)=1;U32(0x6ad000+i*4)=i==131?0x68:0x67;
        base[0x16]=0xd;CHECK(stage4_building_appearance(sp,i,&damage)==16);
        base[0x16]=0xe;CHECK(stage4_building_appearance(sp,i,&damage)==16);
        base[0x16]=0xf;CHECK(stage4_building_appearance(sp,i,&damage)==32);
    }
    base[0x16]=0;CHECK(!stage4_building_appearance(sp,132,&damage));
    base[0x16]=0xe;*(WORD*)(base+8)=0x110;CHECK(!stage4_building_appearance(sp,132,&damage));
    *(BYTE**)(base+4)=image_for(sp,7,0x1c2,65,64);
    CHECK(stage4_building_appearance(sp,131,&damage)==64 && damage==1);
    U32(0x6b0358+106*4)=1;U32(0x6ad000+106*4)=0x68;
    *(WORD*)(base+8)=0x68;CHECK(stage4_building_appearance(sp,106,&damage)==80 && damage==1);
    base[0xc]=0x40;CHECK(!stage4_building_appearance(sp,132,&damage));
    memset(u,0,0x148*2);
    puts("PASS: visible spells, carrier vs neighbour, subunit, panel, ending, construction and damage");
    return 0;
}
static int test_scarab(void) {
    BYTE *sp=make_sprite(0,0xc8,0x93,65,64),*u=AT(0x5b2e68);
    int x,y;
    *(BYTE**)(u+12)=sp;*(WORD*)(u+0x64)=85;u[0x4c]=1;
    hit=NULL;
    CHECK(!stage4_view_anchor(u,&x,&y) && stage4_scarab_anchor(sp,&x,&y));
    tick=10;stage4_view_sample();CHECK(scene_count==0);
    tick=510;stage4_view_sample();CHECK(scene_count==1 && scene_view[0].private_type==85);
    CHECK(scene_view[0].private_terrain_x==67);
    *(DWORD*)(u+0xdc)=0x100;stage4_view_sample();CHECK(!scene_count);
    *(DWORD*)(u+0xe4)=1;stage4_view_sample();tick+=500;stage4_view_sample();CHECK(scene_count==1);
    sp[14]=0x20;stage4_view_sample();CHECK(!scene_count);
    sp[14]=0;*(DWORD*)(u+0xdc)=0x40;stage4_view_sample();tick+=500;stage4_view_sample();CHECK(!scene_count);
    *(DWORD*)(u+0xdc)=0;*(WORD*)(u+0x64)=73;
    hit=u;stage4_view_sample();tick+=500;stage4_view_sample();CHECK(scene_count==1);
    sp[14]=0x20;stage4_view_sample();tick+=500;stage4_view_sample();CHECK(!scene_count);
    sp[14]=0;*(DWORD*)(u+0xdc)=0x20;stage4_view_sample();tick+=500;stage4_view_sample();CHECK(!scene_count);
    *(DWORD*)(u+0xdc)=0x40;stage4_view_sample();tick+=500;stage4_view_sample();CHECK(!scene_count);
    *(DWORD*)(u+0xdc)=0;stage4_view_sample();CHECK(!scene_count);
    tick+=500;stage4_view_sample();CHECK(scene_count==1);
    hit=NULL;stage4_view_sample();CHECK(!scene_count);
    puts("PASS: non-clickable visible Scarab, dwell, visibility loss, detection, loaded, ordinary Interceptor");
    return 0;
}
int main(void) {
    real_tick=fixture_tick;*(WORD*)grp=1;grp[8]=6;grp[9]=2;*(BYTE**)(grp+10)=lines;
    SCAPI_State.camera_x=SCAPI_State.camera_y=32;
    SCAPI_State.width_tiles=SCAPI_State.height_tiles=64;
    SCAPI_State.camera_max_x=2048-640;SCAPI_State.camera_max_y=2048-376;
    SCAPI_State.active=1;SCAPI_State.epoch=4;SCAPI_State.serial=17;
    SCAPI_State.view_wait_ms=500;SCAPI_State.dynamic_wait_ms=2000;
    SCAPI_State.tile_pointer=(DWORD)(uintptr_t)tiles;
    U32(0x65098c)=1;U32(0x6b28dc)=1;U32(0x63b310)=376;
    return test_areas() || test_units() || test_scarab();
}
