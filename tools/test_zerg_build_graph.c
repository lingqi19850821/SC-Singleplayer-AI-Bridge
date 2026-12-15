/* Synthetic 1.05 button records. No live game reads or input. */
#include <windows.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static BYTE graph[65536][12], actor[256], allowed[228], button[12][20];
static DWORD flags[228];
static BYTE label[] = {0, 1, 'X', 0};
static const uintptr_t game = 0x400000u;
#define AT(addr) ((BYTE *)graph + ((addr) - 0x4f6e08u))
#define U8(addr) allowed[(addr) - 0x4fefe4u]
#define U32(addr) flags[((addr) - 0x6b0358u) / 4]
static int readable(BYTE *p, DWORD size) { return p != NULL; }
static BYTE *stage5_auto_label(DWORD id, int header) { return label+2; }
#include "button_types.h"
static int stage5_auto_add(ScapiPanelText *rows, BYTE **strings, DWORD *count,
                           ScapiPanelText row, BYTE *text) {
    rows[(*count)++] = row;
    return 1;
}
#include "build_graph.h"

static void menu(int id, int offset, int count) {
    *(DWORD *)graph[id] = count;
    *(BYTE **)(graph[id]+4) = button[offset];
}
static void option(int i, DWORD action, WORD arg) {
    *(DWORD *)(button[i]+8) = action;
    *(WORD *)(button[i]+14) = arg;
    *(WORD *)(button[i]+16) = 1;
}
static int observe(int kind, int expected) {
    ScapiPanelText rows[12];
    BYTE *strings[12];
    DWORD count=0, i;
    *(WORD *)(actor+0x94) = kind;
    if (!stage5_auto_builds(actor,rows,strings,&count)) return expected==-1;
    if (count!=expected) return 0;
    for (i=0;i<count;i++)
        if (rows[i].role!=3 || !allowed[rows[i].key]) return 0;
    return 1;
}
int main(void) {
    int i;
    WORD kinds[] = {131,143,149,142,139,135,141,138,134,140,136};
    memset(allowed,1,sizeof(allowed));
    menu(7,0,1); option(0,0x47ad80,106);
    if (!observe(7,1)) return 1;
    menu(64,0,1); option(0,0x47adc0,154);
    if (!observe(64,1)) return 2;
    puts("PASS Terran and Protoss");
    menu(41,0,1); option(0,0x4a17f0,236);
    menu(236,1,6); menu(239,7,5);
    for (i=0;i<11;i++) { flags[kinds[i]]=1; option(i+1,0x47ae20,kinds[i]); }
    if (!observe(41,6)) return 3;
    option(0,0x4a17f0,239);
    if (!observe(41,5)) return 4;
    allowed[141]=0;
    if (!observe(41,4)) return 5;
    memset(allowed,0,sizeof(allowed));
    if (!observe(41,0)) return 6;
    puts("PASS basic and advanced mutations, mission filtering");
    option(7,0x47ae20,228);
    if (!observe(41,-1)) return 7;
    option(7,0x47ae70,138);
    if (!observe(41,-1)) return 8;
    puts("PASS invalid type and unknown building callback rejected");
    return 0;
}
