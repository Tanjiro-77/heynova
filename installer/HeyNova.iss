; Inno Setup Script for HeyNova Windows Installer (Protected Single-Click Distribution)
; End-users run HeyNova-Setup-1.2.3.exe directly — zero Python, venv, pip, or terminal steps.

#define MyAppName "HeyNova"
#define MyAppVersion "1.2.3"
#define MyAppPublisher "Arnav Khari"
#define MyAppExeName "HeyNova.exe"

[Setup]
AppId={{8D6E4A12-9B3F-4E21-A5C0-778899AABBCC}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=admin
LicenseFile=..\docs\EULA.md
InfoBeforeFile=..\docs\PRIVACY.md
OutputDir=..\dist\installer
OutputBaseFilename=HeyNova-Setup-{#MyAppVersion}
SetupIconFile=..\assets\logo.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ChangesEnvironment=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "startupicon"; Description: "Launch HeyNova automatically when Windows starts"; GroupDescription: "Startup"

[Files]
; Installs ONLY compiled executable artifacts (no .py source files) into read/execute-locked Program Files
Source: "..\dist\HeyNova\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Permissions: users-readexec; Attribs: readonly

[Icons]
Name: "{commonprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Comment: "HeyNova Voice & AI Assistant"
Name: "{group}\{#MyAppName} Setup Wizard"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--setup"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
Root: HKLM; Subkey: "SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{#MyAppExeName}"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletekey
Root: HKLM; Subkey: "SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{#MyAppExeName}"; ValueType: string; ValueName: "Path"; ValueData: "{app}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "HeyNova"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue; Tasks: startupicon

[Run]
; Fresh installs auto-open Setup Wizard (cfg.setup_completed == False); upgrades launch straight in with preserved data
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName} now"; Flags: nowait postinstall skipifsilent

[Code]
var
  UpgradePage: TOutputMsgWizardPage;
  ExistingFound: Boolean;
  OldUninstaller: String;
  OldInstallDir: String;
  OldVersion: String;

function GetExistingHeyNovaInfo(): Boolean;
var
  UninstallKey: String;
  CandDir: String;
  CandUnins: String;
begin
  Result := False;
  OldUninstaller := '';
  OldInstallDir := '';
  OldVersion := '';
  UninstallKey := 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{8D6E4A12-9B3F-4E21-A5C0-778899AABBCC}_is1';

  if RegQueryStringValue(HKLM, UninstallKey, 'UninstallString', OldUninstaller) or
     RegQueryStringValue(HKCU, UninstallKey, 'UninstallString', OldUninstaller) then
  begin
    OldUninstaller := RemoveQuotes(Trim(OldUninstaller));
    if not RegQueryStringValue(HKLM, UninstallKey, 'InstallLocation', OldInstallDir) then
      RegQueryStringValue(HKCU, UninstallKey, 'InstallLocation', OldInstallDir);
    if not RegQueryStringValue(HKLM, UninstallKey, 'DisplayVersion', OldVersion) then
      RegQueryStringValue(HKCU, UninstallKey, 'DisplayVersion', OldVersion);
    if (OldInstallDir = '') and (OldUninstaller <> '') then
      OldInstallDir := ExtractFileDir(OldUninstaller);
    Result := True;
    Exit;
  end;

  CandDir := ExpandConstant('{autopf}\HeyNova');
  CandUnins := AddBackslash(CandDir) + 'unins000.exe';
  if FileExists(CandUnins) or FileExists(AddBackslash(CandDir) + 'HeyNova.exe') then
  begin
    OldInstallDir := CandDir;
    if FileExists(CandUnins) then
      OldUninstaller := CandUnins;
    Result := True;
  end;
end;

procedure InitializeWizard();
var
  VerText: String;
  LocText: String;
  DataDir: String;
begin
  ExistingFound := GetExistingHeyNovaInfo();

  if OldVersion <> '' then
    VerText := 'Installed version: HeyNova ' + OldVersion + #13#10
  else
    VerText := '';

  if OldInstallDir <> '' then
    LocText := 'Installed folder: ' + OldInstallDir + #13#10 + #13#10
  else
    LocText := #13#10;

  DataDir := ExpandConstant('{localappdata}\HeyNova');

  UpgradePage := CreateOutputMsgPage(
    wpWelcome,
    'HeyNova Is Already Installed',
    'To install the new HeyNova, the previous version needs to be removed first.',
    VerText + LocText +
    'Setup detected HeyNova on this computer and will automatically remove the old program files before installing the new version.' + #13#10 + #13#10 +
    'Your personal data will NOT be erased:' + #13#10 +
    '  - Memories, chat history, tasks, notes, reminders & journal' + #13#10 +
    '  - Voice, language, API keys, and Notch Look customizations' + #13#10 +
    '  - Protected data location: ' + DataDir + #13#10 + #13#10 +
    'Click Next to remove the previous HeyNova app and continue installing the new version.'
  );
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := False;
  if (UpgradePage <> nil) and (PageID = UpgradePage.ID) then
    Result := not ExistingFound;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResCode: Integer;
  UserDataDir: String;
  SafeOldDir: String;
begin
  Result := '';
  NeedsRestart := False;

  { Close any running HeyNova instance cleanly before removing or updating files }
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM HeyNova.exe', '', SW_HIDE, ewWaitUntilTerminated, ResCode);
  Sleep(250);

  if ExistingFound then
  begin
    UserDataDir := Lowercase(RemoveBackslash(ExpandConstant('{localappdata}\HeyNova')));
    SafeOldDir := RemoveBackslash(OldInstallDir);

    if (SafeOldDir <> '') and (Pos(UserDataDir, Lowercase(SafeOldDir)) <> 1) and DirExists(SafeOldDir) then
      Exec(ExpandConstant('{sys}\attrib.exe'), '-R "' + AddBackslash(SafeOldDir) + '*.*" /S /D', '', SW_HIDE, ewWaitUntilTerminated, ResCode);

    if (OldUninstaller <> '') and FileExists(OldUninstaller) then
    begin
      if not Exec(OldUninstaller, '/VERYSILENT /NORESTART /SUPPRESSMSGBOXES', '', SW_HIDE, ewWaitUntilTerminated, ResCode) then
      begin
        Result := 'Could not remove the previous version of HeyNova cleanly. Please close any open HeyNova windows and try again.';
        Exit;
      end;
      Sleep(500);
    end;

    { Remove any leftover application binaries only — never touch %LOCALAPPDATA%\HeyNova }
    if (SafeOldDir <> '') and (Pos(UserDataDir, Lowercase(SafeOldDir)) <> 1) and DirExists(SafeOldDir) then
      DelTree(SafeOldDir, True, True, True);
  end;
end;
