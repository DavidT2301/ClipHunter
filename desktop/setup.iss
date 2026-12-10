[Setup]
AppId=ClipHunterDesktop
AppName=ClipHunter
VersionInfoVersion=0.6.0.0
AppVersion=0.6.0
DefaultDirName={localappdata}\Programs\ClipHunter
DefaultGroupName=ClipHunter
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\release
OutputBaseFilename=ClipHunter-Desktop-Setup-x64
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\ClipHunter.exe
[Files]
Source: "..\dist\ClipHunter\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\vendor\WebView2.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall
[Icons]
Name: "{group}\ClipHunter"; Filename: "{app}\ClipHunter.exe"
Name: "{autodesktop}\ClipHunter"; Filename: "{app}\ClipHunter.exe"; Tasks: desktopicon
[Tasks]
Name: "desktopicon"; Description: "Crear acceso directo en el escritorio"
[Run]
Filename: "{tmp}\WebView2.exe"; Parameters: "/silent /install"; StatusMsg: "Preparando el motor gráfico de Microsoft..."; Flags: waituntilterminated
Filename: "{app}\ClipHunter.exe"; Description: "Abrir ClipHunter"; Flags: postinstall nowait skipifsilent
