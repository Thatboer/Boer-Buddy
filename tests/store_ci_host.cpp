// Test-only launcher: run diagnostics from the installed app's package context.
#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <appmodel.h>
#include <shellapi.h>
#include <string>
#include <cstring>

void writeLine(HANDLE out, const char* text) {
    DWORD wrote=0;
    WriteFile(out,text,(DWORD)strlen(text),&wrote,nullptr);
}
int run(HANDLE report,const std::wstring& dir,const wchar_t* file,const wchar_t* args,DWORD timeout) {
    std::wstring exe=dir+L"\\"+file;
    std::wstring cmd=L"\""+exe+L"\" "+args;
    STARTUPINFOW si{};si.cb=sizeof(si);si.dwFlags=STARTF_USESTDHANDLES;
    si.hStdOutput=si.hStdError=report;
    HANDLE in=CreateFileW(L"NUL",GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,0,nullptr);
    SetHandleInformation(in,HANDLE_FLAG_INHERIT,HANDLE_FLAG_INHERIT);
    si.hStdInput=in;
    PROCESS_INFORMATION pi{};
    if(!CreateProcessW(exe.c_str(),cmd.data(),nullptr,nullptr,TRUE,CREATE_NO_WINDOW,nullptr,dir.c_str(),&si,&pi)){
        CloseHandle(in);writeLine(report,"FAIL child start\n");return 1;
    }
    CloseHandle(in);CloseHandle(pi.hThread);
    if(WaitForSingleObject(pi.hProcess,timeout)!=WAIT_OBJECT_0){TerminateProcess(pi.hProcess,1);CloseHandle(pi.hProcess);writeLine(report,"FAIL child timeout\n");return 1;}
    DWORD code=1;GetExitCodeProcess(pi.hProcess,&code);CloseHandle(pi.hProcess);
    return code ? 1 : 0;
}
int WINAPI wWinMain(HINSTANCE,HINSTANCE,LPWSTR,int){
    int argc=0;auto argv=CommandLineToArgvW(GetCommandLineW(),&argc);
    if(!argv||argc!=2)return 2;
    std::wstring output=argv[1];LocalFree(argv);
    SECURITY_ATTRIBUTES sa{sizeof(sa),nullptr,TRUE};
    HANDLE report=CreateFileW(output.c_str(),GENERIC_WRITE,FILE_SHARE_READ,&sa,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if(report==INVALID_HANDLE_VALUE)return 3;
    wchar_t module[32768]{};
    DWORD n=GetModuleFileNameW(nullptr,module,32768);
    if(!n||n>=32768){CloseHandle(report);return 4;}
    std::wstring dir(module,n);dir.resize(dir.find_last_of(L"\\/"));
    UINT32 identityLen=0;
    if(GetCurrentPackageFullName(&identityLen,nullptr)!=ERROR_INSUFFICIENT_BUFFER){
        writeLine(report,"FAIL test host has no MSIX package identity\n");CloseHandle(report);return 5;
    }
    std::wstring profile=output+L".profile";CreateDirectoryW(profile.c_str(),nullptr);
    SetEnvironmentVariableW(L"LOCALAPPDATA",profile.c_str());
    SetEnvironmentVariableW(L"HF_HUB_OFFLINE",L"1");
    SetEnvironmentVariableW(L"HTTP_PROXY",L"http://127.0.0.1:9");
    SetEnvironmentVariableW(L"HTTPS_PROXY",L"http://127.0.0.1:9");
    int result=run(report,dir,L"BOER-PC.exe",L"--voice-bundle-self-test",420000);
    if(!result) result=run(report,dir,L"BOER-Integrations.exe",L"--self-test",90000);
    writeLine(report,result?"FAIL INSTALLED DIAGNOSTICS\n":"PASS INSTALLED DIAGNOSTICS\n");
    CloseHandle(report);
    return result;
}
