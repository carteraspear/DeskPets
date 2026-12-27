; Inno Setup script: packs dist\DeskPets into one DeskPets-Setup.exe
#ifndef Version
  #define Version "0.0"
#endif

[Setup]
AppId={{7C1B6B0E-5E0B-4C55-9E57-2D0F4C7A91D3}
AppName=DeskPets
AppVersion={#Version}
AppPublisher=DeskPets
DefaultDirName={autopf}\DeskPets
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
; asks the person to close the pets first, whichever copy of DeskPets is running
AppMutex=Local\DeskPets
LicenseFile=LICENSE
UninstallDisplayIcon={app}\DeskPets.exe
OutputDir=.
OutputBaseFilename=DeskPets-Setup
WizardStyle=modern

[Messages]
ConfirmUninstall=Remove %1 from this PC?%n%nThis deletes your settings, every pet you drew, the shortcuts and the connections to AI assistants. It can't be undone. Pets you exported are kept, so export any you want to save first.

[Tasks]
Name: desktop; Description: "Add a shortcut to the desktop"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\DeskPets\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\DeskPets"; Filename: "{app}\DeskPets.exe"
Name: "{autodesktop}\DeskPets"; Filename: "{app}\DeskPets.exe"; Tasks: desktop

[Run]
Filename: "{app}\DeskPets.exe"; Description: "Start the pets"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\DeskPets-ask.exe"; Parameters: "--remove-data"; Flags: runhidden; RunOnceId: "RemoveData"
