#ifndef SCAPI_STAGE4_VISIBLE_EFFECTS_H
#define SCAPI_STAGE4_VISIBLE_EFFECTS_H

/* Observe-view only. Use the game's current drawing lists, independent of
   hit testing, projectile ownership, targets and hidden spell durations. */
enum { S4_FX_SPRITES=2500, S4_FX_SWARM=1, S4_FX_STORM=2, S4_FX_RECALL=3 };
typedef struct ScapiEffectBounds {
    DWORD kind;
    LONG left,top,right,bottom;
} ScapiEffectBounds;
typedef struct ScapiEffectTable {
    DWORD magic,epoch,serial,camera_x,camera_y,count;
    ScapiEffectBounds rows[S4_FX_SPRITES];
} ScapiEffectTable;
__declspec(dllexport) ScapiEffectTable SCAPI_VisibleEffectsV1;

/* Independent optional export: old ABI 27 readers still see just spell areas.
   One row per drawn sprite, even for identical, overlapping remains. */
typedef struct ScapiGroundRemains {
    DWORD kind;
    LONG x,y;
} ScapiGroundRemains;
typedef struct ScapiGroundRemainsTable {
    DWORD magic,epoch,serial,camera_x,camera_y,count;
    ScapiGroundRemains rows[S4_FX_SPRITES];
} ScapiGroundRemainsTable;
__declspec(dllexport) ScapiGroundRemainsTable SCAPI_GroundRemainsV1;

/* 1.05 persistent ground artwork only. Index by sprite, then match the
   primary image as well as the loaded sprites.dat mapping. A death animation
   of the original actor, debris or an attached overlay cannot qualify.
   Collapse shared bodies and rubble to their appearance before publication. */
static const struct { WORD image,kind; } s4_remains[]={
    [134]={7,1}, [139]={16,2}, [141]={20,3}, [143]={24,4},
    [147]={32,5}, [150]={37,6}, [158]={53,7}, [160]={57,8},
    [192]={124,9}, [230]={230,10}, [236]={241,11},
    [484]={920,12}, [490]={946,13},
    [186]={110,14}, [223]={216,14}, [273]={335,14},
    [187]={111,15}, [224]={217,15}, [274]={336,15}
};

typedef struct S4EffectView {
    DWORD mask,width,height;
    const DWORD *tiles;
} S4EffectView;

static int stage4_effect_view(S4EffectView *view) {
    view->mask=U32(0x65098c);
    view->width=SCAPI_State.width_tiles;
    view->height=SCAPI_State.height_tiles;
    view->tiles=(const DWORD*)(uintptr_t)SCAPI_State.tile_pointer;
    return view->mask && view->mask<=255 && view->width && view->width<=256 &&
        view->height && view->height<=256 &&
        readable(view->tiles,view->width*view->height*4u);
}
static int stage4_effect_pixel(const S4EffectView *view,int x,int y) {
    return (DWORD)x<view->width*32u && (DWORD)y<view->height*32u &&
        !(view->tiles[(y/32)*view->width+x/32]&view->mask) &&
        point_on_screen(x,y)==SC_OK;
}

/* Include only the extreme legal pixels of an opaque run. There may be
   holes inside the resulting visual box. It is not a damage footprint. */
static int stage4_effect_run(const S4EffectView *view,ScapiEffectBounds *out,
                             int x,int last,int y,int *ax,int *ay) {
    if(y>=out->top && y<=out->bottom && x>=out->left && last<=out->right)return 0;
    while(x<=last && !stage4_effect_pixel(view,x,y))++x;
    if(x>last)return 0;
    if(ax) {
        *ax=x;*ay=y;return 1;
    }
    while(last>x && last>out->right && !stage4_effect_pixel(view,last,y))--last;
    if(x<out->left)out->left=x;
    if(y<out->top)out->top=y;
    if(last>out->right)out->right=last;
    out->bottom=y;
    return 0;
}

/* 1.05 40A040 computes frame origin and clipping, 4102F0 draws the clipped
   rectangle. 40BBA0..40BC61 confirms the loaded GRP row offsets, mirror
   flag and three RLE run formats. Never use the nominal GRP canvas, unit
   collision box or a fixed radius, including on a partially visible frame. */
static int stage4_effect_pixels(const S4EffectView *view,BYTE *image,
                                ScapiEffectBounds *out,int *ax,int *ay) {
    BYTE *grp,*frame,*lines;
    int ox,oy,cx,cy,w,h,fw,fh,y,flip;
    DWORD index,limit=0;
    if(!stage4_image_visible(image) || !readable(image,0x40))return 0;
    ox=*(short*)(image+0x1c);oy=*(short*)(image+0x1e);
    cx=*(short*)(image+0x24);cy=*(short*)(image+0x26);
    w=*(short*)(image+0x28);h=*(short*)(image+0x2a);
    if(cx<0 || cy<0 || ox+cx-SCAPI_State.camera_x!=*(short*)(image+0x20) ||
       oy+cy-SCAPI_State.camera_y!=*(short*)(image+0x22))return 0;
    grp=*(BYTE**)(image+0x2c);index=*(WORD*)(image+0x1a);
    if(!readable(grp,6) || index>=*(WORD*)grp ||
       !readable(grp,6+(index+1)*8))return 0;
    frame=grp+6+index*8;fw=frame[2];fh=frame[3];lines=*(BYTE**)(frame+4);
    if(cx+w>fw || cy+h>fh || !readable(lines,fh*2u))return 0;
    for(y=cy;y<cy+h;++y) {
        DWORD offset=*(WORD*)(lines+2*y);
        if(offset<(DWORD)fh*2u)return 0;
        if(offset>limit)limit=offset;
    }
    /* One control byte and at most one payload byte per source pixel.
       At a page boundary validate just the bytes actually consumed. */
    limit+=2u*fw;
    if((uintptr_t)lines+limit<(uintptr_t)lines)return 0;
    if(!readable(lines,limit))limit=0;
    flip=!!(image[0xc]&2);
    out->left=out->top=0x7fffffff;out->right=out->bottom=-1;
    for(y=cy;y<cy+h;++y) {
        int p=0;
        BYTE *src=lines+*(WORD*)(lines+2*y);
        while(p<fw) {
            int code,n,l,r;
            if(!limit && !readable(src,1))return 0;
            code=*src++;
            n=code&((code&128)?127:63);
            if(!n || p+n>fw)return 0;
            if(!(code&128)) {
                if(!limit && !readable(src,(code&64)?1:n))return 0;
                l=flip?fw-p-n:p;r=l+n-1;
                if(l<cx)l=cx;
                if(r>=cx+w)r=cx+w-1;
                if(l<=r && stage4_effect_run(view,out,ox+l,ox+r,oy+y,ax,ay))return 1;
                src+=(code&64)?1:n;
            }
            p+=n;
        }
    }
    return out->right>=0;
}

static int stage4_has_effect_pixel(BYTE *image) {
    S4EffectView view;ScapiEffectBounds bounds;int x,y;
    return stage4_effect_view(&view) &&
        stage4_effect_pixels(&view,image,&bounds,&x,&y);
}

/* 4105B6..C8 paints tail to head. A primary pointer by itself does not
   establish that the image is still in that list during teardown. */
static int stage4_primary_drawn(BYTE *sp,BYTE *primary) {
    BYTE *im=*(BYTE**)(sp+0x20);
    DWORD steps=0;
    while(im) {
        if(++steps>5220u || !stage4_sprite_chain_image_ok(im,sp))return 0;
        if(im==primary)return 1;
        im=*(BYTE**)im;
    }
    return 0;
}

/* 4C114C..52 maps type 85 to skip (4C120C). Type 73 reaches the normal
   branch. Only the passive observation path may use this visual anchor. */
static int stage4_scarab_anchor(BYTE *sp,int *x,int *y) {
    S4EffectView view;ScapiEffectBounds bounds;
    BYTE *image=*(BYTE**)(sp+0x18);
    if(*(WORD*)(sp+8)!=0xc8 || (sp[14]&0x20) ||
       !stage4_primary_drawn(sp,image) || *(WORD*)(image+8)!=0x93 ||
       image[0x16]==1 || !stage4_effect_view(&view) || !(sp[12]&view.mask))return 0;
    return stage4_effect_pixels(&view,image,&bounds,x,y);
}

static void stage4_effect_snapshot(void) {
    ScapiEffectTable *table=&SCAPI_VisibleEffectsV1;
    ScapiGroundRemainsTable *ground=&SCAPI_GroundRemainsV1;
    S4EffectView view;
    BYTE *pool=AT(0x587ee0),**heads=(BYTE**)AT(0x59e080);
    DWORD i,visited=0;
    table->magic=0;table->count=0;
    table->epoch=SCAPI_State.epoch;table->serial=SCAPI_State.view_serial;
    table->camera_x=SCAPI_State.camera_x;table->camera_y=SCAPI_State.camera_y;
    ground->magic=0;ground->count=0;
    ground->epoch=table->epoch;ground->serial=table->serial;
    ground->camera_x=table->camera_x;ground->camera_y=table->camera_y;
    /* 410440 walks these active sprite chains by map row and visibility.
       4121B3..B8: 2500 sprites, stride 0x24. An inactive pool slot can
       retain a former sprite ID, so never use a pool scan as evidence. */
    if(!stage4_effect_view(&view) || !readable(pool,S4_FX_SPRITES*0x24u) ||
       !readable(heads,256*4u))return;
    for(i=0;i<view.height;++i) {
        BYTE *sp;
        for(sp=heads[i];sp;sp=*(BYTE**)(sp+4)) {
            BYTE *image;
            DWORD id,expected,kind=0,offset=(DWORD)((uintptr_t)sp-(uintptr_t)pool);
            ScapiEffectBounds *row;
            if(offset>=S4_FX_SPRITES*0x24u || offset%0x24u || ++visited>S4_FX_SPRITES)return;
            if(!(sp[12]&view.mask) || (sp[14]&0x20))continue;
            /* 1.05 sprite -> image -> GRP. Both Recall creation sites
               (42DB3F and 42D9F9) use 17B -> 187 -> thingy\recall.grp.
               Only the visible graphic distinguishes this effect. Never
               infer which end, a caster, or a successful transfer. */
            id=*(WORD*)(sp+8);
            if(id==0x11e){expected=0x151;kind=S4_FX_SWARM;}
            else if(id==0x153){expected=0x20d;kind=S4_FX_STORM;}
            else if(id==0x17b){expected=0x187;kind=S4_FX_RECALL;}
            else if(id<sizeof(s4_remains)/sizeof(s4_remains[0]) && s4_remains[id].kind)
                expected=s4_remains[id].image;
            else continue;
            image=*(BYTE**)(sp+0x18);
            if(!stage4_primary_drawn(sp,image) || *(WORD*)(image+8)!=expected ||
               expected!=U16(0x68be88+2u*id))continue;
            if(!kind) {
                ScapiEffectBounds bounds;
                ScapiGroundRemains *remains=ground->rows+ground->count;
                int x,y,cx=*(short*)(sp+20),cy=*(short*)(sp+22);
                if(!stage4_effect_pixels(&view,image,&bounds,&x,&y))continue;
                /* A decay frame can change shape without moving the sprite.
                   Keep its legal anchor stable. At an obscured edge disclose
                   only a currently visible opaque pixel. */
                if(stage4_effect_pixel(&view,cx,cy)){x=cx;y=cy;}
                remains->kind=s4_remains[id].kind;
                remains->x=x;remains->y=y;++ground->count;
                continue;
            }
            row=table->rows+table->count;
            if(!stage4_effect_pixels(&view,image,row,NULL,NULL))continue;
            row->kind=kind;++table->count;
        }
    }
    table->magic=0x31454653u;
    ground->magic=0x31524753u;
}
#endif
