#ifndef PatchBase
#define PatchBase ""
#endif
[Setup]
AppId=ClipHunterDesktop
AppName=ClipsHunter
AppPublisher=DT-Studios
VersionInfoVersion=0.7.0.0
AppVersion=0.7.0
DefaultDirName={localappdata}\Programs\ClipHunter
DefaultGroupName=ClipsHunter
#if PatchBase != ""
DisableDirPage=yes
DisableProgramGroupPage=yes
#endif
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\release
#if PatchBase != ""
OutputBaseFilename=ClipHunter-Patch-{#PatchBase}-x64
#else
OutputBaseFilename=ClipHunter-Desktop-Setup-x64
#endif
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\ClipHunter.exe
[Files]
#if PatchBase != ""
Source: "..\dist\patch\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
#else
Source: "..\dist\ClipHunter\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\vendor\WebView2.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall
#endif
[Icons]
Name: "{group}\ClipsHunter"; Filename: "{app}\ClipHunter.exe"
Name: "{autodesktop}\ClipsHunter"; Filename: "{app}\ClipHunter.exe"; Tasks: desktopicon
[Tasks]
Name: "desktopicon"; Description: "Crear acceso directo en el escritorio"
[Run]
#if PatchBase == ""
Filename: "{tmp}\WebView2.exe"; Parameters: "/silent /install"; StatusMsg: "Preparando el motor gráfico de Microsoft..."; Flags: waituntilterminated
#endif
#if PatchBase != ""
Filename: "{app}\ClipHunter.exe"; Flags: nowait
#else
Filename: "{app}\ClipHunter.exe"; Description: "Abrir ClipsHunter"; Flags: postinstall nowait skipifsilent
#endif

#if PatchBase != ""
[Code]
function InitializeSetup(): Boolean;
var Installed: String;
begin
  Result := RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\ClipHunterDesktop_is1', 'DisplayVersion', Installed) and (Installed = '{#PatchBase}');
  if not Result then MsgBox('Esta actualización requiere ClipsHunter {#PatchBase}.', mbError, MB_OK);
end;
#endif
