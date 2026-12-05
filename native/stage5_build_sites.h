#ifndef SCAPI_STAGE5_BUILD_SITES_H
#define SCAPI_STAGE5_BUILD_SITES_H
/* Typed placement starts for the selected builder's observed build menu, or
   for the selected airborne building's active Land preview. The domain is
   only the target renderer's current viewport. No whole-map search occurs.
   40CE10 is the existing 1.05 placement evaluator: its branches include
   refinery/geyser, creep, psi, actor reachability and resource spacing.
   No current hidden geometry/blocker query is made for an explored fog site. */
typedef struct S5BuildSiteRow {
    DWORD type,width,height,name_offset,name_length;
    BYTE outcomes[296]; /* 21*14 cells, rounded to DWORD; 254=fog,255=unknown */
} S5BuildSiteRow;
typedef struct S5BuildSites {
    DWORD magic,version,bytes,epoch,frame;
    LONG camera_x,camera_y;
    DWORD width_px,height_px,selection_generation,builder_type,count;
    LONG tile_left,tile_top;
    DWORD columns,rows,tick,ready;
    /* Version 2 adds S5LandSites here. Both layouts then have
       S5BuildSiteRow[count] followed by the observed building labels. */
} S5BuildSites;
typedef struct S5LandSites {
    DWORD target_serial;
    LONG click_offset_x,click_offset_y; /* world tile origin -> native click */
} S5LandSites;
typedef struct S5SiteOption {
    DWORD kind,length;
    const BYTE *name;
} S5SiteOption;
static S5BuildSites *stage5_build_sites;
/* Exact comparisons avoid hash collisions becoming stale executable advice.
   Only already lawful scene positions/own building overview enter this stamp.
   No hidden unit list or current fog creep/blocker scan is introduced. */
typedef struct S5BuildSitesStamp {
    DWORD epoch,selection,started,completion,event_sequence,event_generation;
    LONG camera_x,camera_y;
    DWORD width,height,map_width,map_height,actor_position,actor_incarnation,actor_status,own_count,ground_count;
    S5LandSites land;
    DWORD tiles[294],rules[228][3],own_buildings[1700][5],ground[1700][5];
} S5BuildSitesStamp;
static S5BuildSitesStamp stage5_sites_stamp,stage5_sites_fresh_stamp;
static int stage5_sites_stamp_valid;
static int stage5_sites_semantic_stamp(BYTE *actor,DWORD completion,const S5LandSites *land,
                                     const S5SiteOption *options,DWORD count,
                                     int left,int top,int right,int bottom) {
    S5BuildSitesStamp *s=&stage5_sites_fresh_stamp;DWORD i,n=0,flags,mask=U32(0x65098c),explored=U32(0x650990);
    int x,y;
    if(!SCAPI_State.events_enabled || !event_stream || event_stream->flags || event_stream->lost ||
       event_stream->epoch!=SCAPI_State.epoch || !SCAPI_State.own_serial || (SCAPI_State.own_serial&1) ||
       SCAPI_State.own_count>1700 || scene_epoch!=SCAPI_State.epoch || scene_count>1700)return 0;
    memset(s,0,sizeof(*s));s->epoch=SCAPI_State.epoch;s->selection=SCAPI_State.selection_generation;
    s->started=SCAPI_State.details_started_tick;s->completion=completion;
    if(land)s->land=*land;
    s->event_sequence=event_stream->write_seq;s->event_generation=SCAPI_State.events_generation;
    s->camera_x=SCAPI_State.camera_x;s->camera_y=SCAPI_State.camera_y;
    s->map_width=SCAPI_State.width_tiles;s->map_height=SCAPI_State.height_tiles;
    s->width=SCAPI_State.width_tiles*32-SCAPI_State.camera_max_x;
    s->height=SCAPI_State.height_tiles*32-SCAPI_State.camera_max_y;
    s->actor_position=*(DWORD*)(*(BYTE**)(actor+12)+20);
    s->actor_incarnation=actor[0xa5];s->actor_status=*(DWORD*)(actor+0xdc)&0x65u;
    for(y=top;y<=bottom;++y)for(x=left;x<=right;++x) {
        s->tiles[n]=0xffffffffu;
        if(s5_footprint_gate(x,y,1,1)==SC_OK && s5_tile_flags(x,y,&flags)==SC_OK)
            s->tiles[n]=(flags&mask)?flags&(mask|explored):flags;
        ++n;
    }
    for(i=0;i<count;++i) {
        DWORD kind=options[i].kind;
        s->rules[kind][0]=U32(0x6b0358+4*kind);s->rules[kind][1]=U32(0x6ae968+4*kind);
        s->rules[kind][2]=U8(0x4fefe4+228u*actor[0x4c]+kind);
    }
    for(i=0;i<SCAPI_State.own_count;++i)if(stage5_own_items[i].flags&S5_OWN_BUILDING) {
        ScapiOwnOverviewItem *item=&stage5_own_items[i];DWORD *row=s->own_buildings[s->own_count++];
        row[0]=item->identity;row[1]=item->type;row[2]=item->flags;
        row[3]=item->x;row[4]=item->y;
    }
    for(i=0;i<scene_count;++i)if(!scene_view[i].private_terrain_domain) {
        ScapiViewItem *item=&scene_view[i];DWORD *row=s->ground[s->ground_count++];
        row[0]=item->flags>>5;row[1]=item->private_type;row[2]=item->x;row[3]=item->y;row[4]=item->private_owner;
    }
    return 1;
}
static int stage5_sites_obvious_terrain_block(int x,int y,int w,int h,DWORD kind) {
    int xx,yy;DWORD flags;
    /* Exact target4246C0 refinery classification. Geysers are an exception to
       ordinary buildable ground and must always reach the native evaluator. */
    if(kind==0x6e || kind==0x9d || kind==0x95)return 0;
    for(yy=y;yy<y+h;++yy)for(xx=x;xx<x+w;++xx)
        if(s5_tile_flags(xx,yy,&flags)!=SC_OK || (flags&0x20800000u))return 1;
    return 0;
}

static DWORD stage5_build_sites_request(void) {
    BYTE *actor,*text,backup[96],kinds[228]={0};
    ScapiAutoPanel *completed=stage5_auto_panel;ScapiPanelText *texts;
    S5SiteOption options[228];S5LandSites land;
    S5BuildSites *fresh;S5BuildSiteRow *rows;DWORD r,n=0,total,i,q,serial,kind,ready;
    int width,height,left,top,right,bottom,x,y,w,h,landing,cacheable=0;
    r=s5_terrain_ready();if(r)return r;
    r=stage5_owned_selection(1,&actor);if(r)return r;
    kind=*(WORD*)(actor+0x64);
    if(actor[0x4c]>=12 || kind>=228)return SC_INCOMPATIBLE_STATE;
    width=SCAPI_State.width_tiles*32-SCAPI_State.camera_max_x;
    height=SCAPI_State.height_tiles*32-SCAPI_State.camera_max_y;
    if(width<1 || width>640 || height<1 || height>400)return SC_INCOMPATIBLE_STATE;
    left=SCAPI_State.camera_x/32;top=SCAPI_State.camera_y/32;
    right=(SCAPI_State.camera_x+width-1)/32;bottom=(SCAPI_State.camera_y+height-1)/32;
    if(right-left+1>21 || bottom-top+1>14)return SC_INCOMPATIBLE_STATE;
    /* A flying building placing its own single footprint is the game's Land
       preview. Worker construction and combined parent+Addon stay on their
       own paths. A remembered Land button cannot establish an active ticket. */
    landing=stage5_mode()==3 && !U32(0x653a28) && U16(0x653a3a)==kind &&
            (U32(0x6b0358+4*kind)&1u) && (*(DWORD*)(actor+0xdc)&4u);
    total=sizeof(S5BuildSites);
    if(landing) {
        DWORD signature[5];
        if(*(BYTE**)AT(0x68d2f8)!=actor || U8(0x653a2c)!=actor[0x4c])return SC_STALE_SELECTION;
        stage5_mode_signature(signature);
        if(stage5_pending_mode!=3 || !SCAPI_State.target_serial ||
           stage5_pending_selection!=SCAPI_State.selection_generation || stage5_pending_epoch!=SCAPI_State.epoch ||
           memcmp(signature,stage5_pending_signature,sizeof(signature)))return SC_STALE_COMMAND;
        land.target_serial=SCAPI_State.target_serial;
        land.click_offset_x=SCAPI_State.camera_x-32*(int)U16(0x4fef38);
        land.click_offset_y=SCAPI_State.camera_y-32*(int)U16(0x4fef3a);
        total+=sizeof(land);
        ready=s5_terrain_dwelled()?1:0;
        if(ready) {
            BYTE *name=(BYTE*)((UnitNameFn)AT(0x425390))(kind);
            if(!stage5_auto_string(name,&options[0].length) || options[0].length<2)return SC_INCOMPATIBLE_STATE;
            options[0].kind=kind;options[0].name=name;n=1;
        }
    } else {
        /* Ordinary construction still requires the completed selected-panel
           interval. Reading the query never opens a menu or starts placement. */
        r=SCAPI_State.details_ready && s5_terrain_dwelled() && completed &&
          completed->panel.epoch==SCAPI_State.epoch &&
          completed->panel.selection_generation==SCAPI_State.selection_generation &&
          completed->panel.details_started_tick==SCAPI_State.details_started_tick &&
          completed->panel.panel_type==kind && completed->panel.panel_owned && !SCAPI_State.auto_panel_fault;
        ready=!r?0:completed->profiles[5]==1?1:2;
        if(r && completed->text_count>240)return SC_INCOMPATIBLE_STATE;
        if(ready==1) {
            texts=(ScapiPanelText*)(completed+1);
            for(i=0;i<completed->text_count;++i)if(texts[i].role==3) {
                ScapiPanelText *item=&texts[i];
                if(item->key>=228 || kinds[item->key] || !item->length ||
                   item->offset>completed->bytes || item->length>completed->bytes-item->offset ||
                   ((BYTE*)completed)[item->offset+item->length-1])return SC_INCOMPATIBLE_STATE;
                kinds[item->key]=1;options[n].kind=item->key;options[n].length=item->length;
                options[n++].name=(BYTE*)completed+item->offset;
            }
        }
    }
    for(i=0;i<n;++i) {
        if(total>0xffffffffu-sizeof(S5BuildSiteRow) ||
           options[i].length>0xffffffffu-sizeof(S5BuildSiteRow)-total)return SC_INCOMPATIBLE_STATE;
        total+=sizeof(S5BuildSiteRow)+options[i].length;
    }
    if(ready==1) {
        cacheable=stage5_sites_semantic_stamp(actor,landing?0:completed->sequence,landing?&land:NULL,
                                             options,n,left,top,right,bottom);
        if(cacheable && stage5_sites_stamp_valid && stage5_build_sites &&
           !memcmp(&stage5_sites_stamp,&stage5_sites_fresh_stamp,sizeof(stage5_sites_stamp)))return SC_OK;
    }
    stage5_sites_stamp_valid=0;
    fresh=(S5BuildSites*)HeapAlloc(GetProcessHeap(),HEAP_ZERO_MEMORY,total);
    if(!fresh)return SC_UNINITIALIZED;
    fresh->magic=0x31534253u;fresh->version=landing?2:1;fresh->bytes=total;
    fresh->epoch=SCAPI_State.epoch;fresh->frame=SCAPI_State.raw_counter;
    fresh->camera_x=SCAPI_State.camera_x;fresh->camera_y=SCAPI_State.camera_y;
    fresh->width_px=width;fresh->height_px=height;
    fresh->selection_generation=SCAPI_State.selection_generation;
    fresh->builder_type=kind;fresh->count=n;
    fresh->tile_left=left;fresh->tile_top=top;
    fresh->columns=right-left+1;fresh->rows=bottom-top+1;fresh->tick=real_tick();
    fresh->ready=ready;
    rows=(S5BuildSiteRow*)(fresh+1);
    if(landing){memcpy(rows,&land,sizeof(land));rows=(S5BuildSiteRow*)((BYTE*)rows+sizeof(land));}
    text=(BYTE*)(rows+n);
    q=U32(0x650ce0);memcpy(backup,AT(0x653950),96);
    for(i=0;i<n;++i) {
        const S5SiteOption *item=&options[i];S5BuildSiteRow *row=&rows[i];DWORD kind=item->kind;
        int px=(short)U16(0x6ae968+4*kind),py=(short)U16(0x6ae96a+4*kind);
        if(px<=0 || py<=0 || px%32 || py%32 || px>6*32 || py>8*32)goto invalid;
        w=px/32;h=py/32;row->type=kind;row->width=px;row->height=py;
        row->name_offset=(DWORD)(text-(BYTE*)fresh);row->name_length=item->length;
        memcpy(text,item->name,item->length);text+=item->length;
        memset(row->outcomes,255,sizeof(row->outcomes));
        for(y=top;y<=bottom;++y)for(x=left;x<=right;++x) {
            DWORD index=(y-top)*fresh->columns+x-left,reason;
            if(s5_footprint_gate(x,y,w,h)!=SC_OK)continue;
            if(landing) {
                int cx=x*32+land.click_offset_x,cy=y*32+land.click_offset_y;
                if(point_on_map(cx,cy)!=SC_OK || point_on_screen(cx,cy)!=SC_OK)continue;
            }
            if(s5_footprint_visible_gate(x,y,w,h)!=SC_OK){row->outcomes[index]=254;continue;}
            if(!landing && stage5_sites_obvious_terrain_block(x,y,w,h,kind)){row->outcomes[index]=4;continue;}
            reason=((S5PlacementFn)AT(0x40ce10))(actor,actor[0x4c],x,y,kind,1,1,0);
            if(reason>10 || U32(0x650ce0)!=q)goto invalid;
            row->outcomes[index]=(BYTE)reason;
        }
    }
    memcpy(AT(0x653950),backup,96);
    if(U32(0x650ce0)!=q){HeapFree(GetProcessHeap(),0,fresh);return SC_QUEUE_UNCONFIRMED;}
    serial=SCAPI_State.build_sites_serial;
    if(serial>=0xfffffffeu){HeapFree(GetProcessHeap(),0,fresh);return SC_INCOMPATIBLE_STATE;}
    InterlockedIncrement((LONG*)&SCAPI_State.build_sites_serial);
    if(stage5_build_sites)HeapFree(GetProcessHeap(),0,stage5_build_sites);
    stage5_build_sites=fresh;
    SCAPI_State.build_sites_address=(DWORD)(uintptr_t)fresh;
    SCAPI_State.build_sites_bytes=total;
    InterlockedIncrement((LONG*)&SCAPI_State.build_sites_serial);
    stage5_sites_stamp_valid=cacheable;
    if(cacheable)memcpy(&stage5_sites_stamp,&stage5_sites_fresh_stamp,sizeof(stage5_sites_stamp));
    return SC_OK;
invalid:
    memcpy(AT(0x653950),backup,96);HeapFree(GetProcessHeap(),0,fresh);
    return U32(0x650ce0)==q?SC_INCOMPATIBLE_STATE:SC_QUEUE_UNCONFIRMED;
}
#endif
