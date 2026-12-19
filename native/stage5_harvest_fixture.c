/* Standalone synthetic pool, no game executable, DLL loading, hooks or input. */
#ifdef SCAPI_TEST_DEPOT
/* Exercise the production UI frame sampler and operation 38. Only the game
   address space, rendering callbacks and millisecond clock are synthetic. */
#include <stdio.h>
#include <stdlib.h>
#include <windows.h>
static BYTE *fixture_address(DWORD va);
#define AT(va) fixture_address(va)
#include "stage5_bridge.c"

#define CHECK(v) do {if(!(v)){fprintf(stderr,"line %d: %s\n",__LINE__,#v);exit(1);}} while(0)
static DWORD tick,tiles[64*64];
static BYTE sprites[1700][48],*home,*other;
static int blocked;
static DWORD WINAPI fixture_tick(void){return tick;}
static int FAST fixture_mask(int x,int y){return blocked && x==320 && y==172;}
static void *FAST fixture_hit(int x,int y){
    if(x==200 && y==100)return AT(0x5b2e68);
    if(x==1280 && y==172)return other;
    return home;
}
static DWORD FAST fixture_armor(void *unit){return 0;}
static void *FAST fixture_name(unsigned type){return NULL;}
static BYTE *fixture_address(DWORD va){
    if(va==0x43f2b0)return (BYTE*)fixture_mask;
    if(va==0x4c10d0)return (BYTE*)fixture_hit;
    if(va==0x43b220)return (BYTE*)fixture_armor;
    if(va==0x425390)return (BYTE*)fixture_name;
    return game+(va-0x400000u);
}
static BYTE *actor(DWORD slot,WORD type,int x,int y){
    BYTE *u=AT(0x5b2e68)+slot*0x148u,*sp=sprites[slot];
    *(BYTE**)(u+12)=sp;sp[12]=1;
    *(short*)(sp+20)=x;*(short*)(sp+22)=y;
    *(WORD*)(u+0x64)=type;u[0x4d]=6;u[0xa5]=slot+1;
    *(DWORD*)(u+0xdc)=type==7?1:3;
    return u;
}
static void jobs(DWORD mineral,DWORD gas){
    DWORD i;
    for(i=0;i<48;++i){
        BYTE *u=actor(i,7,i?1600:200,100);
        u[0x4d]=i<mineral?0x5a:i<mineral+gas?0x54:6;
        *(BYTE**)(u+0x5c)=home;
    }
}
static void step(DWORD delta){
    tick+=delta;sample_lifecycle();stage4_view_sample();
}
static S5DepotSightRow *snapshot(void){
    DWORD i;
    SCAPI_State.operation=SC_OWN_OVERVIEW;SCAPI_State.expected_epoch=SCAPI_State.epoch;
    ++SCAPI_State.serial;
    CHECK(run_request()==SC_OK);
    CHECK(!(SCAPI_State.own_serial&1) && SCAPI_DepotSightV1.magic==0x31534453u &&
          SCAPI_DepotSightV1.epoch==SCAPI_State.epoch && SCAPI_DepotSightV1.operation==38 &&
          SCAPI_DepotSightV1.serial==SCAPI_State.serial && SCAPI_HarvestV1.serial==SCAPI_State.serial);
    for(i=0;i<SCAPI_DepotSightV1.count;++i)
        if(SCAPI_DepotSightV1.rows[i].identity==stage5_entities[48].identity)
            return &SCAPI_DepotSightV1.rows[i];
    return NULL;
}
static void clocks(void){
    DWORD rev,observed;
    S5DepotSightRow *row;
    jobs(18,4);step(0);CHECK(snapshot()->precision==0);
    step(999);CHECK(snapshot()->precision==0);rev=SCAPI_HarvestV1.revision;
    step(1);CHECK(SCAPI_HarvestV1.revision==rev+1);
    row=snapshot();CHECK(row->precision==1 && row->observed_tick_ms==tick && row->total_floor==20 &&
        !row->flags && !row->mineral && !row->gas && !row->last_exact_tick_ms);
    observed=tick;jobs(20,4);step(500);CHECK(snapshot()->observed_tick_ms==observed);
    jobs(30,4);step(499);CHECK(snapshot()->total_floor==30);rev=SCAPI_HarvestV1.revision;
    step(1);CHECK(SCAPI_HarvestV1.revision==rev+1);
    observed=tick;
    /* No census between precision being earned and a complete camera pan. */
    SCAPI_State.camera_x=960;jobs(0,0);step(1);row=snapshot();
    CHECK(row->precision==2 && row->mineral==30 && row->gas==4 && row->flags==1 &&
          row->observed_tick_ms==observed && row->last_exact_tick_ms==observed && !row->total_floor);
    CHECK(SCAPI_DepotSightV1.count==2 && SCAPI_DepotSightV1.rows[1].precision==2 &&
          !SCAPI_DepotSightV1.rows[1].mineral && !SCAPI_DepotSightV1.rows[1].gas);
    SCAPI_State.camera_x=0;jobs(32,2);step(100);step(1000);
    row=snapshot();CHECK(row->precision==2 && row->mineral==30 && row->observed_tick_ms==observed);
    jobs(21,1);step(1);row=snapshot();
    CHECK(row->precision==1 && row->total_floor==20 && row->flags==1 && row->mineral==30 &&
          row->gas==4 && row->last_exact_tick_ms==observed && row->observed_tick_ms==tick);
    jobs(2,2);step(1998);CHECK(snapshot()->precision==1);
    step(1);row=snapshot();CHECK(row->precision==2 && row->mineral==2 && row->gas==2);
    jobs(28,2);step(1);row=snapshot();CHECK(row->mineral==28 && row->gas==2);
    observed=tick;rev=SCAPI_HarvestV1.revision;
    step(5000);CHECK(snapshot()->observed_tick_ms==observed && SCAPI_HarvestV1.revision==rev);
    /* One actual target changes, one assignment is lost, a worker walking
       back to the resource retains only its own previous delivery link. */
    *(BYTE**)(AT(0x5b2e68)+0x5c)=other;AT(0x5b2e68)[0x148+0x4d]=6;
    AT(0x5b2e68)[2*0x148+0x4d]=0x55;
    step(1);row=snapshot();CHECK(row->mineral==26 && row->gas==2);
    puts("PASS: actual receiver, locked delay, rough bands, exact history, pan before census and revision");
}
static void boundaries(void){
    DWORD observed=snapshot()->observed_tick_ms,id=snapshot()->identity;
    S5DepotSightRow *row;
    jobs(10,1);SCAPI_State.camera_x=32;step(1);step(6000);
    CHECK(snapshot()->observed_tick_ms==observed);
    SCAPI_State.camera_x=31;step(1);step(999);CHECK(snapshot()->observed_tick_ms==observed);
    blocked=1;step(1);blocked=0;step(1);step(999);CHECK(snapshot()->observed_tick_ms==observed);
    U32(0x653940)=1;step(1);step(9999);U32(0x653940)=0;step(1);step(999);
    CHECK(snapshot()->observed_tick_ms==observed);
    /* Also catch a pause noticed only by another UI clock caller. */
    U32(0x653940)=1;sample_lifecycle();U32(0x653940)=0;step(5);step(999);
    CHECK(snapshot()->observed_tick_ms==observed);
    step(1);row=snapshot();CHECK(row->mineral==10 && row->gas==1 && row->observed_tick_ms==tick);
    *(DWORD*)(home+0xdc)=5;step(1);CHECK(!snapshot());
    *(DWORD*)(home+0xdc)=3;step(1);CHECK(!snapshot()->precision);
    SCAPI_State.camera_x=32;step(999);SCAPI_State.camera_x=0;step(10000);step(999);
    CHECK(!snapshot()->precision);step(1);CHECK(snapshot()->precision==2);
    ++home[0xa5];step(1);row=snapshot();CHECK(row->identity!=id && !row->precision);
    jobs(9,0);step(999);CHECK(!snapshot()->precision);step(1);CHECK(snapshot()->mineral==9);
    ++SCAPI_State.epoch;SCAPI_State.camera_x=32;step(1);CHECK(!snapshot()->precision);
    SCAPI_State.camera_x=0;step(1);CHECK(snapshot()->mineral==9);
    *(short*)AT(0x6af898+106*8)=-1;jobs(5,0);step(1);CHECK(snapshot()->mineral==9);
    *(short*)AT(0x6af898+106*8)=2048;step(1);CHECK(snapshot()->mineral==9);
    *(short*)AT(0x6af898+106*8)=32;step(1);CHECK(snapshot()->mineral==5);
    ++SCAPI_State.epoch;jobs(10,0);tick=0xffffffffu-999;step(0);step(999);
    CHECK(snapshot()->precision==0);step(1);row=snapshot();
    CHECK(row->precision==2 && !row->observed_tick_ms && row->flags==1);
    puts("PASS: inclusive bounds, blocked center, pause, lift, same-slot replacement, epoch and tick wrap");
}
static void visibility(void){
    S5DepotSightRow *row;
    DWORD serial;
    BYTE *site,*worker=AT(0x5b2e68);
    ++SCAPI_State.epoch;jobs(0,0);step(1);step(499);snapshot();CHECK(SCAPI_DepotSightV1.count==2);
    step(1);snapshot();CHECK(SCAPI_DepotSightV1.count==3);
    row=SCAPI_DepotSightV1.rows;
    CHECK(row->identity==stage5_entities[0].identity && row->flags==2 && !row->precision &&
          !row->mineral && !row->gas && !row->observed_tick_ms && !row->last_exact_tick_ms && !row->total_floor);
    serial=SCAPI_DepotSightV1.serial;
    SCAPI_State.operation=SC_OBSERVE_VIEW;++SCAPI_State.serial;stage5_harvest_view();
    CHECK(serial==SCAPI_DepotSightV1.serial);
    sprites[0][14]=0x20;step(1);snapshot();CHECK(SCAPI_DepotSightV1.count==2);
    sprites[0][14]=0;*(DWORD*)(AT(0x5b2e68)+0xdc)=0x41;step(1);snapshot();CHECK(SCAPI_DepotSightV1.count==2);
    *(DWORD*)(AT(0x5b2e68)+0xdc)=1;
    /* A mineral marker at the other camera cannot give sight of this worker. */
    site=actor(50,176,1300,60);site[0x4c]=11;
    worker[0x4d]=0x56;*(BYTE**)(worker+0x5c)=site;
    step(1);snapshot();
    CHECK(SCAPI_HarvestV1.rows[0].x==1300 && SCAPI_DepotSightV1.count==3);
    SCAPI_State.camera_x=960;step(1);step(500);snapshot();
    CHECK(SCAPI_HarvestV1.rows[0].x==1300 && SCAPI_DepotSightV1.count==2);
    *(BYTE**)(site+12)=NULL;site[0x4c]=0;
    puts("PASS: eligible worker, idle worker, hidden, loaded, off-camera and snapshot ownership");
}
static void capacity(void){
    DWORD i;
    ++SCAPI_State.epoch;SCAPI_State.camera_x=0;
    for(i=0;i<1700;++i)if(i!=48){
        BYTE *u=actor(i,7,1600,100);u[0x4d]=0x5a;*(BYTE**)(u+0x5c)=home;
    }
    step(1);step(168999);CHECK(snapshot()->total_floor==1690);
    step(1);CHECK(snapshot()->mineral==1699 && SCAPI_HarvestV1.count==1700);
    for(i=0;i<1700;++i)if(i!=48)actor(i,106,1600,100);
    step(1);snapshot();CHECK(SCAPI_DepotSightV1.count==1700 && SCAPI_HarvestV1.count==1700);
    puts("PASS: 1699 workers, uncapped wait, all 1700 depot rows");
}
int main(void){
    short *edges;
    CHECK(SCAPI_VERSION==27 && sizeof(S5Harvest)==34024 && sizeof(S5DepotSightRow)==32 &&
          sizeof(S5DepotSight)==54420);
    game=calloc(1,0x300000);CHECK(game);real_tick=fixture_tick;
    U8(0x63c548)=1;U32(0x63c568)=(DWORD)tiles;U32(0x65098c)=1;
    U32(0x6b28dc)=1;I32(0x63b310)=1;
    SCAPI_State.width_tiles=SCAPI_State.height_tiles=64;
    SCAPI_State.camera_max_x=1408;SCAPI_State.camera_max_y=1704;
    SCAPI_State.view_wait_ms=500;SCAPI_State.dynamic_wait_ms=2000;
    U32(0x6b0358+106*4)=0x1001;
    edges=(short*)AT(0x6af898+106*8);edges[0]=edges[1]=32;edges[2]=edges[3]=31;
    home=actor(48,106,320,172);other=actor(49,106,1280,172);
    clocks();boundaries();visibility();capacity();
    free(game);return 0;
}
#else
#define SCAPI_STAGE4 1
#define SCAPI_STAGE5 1
#include "stage3_protocol.h"
#include <stdio.h>
#include <stdint.h>
#include <string.h>

static ScapiState SCAPI_State;
typedef struct {DWORD live,in_camera,unique,owner,type,sprite;} ScapiSceneTrack;
typedef struct {DWORD relation,flags;} FakeView;
static ScapiSceneTrack scene_tracks[1700];
static FakeView scene_view[1700];
static WORD scene_view_slots[1700];
static DWORD scene_count,scene_epoch,stage5_entity_fault;
static LONG scene_camera_x,scene_camera_y;
static BYTE units[1700][0x148],sprites[1700][48];
static DWORD tiles[256],serials[1700],chosen=9999,calls,apply_result;
static int blocked[1700],hidden;
static int stage5_depot_interrupted;
#ifdef SCAPI_TEST_BOX
static int point_on_screen(int x,int y);
#else
static int point_on_screen(int x,int y){return SC_NOT_ON_SCREEN;}
#endif
#define AT(a) (&units[0][0]+((a)-0x5b2e68))
#define SLOT(p) ((DWORD)(((BYTE*)(p)-AT(0x5b2e68))/0x148))
#define CHECK(v) do{if(!(v)){printf("failed line %d: %s\n",__LINE__,#v);return 1;}}while(0)
static DWORD word32(DWORD address) {
    if(address==0x4f30c0 || address==0x65098c)return 1;
    if(address>=0x6b0358 && address<0x6b0358+4*228) {
        DWORD kind=(address-0x6b0358)/4;
        if(kind==106 || kind==131 || kind==132 || kind==133 || kind==154)return 0x1000;
    }
    return 0;
}
#define U32(a) word32(a)
static int readable(void *p,DWORD n){return p==tiles && n<=sizeof(tiles);}
static int valid_unit(BYTE *u) {
    return u>=AT(0x5b2e68) && SLOT(u)<1700 && u==units[SLOT(u)] &&
           *(BYTE**)(u+12)!=NULL && !(u[0x4d]==0 && u[0x4e]==1);
}
static DWORD stage5_entity_observe(BYTE *u,int owned){return owned?serials[SLOT(u)]:0;}
static DWORD stage5_resource_class(WORD k){
    return k>=176 && k<=178?1:(k==110 || k==149 || k==157 || k==188)?2:0;
}
static DWORD stage5_resource_visible(BYTE *u,BYTE *sp,int *r,DWORD *p,DWORD m){
    return hidden?SC_NO_SELECTABLE_UNIT:SC_OK;
}
static int stage4_view_anchor(BYTE *u,int *x,int *y){
    *x=SLOT(u);*y=0;return !blocked[*x];
}
static DWORD apply_selection(int count,void **list,int replace) {
    if(count!=1 || !replace)return SC_BAD_ARGUMENT;
    ++calls;chosen=SLOT(list[0]);return apply_result;
}
#include "stage5_harvest.h"

static BYTE *make(DWORD i,WORD type,BYTE order,BYTE owner) {
    BYTE *u=units[i],*s=sprites[i];
    memset(u,0,0x148);memset(s,0,48);
    *(BYTE**)(u+12)=s;s[12]=1;
    *(WORD*)(s+20)=i*18;*(WORD*)(s+22)=i*14;
    *(WORD*)(u+0x64)=type;u[0x4c]=owner;u[0x4d]=order;u[0xa5]=i+1;
    *(DWORD*)(u+0xdc)=3;serials[i]=i+50;
    scene_tracks[i].live=scene_tracks[i].in_camera=1;
    scene_tracks[i].unique=u[0xa5];scene_tracks[i].owner=owner;
    scene_tracks[i].type=type;scene_tracks[i].sprite=(DWORD)(uintptr_t)s;
    scene_view_slots[i]=i;scene_view[i].relation=1;scene_view[i].flags=serials[i]<<5;
    return u;
}
/* Compile the actual bridge click, rectangle, operability and selection
   functions with a small fake engine. The engine query sees only sprites.
   The public resource marker and opposite box intentionally disagree. */
#ifdef SCAPI_TEST_BOX
static void *box_selection[12],*box_query[13];
static short box_extents[228][4];
static int box_released;
static int point_on_map(int x,int y) {
    return x>=0 && y>=0 && x<512 && y<512?SC_OK:SC_OUTSIDE_MAP;
}
static int point_on_screen(int x,int y){return point_on_map(x,y);}
static void **fake_rect(const short *r) {
    int i,n=0;
    for(i=0;i<5;++i) {
        int x=*(short*)(sprites[i]+20),y=*(short*)(sprites[i]+22);
        if(x>=r[0] && y>=r[1] && x<=r[2] && y<=r[3])box_query[n++]=units[i];
    }
    box_query[n]=NULL;
    return box_query;
}
static void *fake_hit(int x,int y) {
    short r[4]={x,y,x,y};
    return fake_rect(r)[0];
}
static int fake_filter(void **candidates,void **out,void *preferred) {
    int n=0;
    while(n<12 && candidates[n]){out[n]=candidates[n];++n;}
    return n;
}
static void fake_pop(void **query){if(query==box_query)++box_released;}
static void fake_select(int n,void **list,int replace,int notify) {
    int i;
    for(i=0;i<12;++i)box_selection[i]=i<n?list[i]:NULL;
}
typedef void *(*HitFn)(int,int);
typedef void (*SelectFn)(int,void **,int,int);
typedef void **(*RectQueryFn)(const short*);
typedef int (*FilterSelectionFn)(void**,void**,void*);
typedef int (*MergeSelectionFn)(void**,void**,int,void*);
typedef void (*PopQueryFn)(void**);
static BYTE *fake_address(DWORD a) {
    switch(a) {
        case 0x6af898:return (BYTE*)box_extents;
        case 0x684940:return (BYTE*)box_selection;
        case 0x4c10d0:return (BYTE*)fake_hit;
        case 0x41e200:return (BYTE*)fake_rect;
        case 0x4c1ad0:return (BYTE*)fake_filter;
        case 0x41dd50:return (BYTE*)fake_pop;
        case 0x49d8d0:return (BYTE*)fake_select;
        default:return NULL;
    }
}
#undef AT
#define AT(a) fake_address(a)
#define readable(p,n) ((p)!=NULL)
#define apply_selection real_apply_selection
#include "scapi-selection-under-test.h"
#undef apply_selection
#undef readable
#undef AT
#define AT(a) (&units[0][0]+((a)-0x5b2e68))

static int test_worker_in_box(void) {
    BYTE *worker=make(0,7,0x5a,1),*site=make(6,176,2,11),*home=make(8,106,2,1);
    make(1,0,6,1);
    make(2,41,0x52,1);
    make(3,64,0x57,1);
    make(4,7,0x57,1);
    *(BYTE**)(worker+0x5c)=home;
    *(BYTE**)(worker+0xc8)=site;
    *(short*)(sprites[0]+20)=15;*(short*)(sprites[0]+22)=12;
    SCAPI_State.operation=SC_OWN_OVERVIEW;
    stage5_harvest_begin();
    stage5_harvest_row(worker,1,50);
    CHECK(SCAPI_HarvestV1.count==1 && SCAPI_HarvestV1.rows[0].x==108 && SCAPI_HarvestV1.rows[0].y==84);
    CHECK(rectangle_selection(10,10,25,20,0)==SC_OK);
    CHECK(box_selection[0]==worker && box_selection[1]==units[1] && box_selection[2]==NULL);
    CHECK(point_selection(15,12)==SC_OK && box_selection[0]==worker && !box_selection[1]);
    CHECK(rectangle_selection(100,76,120,93,0)==SC_NO_SELECTABLE_UNIT);
    /* No new census: the returner just left the first box. */
    *(short*)(sprites[0]+20)=260;
    CHECK(rectangle_selection(25,20,10,10,0)==SC_OK);
    CHECK(box_selection[0]==units[1] && !box_selection[1]);
    CHECK(rectangle_selection(248,6,272,24,0)==SC_OK);
    CHECK(box_selection[0]==worker && !box_selection[1]);
    CHECK(box_released==4 && SCAPI_HarvestV1.rows[0].x==108);
    puts("PASS: ordinary point, mixed box, resource box and moving worker without a census");
    return 0;
}
#endif

int main(void) {
    BYTE *a,*b,*c,*mineral,*gas,*home,*other;
    DWORD k;
    LONG x,y;
    CHECK(sizeof(S5Gatherer)==20 && sizeof(S5Harvest)==34024);
    SCAPI_State.epoch=scene_epoch=3;SCAPI_State.serial=7;SCAPI_State.scene_frame_count=1;
    SCAPI_State.width_tiles=SCAPI_State.height_tiles=16;
    SCAPI_State.tile_pointer=(DWORD)(uintptr_t)tiles;
    SCAPI_State.view_wait_ms=500;SCAPI_State.dynamic_wait_ms=500;
    a=make(0,7,0x56,1);b=make(1,41,0x52,1);c=make(2,64,0x57,1);
    make(3,7,0x57,2);make(4,7,6,1);make(5,0,0x56,1);
    scene_count=6;
    mineral=make(6,176,2,11);gas=make(7,110,2,1);
    home=make(8,106,2,1);other=make(9,154,2,1);
    *(BYTE**)(a+0x5c)=*(BYTE**)(a+0xc8)=mineral;
    *(BYTE**)(b+0x5c)=*(BYTE**)(b+0xc8)=gas;
    for(k=0x51;k<=0x54;++k){b[0x4d]=k;CHECK(stage5_gatherer(b,1,&x,&y)==2 && x==126);}
    for(k=0x55;k<=0x57;++k){a[0x4d]=k;CHECK(stage5_gatherer(a,1,&x,&y)==1 && x==108);}
    a[0x4d]=0x4f;CHECK(stage5_harvest_order(a,1)==1);
    a[0x4d]=0x51;CHECK(stage5_harvest_order(a,1)==1);
    a[0x4d]=0x5a;*(BYTE**)(a+0x5c)=home;
    CHECK(stage5_gatherer(a,1,&x,&y)==1 && x==108 && y==84);
    hidden=1;CHECK(stage5_gatherer(a,1,&x,&y)==1 && x==-1 && y==-1);hidden=0;
    CHECK(stage5_harvest_track(a,1,50)==58);
    *(BYTE**)(a+0x5c)=NULL;CHECK(stage5_harvest_track(a,1,50)==58);
    a[0x4d]=0x56;*(BYTE**)(a+0x5c)=mineral;
    CHECK(stage5_harvest_track(a,1,50)==58);
    *(DWORD*)(home+0xdc)=5;
    CHECK(!stage5_harvest_track(a,1,50));
    *(DWORD*)(home+0xdc)=3;CHECK(!stage5_harvest_track(a,1,50));
    a[0x4d]=0x5a;*(BYTE**)(a+0x5c)=other;
    CHECK(stage5_harvest_track(a,1,50)==59);
    a[0x4d]=0x57;CHECK(!stage5_harvest_track(a,1,51));
    CHECK(!stage5_harvest_track(c,1,52));
    *(BYTE**)(b+0x5c)=other;
    CHECK(stage5_harvest_track(b,1,51)==59);
    b[0x4d]=0x52;CHECK(stage5_harvest_track(b,1,51)==59);
    other[0xa5]++;CHECK(!stage5_harvest_track(b,1,51));
    b[0x4d]=0x54;CHECK(stage5_harvest_track(b,1,51)==59);
    other[0x4d]=0;other[0x4e]=1;CHECK(!stage5_harvest_track(b,1,51));
    other=make(9,154,2,1);
    b[0x4d]=0x54;CHECK(stage5_harvest_track(b,1,51)==59);
    b[0x4d]=0x52;SCAPI_State.scene_frame_count+=3;CHECK(!stage5_harvest_track(b,1,51));
    b[0x4d]=0x54;CHECK(stage5_harvest_track(b,1,51)==59);
    b[0x4d]=0x57;CHECK(!stage5_harvest_track(b,1,51));b[0x4d]=0x54;
    a[0x4d]=6;a[0xe0]=2;CHECK(!stage5_harvest_order(a,1));
    a[0x4d]=0x56;*(BYTE**)(a+0x5c)=mineral;
    CHECK(!stage5_harvest_order(units[3],1));
    CHECK(!stage5_harvest_order(units[5],1));
    SCAPI_State.operation=SC_OBSERVE_VIEW;
    stage5_harvest_view();
    CHECK(SCAPI_HarvestV1.count==3 && !SCAPI_HarvestV1.rows[1].depot);
    SCAPI_State.operation=SC_OWN_OVERVIEW;stage5_harvest_begin();
    stage5_harvest_row(home,1,58);stage5_harvest_row(b,1,51);
    CHECK(SCAPI_HarvestV1.count==2 && SCAPI_HarvestV1.rows[0].resource==3);
    CHECK(SCAPI_HarvestV1.rows[1].depot==59 && SCAPI_HarvestV1.rows[1].x==126);
    SCAPI_State.epoch++;scene_epoch++;
    b[0x4d]=0x52;CHECK(!stage5_harvest_track(b,1,51));
    home=make(8,131,2,1);*(DWORD*)(home+0xdc)=2;
    CHECK(!stage5_receiving_base(home,1));
    *(WORD*)(home+0x98)=132;CHECK(stage5_receiving_base(home,1));
    SCAPI_State.operation=SC_SELECT_GATHERER;
    SCAPI_State.x=1;CHECK(stage5_select_gatherer()==SC_OK && chosen==0);
    SCAPI_State.y=1;CHECK(stage5_select_gatherer()==SC_OK && chosen==2);
    SCAPI_State.x=2;CHECK(stage5_select_gatherer()==SC_OK && chosen==1);
    blocked[1]=1;CHECK(stage5_select_gatherer()==SC_NO_SELECTABLE_UNIT);
    blocked[1]=0;sprites[1][14]=0x20;CHECK(stage5_select_gatherer()==SC_NO_SELECTABLE_UNIT);
    sprites[1][14]=0;scene_tracks[1].in_camera=0;CHECK(stage5_select_gatherer()==SC_NO_SELECTABLE_UNIT);
    scene_tracks[1].in_camera=1;SCAPI_State.camera_x=8;CHECK(stage5_select_gatherer()==SC_NO_SELECTABLE_UNIT);
    SCAPI_State.camera_x=0;b[0xa5]++;CHECK(stage5_select_gatherer()==SC_NO_SELECTABLE_UNIT);
    b[0xa5]--;SCAPI_State.add_selection=1;CHECK(stage5_select_gatherer()==SC_BAD_ARGUMENT);
    SCAPI_State.add_selection=0;CHECK(calls==3);
    apply_result=SC_NO_SELECTABLE_UNIT;CHECK(stage5_select_gatherer()==SC_QUEUE_UNCONFIRMED);
    CHECK(calls==4);
    /* One revision per frame. Normal waits, trips, clicks, or queueing a
       later move do not deduct a worker before it actually stops. */
    a[0x4d]=0x5a;*(BYTE**)(a+0x5c)=home;
    b[0x4d]=0x54;*(BYTE**)(b+0x5c)=other;
    stage5_harvest_frame_end(stage5_harvest_sample(a,1,50)+stage5_harvest_sample(b,1,51));
    k=SCAPI_HarvestV1.revision;
    CHECK(k && stage5_deliveries[0].depot==58 && stage5_deliveries[1].depot==59);
    a[0x4d]=0x55;*(BYTE**)(a+0x5c)=mineral;
    b[0x4d]=0x53;*(BYTE**)(b+0x5c)=gas;
    stage5_harvest_frame_end(stage5_harvest_sample(a,1,50)+stage5_harvest_sample(b,1,51));
    CHECK(SCAPI_HarvestV1.revision==k);
    a[0x4d]=6;
    stage5_harvest_frame_end(stage5_harvest_sample(a,1,50)+stage5_harvest_sample(b,1,51));
    CHECK(SCAPI_HarvestV1.revision==k+1 && !stage5_deliveries[0].depot && stage5_deliveries[1].depot==59);
    b[0x4d]=6;
    stage5_harvest_frame_end(stage5_harvest_sample(a,1,50)+stage5_harvest_sample(b,1,51));
    CHECK(SCAPI_HarvestV1.revision==k+2 && !stage5_deliveries[1].depot);
    a[0x4d]=0x56;
    stage5_harvest_frame_end(stage5_harvest_sample(a,1,50));
    stage5_harvest_frame_end(0);
    CHECK(SCAPI_HarvestV1.revision==k+4);
    /* Walking to a site does not count. Resuming work requires the exact
       builder backlink. Only a true change of job wakes another census. */
    a=make(0,7,33,1);home=make(8,106,2,1);
    *(DWORD*)(home+0xdc)=2;*(BYTE**)(a+0x5c)=home;
    CHECK(!stage5_harvest_order(a,1));
    *(BYTE**)(home+0x80)=a;a[0x4e]=3;
    CHECK(!stage5_harvest_order(a,2));
    SCAPI_State.operation=SC_OWN_OVERVIEW;stage5_harvest_begin();
    stage5_harvest_row(a,1,50);
    CHECK(SCAPI_HarvestV1.count==1 && SCAPI_HarvestV1.rows[0].resource==S5_BUILDING_SCV);
    CHECK(SCAPI_HarvestV1.rows[0].depot==58 && SCAPI_HarvestV1.rows[0].x==144);
    stage5_harvest_frame_end(stage5_harvest_sample(a,1,50));
    k=SCAPI_HarvestV1.revision;
    *(WORD*)(sprites[0]+20)=73;a[0x4e]=7;
    stage5_harvest_frame_end(stage5_harvest_sample(a,1,50));
    CHECK(SCAPI_HarvestV1.revision==k);
    SCAPI_State.operation=SC_OBSERVE_VIEW;stage5_harvest_begin();
    stage5_harvest_row(a,1,50);
    CHECK(SCAPI_HarvestV1.rows[0].x==144 && !SCAPI_HarvestV1.rows[0].depot);
    *(DWORD*)(home+0xdc)=3;
    CHECK(!stage5_harvest_order(a,1));
    a[0x4d]=34;CHECK(!stage5_harvest_order(a,1));
    a[0x4e]=8;CHECK(stage5_harvest_order(a,1)==S5_REPAIRING);
    b=make(1,7,34,1);*(BYTE**)(b+0x5c)=home;b[0x4e]=8;
    stage5_harvest_begin();stage5_harvest_row(a,1,50);stage5_harvest_row(b,1,51);
    CHECK(SCAPI_HarvestV1.count==2 && SCAPI_HarvestV1.rows[1].resource==S5_REPAIRING);
    CHECK(SCAPI_HarvestV1.rows[0].x==-1 && !SCAPI_HarvestV1.rows[0].depot);
    stage5_harvest_frame_end(stage5_harvest_sample(a,1,50)+stage5_harvest_sample(b,1,51));
    k=SCAPI_HarvestV1.revision;
    stage5_harvest_frame_end(stage5_harvest_sample(a,1,50)+stage5_harvest_sample(b,1,51));
    CHECK(SCAPI_HarvestV1.revision==k);
    a[0x4e]=1;
    stage5_harvest_frame_end(stage5_harvest_sample(a,1,50)+stage5_harvest_sample(b,1,51));
    CHECK(SCAPI_HarvestV1.revision==k+1 && !stage5_harvest_order(a,1));
    CHECK(stage5_harvest_order(b,1)==S5_REPAIRING);
    b[0x4d]=6;CHECK(!stage5_harvest_order(b,1));
#ifdef SCAPI_TEST_BOX
    CHECK(test_worker_in_box()==0);
#endif
    puts("PASS: simulated orders, assignment continuity, screen filtering and one real selection path per request");
    return 0;
}
#endif
