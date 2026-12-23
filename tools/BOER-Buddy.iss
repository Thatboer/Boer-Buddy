[Setup]
AppId=BOERStudio.BOERBuddy
AppName=BOER Buddy
AppVersion={#Version}
AppVerName=BOER Buddy
AppPublisher=BOER Studio
AppPublisherURL=https://thatboer.github.io/Boer-Buddy/
AppSupportURL=https://thatboer.github.io/Boer-Buddy/
DefaultDirName={localappdata}\Programs\BOER Buddy
DisableDirPage=yes
DisableProgramGroupPage=yes
DefaultGroupName=BOER Buddy
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19041
WizardStyle=modern
Compression=lzma2/fast
SolidCompression=yes
OutputDir={#OutDir}
OutputBaseFilename={#OutName}
UninstallDisplayName=BOER Buddy
UninstallDisplayIcon={app}\BOER-AI.exe
CloseApplications=yes
RestartApplications=no
UsePreviousAppDir=yes
UsePreviousGroup=yes
SetupIconFile={#Stage}\Buddy.ico
VersionInfoCompany=BOER Studio
VersionInfoDescription=BOER Buddy installer
VersionInfoVersion={#Version}.0
VersionInfoProductName=BOER Buddy

[Files]
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\BOER Buddy"; Filename: "{app}\BOER-AI.exe"; WorkingDir: "{app}"; IconFilename: "{app}\Buddy.ico"

[Run]
Filename: "{app}\BOER-AI.exe"; Description: "Open BOER Buddy"; Flags: nowait postinstall skipifsilent runasoriginaluser
