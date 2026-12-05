#ifndef SCAPI_STAGE5_PLACEMENT_GRID_H
#define SCAPI_STAGE5_PLACEMENT_GRID_H
/* A bounded observation of the active placement cursor. The two byte planes
   contain one result per footprint origin and one lawful terrain sample per
   screen tile. Neither plane contains unit identities or map-wide data. */
#define S5_GRID_LIMIT (21*14)
enum { S5_GRID_BLACK=11,S5_GRID_EDGE,S5_GRID_UI,S5_GRID_STATIC,
       S5_GRID_VISIBLE_BLOCKER,S5_GRID_FOG,S5_GRID_REFINERY_EXCEPTION };
enum { S5_GRID_MASKED=0,S5_GRID_UNEXPLORED=1,S5_GRID_VISIBLE=2,S5_GRID_EXPLORED=3,
       S5_GRID_GROUND_BLOCKED=4,S5_GRID_CREEP=8 };
typedef struct S5PlacementGrid {
    DWORD magic,version,bytes,epoch,frame;
    LONG camera_x,camera_y;DWORD width,height,selection,target,tick;
    LONG left,top;DWORD columns,rows,main_width,main_height;
    LONG click_dx,click_dy;DWORD dual,addon_width,addon_height;LONG addon_dx,addon_dy;
    BYTE planes[2*S5_GRID_LIMIT];
} S5PlacementGrid;
static S5PlacementGrid placement_grid;
#ifndef S5_GRID_POINT_ON_SCREEN
#define S5_GRID_POINT_ON_SCREEN point_on_screen
#endif

/* Reuse only the already-qualified scene rows (vision, detection and camera).
   Visit each scene row once. Only nearby footprint origins are tested, using
   collision pixels restricted to tiles in actual current vision. */
static void s5_grid_overlap(const S5PlacementGrid *g,const BYTE *tiles,BYTE *blocked,
                            const short *shape,int w,int h,int left,int top,int right,int bottom) {
    int x,y,xx,yy,l,t,r,b,cx,cy,index;
    int x0=max(g->left,left/32-w+1),y0=max(g->top,top/32-h+1);
    int x1=min(g->left+(int)g->columns-1,right/32),y1=min(g->top+(int)g->rows-1,bottom/32);
    for(y=y0;y<=y1;++y)for(x=x0;x<=x1;++x) {
        index=(y-g->top)*g->columns+x-g->left;if(blocked[index])continue;
        cx=x*32+w*16;cy=y*32+h*16;
        l=max(x*32,max(cx-shape[0],left));t=max(y*32,max(cy-shape[1],top));
        r=min((x+w)*32-1,min(cx+shape[2],right));b=min((y+h)*32-1,min(cy+shape[3],bottom));
        if(l>r || t>b)continue;
        for(yy=t/32;yy<=b/32 && !blocked[index];++yy)for(xx=l/32;xx<=r/32;++xx)
            if((tiles[(yy-g->top)*g->columns+xx-g->left]&3u)==S5_GRID_VISIBLE){blocked[index]=1;break;}
    }
}
static void s5_grid_blockers(const S5PlacementGrid *g,const BYTE *tiles,BYTE *blocked,
                             BYTE *actor,int main,int kind) {
    DWORD i,u;int visible=0,fog=0;BYTE *sp=*(BYTE**)(actor+12);
    const short *main_shape=(short*)(AT(0x6af898)+main*8u),*addon_shape=(short*)(AT(0x6af898)+kind*8u);
    if(scene_epoch!=g->epoch || !scene_count || scene_count>1700)return;
    for(i=0;i<g->columns*g->rows;++i){u=tiles[i]&3u;visible|=u==S5_GRID_VISIBLE;fog|=u==S5_GRID_EXPLORED;}
    if(!visible || !fog)return;
    for(i=0;i<scene_count;++i) {
        const ScapiViewItem *item=&scene_view[i];const short *edge;int x,y,l,t,r,b;
        u=item->private_type;if(u>=228 || item->private_terrain_domain)continue;
        x=item->private_terrain_x;y=item->private_terrain_y;
        if(x<0 || y<0 || S5_GRID_POINT_ON_SCREEN(x,y)!=SC_OK)continue;
        if(u==*(WORD*)(actor+0x64) && item->private_owner==actor[0x4c] &&
           x==*(short*)(sp+20) && y==*(short*)(sp+22))continue;
        edge=(short*)(AT(0x6af898)+u*8u);
        l=max(g->camera_x,x-edge[0]);t=max(g->camera_y,y-edge[1]);
        r=min(g->camera_x+(int)g->width-1,x+edge[2]);b=min(g->camera_y+(int)g->height-1,y+edge[3]);
        if(l>r || t>b)continue;
        /* A refinery's geyser is the intended target. Addon placement may
           move mobile units away, so only grounded structures count as blockers here. */
        if(u!=188 || (main!=110 && main!=149 && main!=157))
            s5_grid_overlap(g,tiles,blocked,main_shape,g->main_width/32,g->main_height/32,l,t,r,b);
        if(g->dual && (U32(0x6b0358+4*u)&1u))
            s5_grid_overlap(g,tiles,blocked+S5_GRID_LIMIT,addon_shape,g->addon_width/32,g->addon_height/32,l,t,r,b);
    }
}

static DWORD s5_grid_tiles(S5PlacementGrid *g,BYTE *tiles,BYTE *clip) {
    DWORD x,y,flags,mask=U32(0x65098c),explored=U32(0x650990);
    if(!mask || !explored)return SC_UNINITIALIZED;
    for(y=0;y<g->rows;++y)for(x=0;x<g->columns;++x) {
        DWORD i=y*g->columns+x,r;int px=(g->left+x)*32,py=(g->top+y)*32;
        if(px<g->camera_x || py<g->camera_y || px+32>g->camera_x+(int)g->width ||
           py+32>g->camera_y+(int)g->height){clip[i]=S5_GRID_EDGE;continue;}
        r=S5_GRID_POINT_ON_SCREEN(px,py);if(!r)r=S5_GRID_POINT_ON_SCREEN(px+31,py);
        if(!r)r=S5_GRID_POINT_ON_SCREEN(px,py+31);if(!r)r=S5_GRID_POINT_ON_SCREEN(px+31,py+31);
        if(r==SC_UI_BLOCKED){clip[i]=S5_GRID_UI;continue;}
        if(r)return r;
        r=s5_tile_flags(px/32,py/32,&flags);if(r)return r;
        if(flags&explored){tiles[i]=S5_GRID_UNEXPLORED;continue;}
        tiles[i]=(flags&mask)?S5_GRID_EXPLORED:S5_GRID_VISIBLE;
        /* Same fixed-ground and renderer's last-seen creep bits as terrain_view.
           Never inspect live occupancy/power/unit state for a fogged tile. */
        if(flags&0x20800000u)tiles[i]|=S5_GRID_GROUND_BLOCKED;
        if(flags&0x40400000u)tiles[i]|=S5_GRID_CREEP;
    }
    return SC_OK;
}

static int s5_grid_footprint(const S5PlacementGrid *g,const BYTE *tiles,const BYTE *clip,
                             const BYTE *obstacles,int x,int y,int w,int h,int kind,int mixed) {
    int xx,yy,fog=0,blocked=0;
    if(x<g->left || y<g->top || x+w>g->left+(int)g->columns ||
       y+h>g->top+(int)g->rows)return S5_GRID_EDGE;
    for(yy=y;yy<y+h;++yy)for(xx=x;xx<x+w;++xx) {
        int i=(yy-g->top)*g->columns+xx-g->left;
        if(clip[i])return clip[i];
        if((tiles[i]&3u)==S5_GRID_UNEXPLORED)return S5_GRID_BLACK;
        if((tiles[i]&3u)==S5_GRID_EXPLORED)fog=1;
        if(tiles[i]&S5_GRID_GROUND_BLOCKED)blocked=1;
    }
    if(!fog && !mixed)return 0;
    /* A refinery can replace a geyser even on otherwise unsuitable ground.
       Only the host's pre-existing lawful record at the exact center may
       qualify this exception. Do not look for a hidden current geyser. */
    if(blocked && kind!=110 && kind!=149 && kind!=157)return S5_GRID_STATIC;
    if(obstacles[(y-g->top)*g->columns+x-g->left])return S5_GRID_VISIBLE_BLOCKER;
    if(blocked)return S5_GRID_REFINERY_EXCEPTION;
    return fog?S5_GRID_FOG:0;
}

static DWORD stage5_placement_grid_request(void) {
    S5PlacementGrid fresh={0};BYTE clip[S5_GRID_LIMIT]={0},obstacles[2*S5_GRID_LIMIT]={0},*tiles,*actor,backup[96];
    DWORD r,signature[5],queue,serial=SCAPI_State.placement_serial,owner,n,i,reason;
    int kind,main,dx,dy,w,h,mw,mh,x,y,ax,ay,click_x,click_y,first,second;
    if(SCAPI_State.x || SCAPI_State.y || SCAPI_State.y2)return SC_BAD_ARGUMENT;
    r=stage5_owned_selection(1,&actor);if(r)return r;
    if(SCAPI_State.expected_target_serial!=SCAPI_State.target_serial ||
       SCAPI_State.queued_order!=stage5_pending_queued_order)return SC_STALE_COMMAND;
    r=s5_placement_geometry(&kind,&main,&dx,&dy,&w,&h,&mw,&mh);if(r)return r;
    stage5_mode_signature(signature);
    if(stage5_pending_mode!=3 || !SCAPI_State.target_serial ||
       stage5_pending_epoch!=SCAPI_State.epoch || stage5_pending_selection!=SCAPI_State.selection_generation ||
       memcmp(signature,stage5_pending_signature,sizeof(signature)))return SC_STALE_COMMAND;
    owner=U8(0x653a2c);
    if(owner>=12 || owner!=actor[0x4c] || *(BYTE**)AT(0x68d2f8)!=actor)return SC_STALE_SELECTION;
    if((serial&1u) || serial>=0xfffffffeu || !SCAPI_State.width_tiles || !SCAPI_State.height_tiles ||
       SCAPI_State.width_tiles>256u || SCAPI_State.height_tiles>256u)return SC_INCOMPATIBLE_STATE;
    fresh.camera_x=SCAPI_State.camera_x;fresh.camera_y=SCAPI_State.camera_y;
    fresh.width=SCAPI_State.width_tiles*32-SCAPI_State.camera_max_x;
    fresh.height=SCAPI_State.height_tiles*32-SCAPI_State.camera_max_y;
    if(!fresh.width || fresh.width>640 || !fresh.height || fresh.height>400 ||
       fresh.camera_x<0 || fresh.camera_y<0 || (DWORD)fresh.camera_x>SCAPI_State.camera_max_x ||
       (DWORD)fresh.camera_y>SCAPI_State.camera_max_y)return SC_INCOMPATIBLE_STATE;
    fresh.left=fresh.camera_x/32;fresh.top=fresh.camera_y/32;
    fresh.columns=(fresh.camera_x+fresh.width-1)/32-fresh.left+1;
    fresh.rows=(fresh.camera_y+fresh.height-1)/32-fresh.top+1;
    if(fresh.columns>21 || fresh.rows>14)return SC_INCOMPATIBLE_STATE;
    n=fresh.columns*fresh.rows;tiles=fresh.planes+n;
    fresh.magic=0x31475053u;fresh.version=1;fresh.bytes=25*4+2*n;
    fresh.epoch=SCAPI_State.epoch;fresh.frame=SCAPI_State.raw_counter;fresh.tick=real_tick();
    fresh.selection=SCAPI_State.selection_generation;fresh.target=SCAPI_State.target_serial;
    fresh.dual=U32(0x653a28)!=0;fresh.main_width=mw*32;fresh.main_height=mh*32;
    if(fresh.dual){fresh.addon_width=w*32;fresh.addon_height=h*32;fresh.addon_dx=dx;fresh.addon_dy=dy;}
    fresh.click_dx=fresh.camera_x-32*(int)U16(0x4fef38)+dx;
    fresh.click_dy=fresh.camera_y-32*(int)U16(0x4fef3a)+dy;
    r=s5_grid_tiles(&fresh,tiles,clip);if(r)return r;
    s5_grid_blockers(&fresh,tiles,obstacles,actor,main,kind);
    queue=U32(0x650ce0);memcpy(backup,AT(0x653950),sizeof(backup));
    for(i=0;i<n;++i) {
        x=fresh.left+i%fresh.columns;y=fresh.top+i/fresh.columns;ax=x+dx/32;ay=y+dy/32;
        first=s5_grid_footprint(&fresh,tiles,clip,obstacles,x,y,mw,mh,main,0);
        second=fresh.dual?s5_grid_footprint(&fresh,tiles,clip,obstacles+S5_GRID_LIMIT,ax,ay,w,h,kind,0):0;
        if(first>=S5_GRID_FOG && fresh.dual && !second)
            second=s5_grid_footprint(&fresh,tiles,clip,obstacles+S5_GRID_LIMIT,ax,ay,w,h,kind,1);
        if(second>=S5_GRID_FOG && !first)
            first=s5_grid_footprint(&fresh,tiles,clip,obstacles,x,y,mw,mh,main,1);
        if(first && first<S5_GRID_FOG){fresh.planes[i]=(BYTE)first;continue;}
        if(second && second<S5_GRID_FOG){fresh.planes[i]=(BYTE)second;continue;}
        click_x=x*32+fresh.click_dx;click_y=y*32+fresh.click_dy;
        r=S5_GRID_POINT_ON_SCREEN(click_x,click_y);
        if(r==SC_UI_BLOCKED || r==SC_NOT_ON_SCREEN) {
            fresh.planes[i]=r==SC_UI_BLOCKED?S5_GRID_UI:S5_GRID_EDGE;r=SC_OK;continue;
        }
        if(r)break;
        /* A mixed dual footprint must never send its unseen companion through
           an engine callback. The two-footprint oracle stays visible-only. */
        if(first>=S5_GRID_FOG || second>=S5_GRID_FOG){fresh.planes[i]=(BYTE)max(first,second);continue;}
        reason=((S5PlacementFn)AT(0x40ce10))(actor,owner,ax,ay,kind,1,1,0);
        if(!reason && fresh.dual)reason=((S5PlacementFn)AT(0x40ce10))(actor,owner,x,y,main,0,1,0);
        if(reason>10){r=SC_INCOMPATIBLE_STATE;break;}
        if(U32(0x650ce0)!=queue){r=SC_QUEUE_UNCONFIRMED;break;}
        fresh.planes[i]=(BYTE)reason;
    }
    memcpy(AT(0x653950),backup,sizeof(backup));
    if(U32(0x650ce0)!=queue)return SC_QUEUE_UNCONFIRMED;
    if(r)return r;
    SCAPI_State.placement_serial=serial+1;memcpy(&placement_grid,&fresh,fresh.bytes);
    SCAPI_State.placement_address=(DWORD)(uintptr_t)&placement_grid;
    SCAPI_State.placement_bytes=fresh.bytes;SCAPI_State.placement_serial=serial+2;
    return SC_OK;
}
#endif
