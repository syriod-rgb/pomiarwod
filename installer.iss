; Skrypt instalatora Q-Salt dla Inno Setup (https://jrsoftware.org/isinfo.php)
; Buduje jednoplikowy instalator Setup z folderu dist\Q-Salt (z PyInstallera).
; Najpierw zbuduj aplikację: ./build_exe.ps1  (powstaje dist\Q-Salt\)
; Potem otwórz ten plik w Inno Setup Compiler i kliknij Compile,
; albo z linii poleceń:  ISCC.exe installer.iss

#define AppName "Q-Salt"
#define AppVersion "1.0.0"
#define AppPublisher "Fundacja forScience"
#define AppExe "Q-Salt.exe"

[Setup]
AppId={{8F3C2A10-5C7B-4E2A-9A1D-0C5A17000100}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputBaseFilename=Q-Salt-{#AppVersion}-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=qsalt.ico
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "polish"; MessagesFile: "compiler:Languages\Polish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "dist\Q-Salt\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Utwórz skrót na pulpicie"; GroupDescription: "Dodatkowe ikony:"

[Run]
Filename: "{app}\{#AppExe}"; Description: "Uruchom {#AppName}"; Flags: nowait postinstall skipifsilent
