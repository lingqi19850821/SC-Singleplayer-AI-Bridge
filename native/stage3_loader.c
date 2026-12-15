/* 32-bit bounded loader bound to the host-selected 1.05 StarCraft.exe exact
   path plus the compile-time DLL allowlist. No arbitrary process or remote
   function endpoint. System export addresses are rebased from the owning module. */
#include <windows.h>
#include <stdio.h>
#include <wchar.h>
#include "stage3_protocol.h"
/* Modified 2026-11-16: standalone v49/v50 builds require an exact DLL path. */
#ifndef SCAPI_STAGE5_DLL_PATH
#error Define SCAPI_STAGE5_DLL_PATH through tools/build_native.py
#endif
#if !defined(SCAPI_STAGE5) || defined(SCAPI_BUILD_QUEUE_DIAGNOSTIC)
#error This export builds the stage5 bridge only
#endif

/* TinyCC's small Win32 headers omit Toolhelp and this Vista-era declaration. */
#define TH32CS_SNAPMODULE 0x00000008
#define TH32CS_SNAPMODULE32 0x00000010
typedef struct tagMODULEENTRY32W {
    DWORD dwSize,th32ModuleID,th32ProcessID,GlblcntUsage,ProccntUsage;
    BYTE *modBaseAddr; DWORD modBaseSize; HMODULE hModule;
    WCHAR szModule[256],szExePath[MAX_PATH];
} MODULEENTRY32W;
__declspec(dllimport) HANDLE WINAPI CreateToolhelp32Snapshot(DWORD,DWORD);
static BOOL (WINAPI *pModule32FirstW)(HANDLE,MODULEENTRY32W*);
static BOOL (WINAPI *pModule32NextW)(HANDLE,MODULEENTRY32W*);
static BOOL (WINAPI *pQueryImageW)(HANDLE,DWORD,LPWSTR,PDWORD);
static DWORD (WINAPI *pLongPathW)(LPCWSTR,LPWSTR,DWORD);
static DWORD (WINAPI *pFullPathW)(LPCWSTR,DWORD,LPWSTR,LPWSTR*);

/* Low-integrity hosts may reject optional DLL loading, so parse the command line directly. */
static wchar_t **parse_command_line(int *out_argc,wchar_t **out_text) {
    const wchar_t *cmd=GetCommandLineW();
    const wchar_t *p;
    HANDLE heap=GetProcessHeap();
    wchar_t **argv; wchar_t *text;
    size_t len,capacity,count,used,i,bs;
    int quoted;
    if (!cmd) return NULL;
    len=wcslen(cmd);
    capacity=len/(size_t)2+(size_t)3;
    argv=(wchar_t**)HeapAlloc(heap,0,capacity*sizeof(wchar_t*));
    text=(wchar_t*)HeapAlloc(heap,0,(len+(size_t)2)*sizeof(wchar_t));
    if (!argv || !text) {
        if (argv) HeapFree(heap,0,argv);
        if (text) HeapFree(heap,0,text);
        return NULL;
    }
    p=cmd; used=0; count=0;
    if (*p==L'"') {
        p++;
        while (*p && *p!=L'"') text[used++]=*p++;
        if (*p==L'"') p++;
    } else {
        while (*p && *p!=L' ' && *p!=L'\t') text[used++]=*p++;
    }
    text[used++]=L'\0';
    argv[count++]=text;
    for (;;) {
        while (*p==L' ' || *p==L'\t') p++;
        if (!*p) break;
        if (count>=capacity) goto fail;
        argv[count++]=text+used;
        quoted=0;
        while (*p) {
            if (*p==L'\\' || *p==L'"') {
                bs=0;
                while (*p==L'\\') { bs++; p++; }
                if (*p==L'"') {
                    for (i=0;i<bs/(size_t)2;i++) text[used++]=L'\\';
                    if (bs%(size_t)2) {
                        text[used++]=L'"'; p++;
                    } else if (quoted && p[1]==L'"') {
                        text[used++]=L'"'; p+=(size_t)2;
                    } else {
                        quoted=!quoted; p++;
                    }
                } else {
                    for (i=0;i<bs;i++) text[used++]=L'\\';
                }
            } else if (!quoted && (*p==L' ' || *p==L'\t')) {
                break;
            } else {
                text[used++]=*p++;
            }
        }
        text[used++]=L'\0';
    }
    *out_argc=(int)count;
    *out_text=text;
    return argv;
fail:
    HeapFree(heap,0,argv);
    HeapFree(heap,0,text);
    return NULL;
}
static int parse_pid(const wchar_t *text,DWORD *pid) {
    static const wchar_t max_pid[]=L"4294967295";
    const wchar_t *p; wchar_t *end; unsigned long value; int i;
    if (!text || !text[0]) return 0;
    for (p=text;*p;p++) if (*p<L'0'||*p>L'9') return 0;
    if ((size_t)(p-text)>(size_t)10) return 0;
    value=wcstoul(text,&end,10);
    if (*end!=L'\0' || !value) return 0;
    if ((size_t)(p-text)==(size_t)10) {
        for (i=0;i<10;i++) {
            if (text[i]>max_pid[i]) return 0;
            if (text[i]<max_pid[i]) break;
        }
    }
    *pid=(DWORD)value;
    return 1;
}
static int selected_game_path(const wchar_t *raw,wchar_t *out) {
    wchar_t normalized[MAX_PATH];
    const wchar_t *base;
    DWORD length;
    size_t i,len;
    if (!raw) return 0;
    len=wcslen(raw);
    if (len<(size_t)3 || len>=(size_t)MAX_PATH) return 0;
    if (!((raw[0]>=L'a'&&raw[0]<=L'z')||(raw[0]>=L'A'&&raw[0]<=L'Z')) ||
        raw[1]!=L':' || (raw[2]!=L'\\'&&raw[2]!=L'/')) return 0;
    for (i=(size_t)2;raw[i];i++) {
        if (raw[i]==L':' || raw[i]==L'<' || raw[i]==L'>' || raw[i]==L'"' ||
            raw[i]==L'|' || raw[i]==L'?' || raw[i]==L'*') return 0;
    }
    if (!pFullPathW) return 0;
    length=pFullPathW(raw,(DWORD)MAX_PATH,normalized,NULL);
    if (length<(DWORD)3 || length>=(DWORD)MAX_PATH) return 0;
    if (!((normalized[0]>=L'a'&&normalized[0]<=L'z')||
          (normalized[0]>=L'A'&&normalized[0]<=L'Z')) ||
        normalized[1]!=L':' || (normalized[2]!=L'\\'&&normalized[2]!=L'/')) return 0;
    for (i=0;i<(size_t)length;i++) out[i]=(normalized[i]==L'/')?L'\\':normalized[i];
    out[length]=L'\0';
    base=wcsrchr(out,L'\\'); base=base?base+1:out;
    if (_wcsicmp(base,L"starcraft.exe")) return 0;
    return 1;
}
static DWORD module_base(DWORD pid,const wchar_t *path,int basename) {
    MODULEENTRY32W m; DWORD base=0; HANDLE s;
    s=CreateToolhelp32Snapshot(TH32CS_SNAPMODULE|TH32CS_SNAPMODULE32,pid);
    if (s==INVALID_HANDLE_VALUE) return 0;
    m.dwSize=sizeof(m);
    if (pModule32FirstW(s,&m)) do {
        if (!_wcsicmp(basename?m.szModule:m.szExePath,path)) {base=(DWORD)m.modBaseAddr;break;}
    } while (pModule32NextW(s,&m));
    CloseHandle(s); return base;
}
static DWORD remote_system_proc(DWORD pid,const char *name) {
    FARPROC fn=GetProcAddress(GetModuleHandleA("kernel32.dll"),name);
    MEMORY_BASIC_INFORMATION m; wchar_t path[MAX_PATH],*base;
    DWORD remote;
    if (!fn || !VirtualQuery((void*)fn,&m,sizeof(m)) ||
        !GetModuleFileNameW((HMODULE)m.AllocationBase,path,MAX_PATH)) return 0;
    base=wcsrchr(path,L'\\');base=base?base+1:path;
    remote=module_base(pid,base,1);
    return remote?remote+(DWORD)fn-(DWORD)m.AllocationBase:0;
}
static int remote_call(HANDLE p,DWORD address,void *arg,DWORD *result) {
    HANDLE t; DWORD wait;
    t=CreateRemoteThread(p,NULL,0,(LPTHREAD_START_ROUTINE)address,arg,0,NULL);
    if (!t) return 0;
    wait=WaitForSingleObject(t,10000);
    if (wait!=WAIT_OBJECT_0) { CloseHandle(t); return -1; } /* outcome unknown, no retry */
    if (!GetExitCodeThread(t,result)) {CloseHandle(t);return 0;}
    CloseHandle(t);return 1;
}
static int run_loader(int wargc,wchar_t **wargv) {
    DWORD pid,n=MAX_PATH,loaded=0,started=0,rb,procaddr,access=0x43a;
    DWORD target_long_len=0,selected_long_len=0;
    HANDLE p; wchar_t target[MAX_PATH],dll[MAX_PATH],selected[MAX_PATH];
    wchar_t target_long[MAX_PATH]={0},selected_long[MAX_PATH]={0};
    SIZE_T bytes,written; void *remote; HMODULE local;
    FARPROC start,state; int rc; size_t i;
    if (wargc!=4) {
        fputs("usage: stage3_loader PID ABSOLUTE_BUILT_DLL SELECTED_GAME_EXE\n",stderr);
        return 2;
    }
    if (!parse_pid(wargv[1],&pid)) return 2;
    if (!wargv[2] || wcslen(wargv[2])>=(size_t)MAX_PATH) return 2;
    for (i=0;wargv[2][i];i++) dll[i]=wargv[2][i];
    dll[i]=L'\0';
    if (_wcsicmp(dll,SCAPI_STAGE5_DLL_PATH)) return 2;
    pFullPathW=(void*)GetProcAddress(GetModuleHandleA("kernel32.dll"),"GetFullPathNameW");
    if (!pFullPathW || !selected_game_path(wargv[3],selected)) return 2;
    pModule32FirstW=(void*)GetProcAddress(GetModuleHandleA("kernel32.dll"),"Module32FirstW");
    pModule32NextW=(void*)GetProcAddress(GetModuleHandleA("kernel32.dll"),"Module32NextW");
    pQueryImageW=(void*)GetProcAddress(GetModuleHandleA("kernel32.dll"),"QueryFullProcessImageNameW");
    pLongPathW=(void*)GetProcAddress(GetModuleHandleA("kernel32.dll"),"GetLongPathNameW");
    if (!pModule32FirstW || !pModule32NextW || !pQueryImageW) return 2;
    p=OpenProcess(access,FALSE,pid);
    if (!p) {fprintf(stderr,"OpenProcess error=%lu\n",GetLastError());return 3;}
    n=MAX_PATH;
    if (!pQueryImageW(p,0,target,&n)) {CloseHandle(p);return 4;}
    target[MAX_PATH-1]=L'\0';
    if (pLongPathW) {
        target_long_len=pLongPathW(target,target_long,MAX_PATH);
        selected_long_len=pLongPathW(selected,selected_long,MAX_PATH);
    }
    if (target_long_len>0 && target_long_len<(DWORD)MAX_PATH &&
        selected_long_len>0 && selected_long_len<(DWORD)MAX_PATH) {
        if (_wcsicmp(target_long,selected_long)) {CloseHandle(p);return 4;}
    } else if (_wcsicmp(target,selected)) {CloseHandle(p);return 4;}
    local=LoadLibraryW(dll);
    if (!local) {fprintf(stderr,"local DLL load error=%lu\n",GetLastError());CloseHandle(p);return 5;}
    start=GetProcAddress(local,"_SCAPI_Start@4");state=GetProcAddress(local,"SCAPI_State");
    if (!start || !state) {fputs("missing exports\n",stderr);FreeLibrary(local);CloseHandle(p);return 5;}
    rb=module_base(pid,dll,0);
    if (rb) {fputs("already resident: use existing instance or restart game; no second install\n",stderr);FreeLibrary(local);CloseHandle(p);return 6;}
    procaddr=remote_system_proc(pid,"LoadLibraryW");
    bytes=(wcslen(dll)+1)*sizeof(wchar_t);
    remote=VirtualAllocEx(p,NULL,bytes,MEM_COMMIT|MEM_RESERVE,PAGE_READWRITE);
    if (!remote || !procaddr) {FreeLibrary(local);CloseHandle(p);return 7;}
    if (!WriteProcessMemory(p,remote,dll,bytes,&written) || written!=bytes) {
        VirtualFreeEx(p,remote,0,MEM_RELEASE);FreeLibrary(local);CloseHandle(p);return 7;
    }
    rc=remote_call(p,procaddr,remote,&loaded);
    if (rc==-1) {fputs("load outcome unknown; remote argument retained; do not retry\n",stderr);FreeLibrary(local);CloseHandle(p);return 8;}
    VirtualFreeEx(p,remote,0,MEM_RELEASE);
    if (!rc || !loaded) {FreeLibrary(local);CloseHandle(p);return 8;}
    rb=module_base(pid,dll,0);
    if (!rb || rb!=loaded) {FreeLibrary(local);CloseHandle(p);return 9;}
    rc=remote_call(p,rb+(DWORD)start-(DWORD)local,NULL,&started);
    if (rc==-1) {
        fputs("install outcome UNKNOWN; thread may finish later; inspect mailbox; do not unload or retry\n",stderr);
        FreeLibrary(local);CloseHandle(p);return 10;
    }
    if (rc==1 && started==0) {
        DWORD unloaded=0,freeaddr=remote_system_proc(pid,"FreeLibrary");
        int cleanup=freeaddr?remote_call(p,freeaddr,(void*)loaded,&unloaded):0;
        fprintf(stderr,"install rejected before hook; DLL cleanup rc=%d result=%lu; no automatic retry\n",cleanup,unloaded);
        FreeLibrary(local);CloseHandle(p);return 10;
    }
    if (rc!=1 || (started!=1 && started!=2)) {
        fprintf(stderr,"install not confirmed rc=%d code=%lu; inspect mailbox; do not retry\n",rc,started);
        FreeLibrary(local);CloseHandle(p);return 10;
    }
    printf("{\"pid\":%lu,\"dll_base\":%lu,\"mailbox\":%lu,\"mailbox_bytes\":%u,\"access\":%lu,\"installed_probe_only\":true,\"healthy\":%s}\n",
           pid,rb,rb+(DWORD)state-(DWORD)local,(unsigned)sizeof(ScapiState),access,started==1?"true":"false");
    if (started==2) fputs("IAT protection restore failed; actions disabled; detach/inspect required\n",stderr);
    FreeLibrary(local);CloseHandle(p);return started==1?0:11;
}
int main(void) {
    int wargc=0,rc;
    wchar_t *wtext=NULL;
    wchar_t **wargv=parse_command_line(&wargc,&wtext);
    if (!wargv) {fputs("command line parse failed\n",stderr);return 2;}
    rc=run_loader(wargc,wargv);
    HeapFree(GetProcessHeap(),0,wtext);
    HeapFree(GetProcessHeap(),0,wargv);
    return rc;
}
