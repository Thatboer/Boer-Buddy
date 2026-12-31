; BOER Buddy candidate installer. Deliberately separate from the stable and prior candidate apps'
; AppId, install path and start-menu entry. The existing settings are shared
; by the application, but neither setup nor uninstall touches them.
[Setup]
AppId=BOERStudio.BOERBuddy.RC03906
AppName=BOER Buddy (Release Candidate)
AppVersion=0.39.0-rc.6
AppVerName=BOER Buddy 0.39.0-rc.6
AppPublisher=BOER Studio
AppPublisherURL=https://thatboer.github.io/Boer-Buddy/
AppSupportURL=https://thatboer.github.io/Boer-Buddy/
DefaultDirName={localappdata}\Programs\BOER Buddy 0.39.0-rc.6
DisableDirPage=yes
DisableProgramGroupPage=yes
DefaultGroupName=BOER Buddy 0.39.0-rc.6
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19041
WizardStyle=modern
Compression=lzma2/fast
SolidCompression=yes
OutputDir={#OutDir}
OutputBaseFilename=BOER-Buddy-Setup-v0.39.0-rc.6
UninstallDisplayName=BOER Buddy 0.39.0-rc.6
UninstallDisplayIcon={app}\Buddy.ico
; Do not shut down or restart another installed BOER instance.
CloseApplications=no
RestartApplications=no
UsePreviousAppDir=no
UsePreviousGroup=no
SetupIconFile={#Icon}
VersionInfoCompany=BOER Studio
VersionInfoDescription=BOER Buddy release candidate installer
VersionInfoVersion=0.39.0.6
VersionInfoProductName=BOER Buddy
VersionInfoProductVersion=0.39.0.6
VersionInfoProductTextVersion=0.39.0-rc.6
VersionInfoTextVersion=0.39.0-rc.6
DisableWelcomePage=no
InfoBeforeFile=BOER-Buddy-RC-notice.txt

[Files]
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Icon}"; DestDir: "{app}"; DestName: "Buddy.ico"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\BOER Buddy 0.39.0-rc.6"; Filename: "{app}\BOER-AI.exe"; WorkingDir: "{app}"; IconFilename: "{app}\Buddy.ico"

[Run]
Filename: "{app}\BOER-AI.exe"; Description: "Open BOER Buddy"; Flags: nowait postinstall skipifsilent runasoriginaluser
