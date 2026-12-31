; MaruiWindowsNative Inno Setup Installer Script
; Builds a standalone Windows installer (.exe) bundling the self-contained win-x64 release.

#define MyAppName "마루이 AI"
#ifndef MyAppVersion
#define MyAppVersion "1.1.0"
#endif
#define MyAppPublisher "마루랑 루이"
#define MyAppExeName "MaruiWindowsNative.exe"
#define MyAppId "{{E7D9B45A-6E1F-4B18-9F83-7A5B92C41F10}"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
VersionInfoVersion={#MyAppVersion}.0
VersionInfoTextVersion={#MyAppVersion}.0
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\MaruiWindowsNative
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
OutputDir=output
OutputBaseFilename=MaruiWindowsNative-Setup-{#MyAppVersion}
SetupIconFile=..\src\MaruiWindowsNative.App\Assets\app.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "바탕 화면에 바로 가기 만들기"; GroupDescription: "추가 아이콘:"
Name: "autostart"; Description: "Windows 시작 시 자동 실행 (시스템 트레이)"; GroupDescription: "시작 설정:"; Flags: unchecked

[Files]
Source: "..\publish\win-x64\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; AppUserModelID: "kr.marui.chat.windows"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon; AppUserModelID: "kr.marui.chat.windows"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "MaruiWindowsNative"; ValueData: """{app}\{#MyAppExeName}"" --minimized"; Flags: uninsdeletevalue; Tasks: autostart; Check: not IsTrayUpdate

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{#MyAppName} 실행"; Flags: nowait postinstall skipifsilent

Filename: "{app}\{#MyAppExeName}"; Check: IsTrayUpdate; Flags: nowait skipifnotsilent

[Code]
function IsTrayUpdate: Boolean;
begin
  Result := ExpandConstant('{param:MARUIUPDATE|0}') = '1';
end;
