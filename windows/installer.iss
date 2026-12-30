; RAIDPool für Windows – Installer (Inno Setup), wird von GitHub Actions gebaut
#define AppVersion GetEnv("APP_VERSION")
[Setup]
AppId={{7C1AE966-5A1D-4C2E-9F3B-RAIDPOOLAPP01}
AppName=RAIDPool
AppVersion={#AppVersion}
AppPublisher=RAIDPool
DefaultDirName={localappdata}\Programs\RAIDPool
DefaultGroupName=RAIDPool
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=RAIDPool-Setup-{#AppVersion}
SetupIconFile=RAIDPool.App\app.ico
UninstallDisplayIcon={app}\RAIDPool.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[Files]
Source: "..\publish\*"; DestDir: "{app}"; Excludes: "RAIDPoolThumb.dll"; Flags: ignoreversion recursesubdirs
; Explorer hält die Erweiterung geladen – daher je Version ein eigener Dateiname (alte werden später aufgeräumt)
Source: "..\publish\RAIDPoolThumb.dll"; DestDir: "{app}"; DestName: "RAIDPoolThumb-{#AppVersion}.dll"; Flags: ignoreversion

[UninstallDelete]
Type: files; Name: "{app}\RAIDPoolThumb-*.dll"

[Icons]
Name: "{autoprograms}\RAIDPool Startseite"; Filename: "{app}\RAIDPool.exe"; Parameters: "--start"; AppUserModelID: "RAIDPool.App"
Name: "{autoprograms}\RAIDPool"; Filename: "{app}\RAIDPool.exe"; Parameters: "--new-window"; AppUserModelID: "RAIDPool.App"
Name: "{autoprograms}\RAIDPool Dateimanager"; Filename: "{app}\RAIDPool.exe"; Parameters: "--files"; IconFilename: "{app}\files.ico"; AppUserModelID: "RAIDPool.Files"
Name: "{autodesktop}\RAIDPool"; Filename: "{app}\RAIDPool.exe"; Parameters: "--new-window"; AppUserModelID: "RAIDPool.App"; Tasks: desktopicon
Name: "{autodesktop}\RAIDPool Dateimanager"; Filename: "{app}\RAIDPool.exe"; Parameters: "--files"; IconFilename: "{app}\files.ico"; AppUserModelID: "RAIDPool.Files"; Tasks: desktopicon
Name: "{autodesktop}\RAIDPool Startseite"; Filename: "{app}\RAIDPool.exe"; Parameters: "--start"; AppUserModelID: "RAIDPool.App"; Tasks: desktopicon

[Run]
Filename: "{app}\RAIDPool.exe"; Parameters: "--files"; Description: "RAIDPool Dateimanager starten"; Flags: nowait postinstall skipifsilent
Filename: "{app}\RAIDPool.exe"; Parameters: "--tray"; Flags: nowait skipifnotsilent

[UninstallRun]
Filename: "{app}\RAIDPoolSync.exe"; Parameters: "--unregister-all"; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "SyncOff"
Filename: "{app}\RAIDPool.exe"; Parameters: "--cleanup"; Flags: runhidden waituntilterminated; RunOnceId: "Cleanup"
Filename: "taskkill.exe"; Parameters: "/f /im RAIDPool.exe"; Flags: runhidden; RunOnceId: "KillApp"
Filename: "taskkill.exe"; Parameters: "/f /im RAIDPoolSync.exe"; Flags: runhidden; RunOnceId: "KillSync"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "RAIDPool"; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\*\shell\RAIDPool"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\Directory\shell\RAIDPool"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\Directory\shell\openinraidpool"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\Drive\shell\openinraidpool"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\Directory\shell"; ValueType: none; ValueName: ""; Flags: uninsdeletevalue dontcreatekey
Root: HKCU; Subkey: "Software\Classes\Drive\shell"; ValueType: none; ValueName: ""; Flags: uninsdeletevalue dontcreatekey
Root: HKCU; Subkey: "Software\Classes\CLSID\{{52205fd8-5dfb-447d-801a-d0b52f2e83e1}"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\RAIDPool.x1"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\RAIDPool.x2"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\RAIDPool.x1"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\RAIDPool.x2"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\RAIDPool.x1"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\RAIDPool.x2"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\RAIDPool.x1"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\RAIDPool.x2"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\RAIDPool.x1"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\RAIDPool.x2"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\RAIDPool.x1"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\RAIDPool.x2"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\RAIDPool.x1"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\RAIDPool.x2"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\RAIDPool.x1"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\RAIDPool.x2"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\RAIDPool.x1"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\RAIDPool.x2"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\RAIDPool.x1"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\RAIDPool.x2"; Flags: uninsdeletekey dontcreatekey
