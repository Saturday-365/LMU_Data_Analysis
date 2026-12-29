#define Product "LMU Data Analysis"
#define Launcher "LMU-Data-Analysis-Qt.exe"

[Setup]
#ifdef TestInstall
AppId=LMUDataAnalysis.QtDesktop.IsolatedTest
OutputBaseFilename=LMU-QA-Setup
#else
AppId=LMUDataAnalysis.QtDesktop
OutputBaseFilename=LMU-Data-Analysis-Qt-Setup-x64
#endif
AppName={#Product}
AppVersion=0.72
VersionInfoVersion=0.72.0.0
VersionInfoDescription=LMU Data Analysis - Qt Desktop Setup
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DefaultDirName={localappdata}\Programs\LMU Data Analysis
DefaultGroupName={#Product}
DisableProgramGroupPage=yes
DisableDirPage=no
OutputDir={#Destination}
SetupIconFile={#AppIcon}
UninstallDisplayIcon={app}\{#Launcher}
WizardStyle=modern
Compression=lzma2/normal
SolidCompression=yes
CloseApplications=no
RestartApplications=no
ChangesAssociations=no
SetupLogging=no

[Languages]
#ifdef ChineseMessages
Name: "zhcn"; MessagesFile: "{#ChineseMessages}"
#endif
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#AppFolder}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

#ifndef TestInstall
[Icons]
Name: "{autoprograms}\{#Product}"; Filename: "{app}\{#Launcher}"; AppUserModelID: "LMUDataAnalysis.QtDesktop"
Name: "{autodesktop}\{#Product}"; Filename: "{app}\{#Launcher}"; AppUserModelID: "LMUDataAnalysis.QtDesktop"; Tasks: desktopicon

[Run]
Filename: "{app}\{#Launcher}"; Description: "{cm:LaunchProgram,{#Product}}"; Flags: postinstall nowait skipifsilent
#endif
