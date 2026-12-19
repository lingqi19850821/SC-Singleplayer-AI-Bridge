/* Offline x86. Real own-overview, 1.05 data offsets, isolated unit and sprite pool. */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
static BYTE *fixture_address(DWORD);
#define AT(a) fixture_address(a)
#include "stage5_bridge.c"
#define CHECK(x) do{if(!(x)){fprintf(stderr,"failed %d: %s\n",__LINE__,#x);exit(1);}}while(0)
static void *FAST mock_name(unsigned type){return (void*)(0x1000u+type);}
static BYTE *fixture_address(DWORD a){return a==0x425390 ? (BYTE*)mock_name : game+(a-0x400000u);}
static BYTE *unit(int i){return AT(0x5b2e68)+0x148*i;}
#define PTR(i) (*(BYTE**)(unit(i)+0xd0))
static void create(int i,int type,int owner){
    BYTE *u=unit(i),*s=AT(0x548000)+i*0x30;
    memset(u,0,0x148);
    *(BYTE**)(u+12)=s;*(DWORD*)(u+8)=2560;u[0x4c]=owner;u[0x4d]=3;
    *(WORD*)(u+0x64)=type;u[0xa5]=7;u[0xdc]=1;u[0xc8]=44;u[0xc9]=61;
    *(short*)(s+20)=96+(i%24)*64;*(short*)(s+22)=64+(i/24)*48;
    U32(0x6b0358+4*type)=1;
}
static void pair(int a,int b){PTR(a)=unit(b);PTR(b)=unit(a);}
static void capture(char *file,int count){
    FILE *f;
    ++SCAPI_State.serial;
    CHECK(stage5_own_overview()==SC_OK);
    CHECK(SCAPI_State.own_count==count && !(SCAPI_State.own_serial&1));
    f=fopen(file,"wb");CHECK(f);
    CHECK(fwrite(stage5_own_items,68,count,f)==count);CHECK(!fclose(f));
    printf("%s rows=%d first_aux=%08lx\n",file,count,stage5_own_items[0].carrier_identity);
}
int main(void){
    int i;
    game=calloc(1,0x300000);CHECK(game && sizeof(ScapiOwnUnit)==68);
    SCAPI_State.epoch=SCAPI_State.expected_epoch=8;SCAPI_State.active=1;SCAPI_State.tile_pointer=1;
    SCAPI_State.operation=SC_OWN_OVERVIEW;SCAPI_State.width_tiles=SCAPI_State.height_tiles=128;
    U32(0x4f30c0)=0;
    for(i=0;i<8;i++)create(i,134,i<5?0:1);
    create(8,111,0);
    pair(0,3);pair(2,1);pair(5,6);/* two own, one foreign, one unlinked own */
    capture("linked.bin",6);
    unit(3)[0xdc]=0;capture("growing.bin",6);unit(3)[0xdc]=1;
    PTR(3)=NULL;capture("one_way.bin",6);
    pair(0,0);PTR(3)=unit(3)+1;capture("invalid.bin",6);
    pair(0,7);pair(3,8);capture("foreign.bin",6);
    pair(0,3);unit(3)[0x4d]=0;unit(3)[0x4e]=1;capture("gone.bin",5);
    create(3,134,0);unit(3)[0xa5]=8;PTR(0)=NULL;capture("rebuild.bin",6);
    pair(3,4);capture("relink.bin",6);
    pair(0,1);pair(2,4);PTR(3)=NULL;capture("rewire.bin",6);
    for(i=0;i<1700;i++)create(i,134,0);
    for(i=0;i<850;i++)pair(i,1699-i);
    capture("full.bin",1700);
    free(game);return 0;
}
