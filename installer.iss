; Inno Setup: pemasang Dadju Retur (per pengguna, tanpa hak administrator)
#ifndef AppVer
  #define AppVer "0.0.0"
#endif

[Setup]
AppId={{6F1C7E2A-4B7D-4E0B-9C57-0DAD10E7C0A1}
AppName=Dadju Retur
AppVersion={#AppVer}
AppPublisher=aLeMaX
AppPublisherURL=https://github.com/aLeMaX-bit
DefaultDirName={localappdata}\Programs\Dadju Retur
DefaultGroupName=Dadju Retur
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
OutputDir=dist
OutputBaseFilename=DadjuRetur-Setup
SetupIconFile=assets\dadju.ico
UninstallDisplayIcon={app}\DadjuRetur.exe
UninstallDisplayName=Dadju Retur
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\DadjuRetur-Portable.exe"; DestDir: "{app}"; DestName: "DadjuRetur.exe"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Dadju Retur"; Filename: "{app}\DadjuRetur.exe"
Name: "{autodesktop}\Dadju Retur"; Filename: "{app}\DadjuRetur.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\DadjuRetur.exe"; Description: "{cm:LaunchProgram,Dadju Retur}"; Flags: nowait postinstall skipifsilent

; Data pengguna (%LOCALAPPDATA%\JTReturByAleMax) sengaja TIDAK dihapus saat pencopotan.
