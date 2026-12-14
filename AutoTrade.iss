[Setup]
AppId=AutoTradeResearch
AppName=AutoTrade
AppVersion=0.3.0
DefaultDirName={localappdata}\Programs\AutoTrade
DefaultGroupName=AutoTrade
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=release
OutputBaseFilename=AutoTrade-C3-Windows-x64-Setup
Compression=lzma2/fast
SolidCompression=yes
UninstallDisplayIcon={app}\AutoTrade.exe
[Files]
Source: "dist\AutoTrade\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{autoprograms}\AutoTrade"; Filename: "{app}\AutoTrade.exe"
Name: "{autodesktop}\AutoTrade"; Filename: "{app}\AutoTrade.exe"
