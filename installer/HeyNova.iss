; Inno Setup Script for HeyNova Windows Installer (Protected Single-Click Distribution)
; End-users run HeyNova-Setup-2.0.0.exe directly — zero Python, venv, pip, or terminal steps.

#define MyAppName "HeyNova"
#define MyAppVersion "2.0.0"
#define MyAppPublisher "Arnav Khari"
#define MyAppExeName "HeyNova.exe"

#ifdef LiteBuild
  #define SourceDir "..\dist\HeyNova-Lite\*"
  #ifdef UserInstall
    #define OutName "HeyNova-Lite-User-Setup-" + MyAppVersion
  #else
    #define OutName "HeyNova-Lite-Setup-" + MyAppVersion
  #endif
#else
  #define SourceDir "..\dist\HeyNova\*"
  #ifdef UserInstall
    #define OutName "HeyNova-User-Setup-" + MyAppVersion
  #else
    #define OutName "HeyNova-Setup-" + MyAppVersion
  #endif
#endif

[Setup]
AppId={{8D6E4A12-9B3F-4E21-A5C0-778899AABBCC}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppComments=HeyNova — Ambient AI Desktop Companion & Voice Assistant
#ifdef UserInstall
DefaultDirName={localappdata}\Programs\{#MyAppName}
PrivilegesRequired=lowest
#else
DefaultDirName={autopf}\{#MyAppName}
PrivilegesRequired=admin
#endif
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
DisableReadyPage=yes
LicenseFile=..\docs\EULA.txt
OutputDir=..\dist\installer
OutputBaseFilename={#OutName}
SetupIconFile=..\assets\logo.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
WizardImageFile=wizard_banner.bmp
WizardSmallImageFile=wizard_small.bmp
WizardImageStretch=yes
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
SetupLogging=yes
ChangesEnvironment=yes

[Messages]
WelcomeLabel1=Meet HeyNova v2.0.0
WelcomeLabel2=Your ambient AI desktop companion — voice control, dictation, live music lyrics, Computer Use, Office & code automation, all in a sleek Dynamic Notch.%n%nClick Next to install HeyNova v2.0.0 on your PC.
FinishedHeadingLabel=HeyNova is ready
FinishedLabel=HeyNova has been installed on your computer.%n%nClick Finish to launch the interactive first-run setup and personalize your Dynamic Notch.
ClickFinish=Click Finish to start HeyNova.

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "startupicon"; Description: "Launch HeyNova automatically when Windows starts"; GroupDescription: "Startup"

[Files]
; Installs ONLY compiled executable artifacts (no .py source files)
Source: "{#SourceDir}"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Attribs: readonly

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Comment: "HeyNova Voice & AI Assistant"
Name: "{group}\{#MyAppName} Setup Wizard"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--setup"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
Root: HKA; Subkey: "SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{#MyAppExeName}"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletekey
Root: HKA; Subkey: "SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{#MyAppExeName}"; ValueType: string; ValueName: "Path"; ValueData: "{app}"; Flags: uninsdeletekey
Root: HKA; Subkey: "SOFTWARE\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "HeyNova"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue; Tasks: startupicon

[Run]
; Fresh installs auto-open Setup Wizard (cfg.setup_completed == False); upgrades launch straight in with preserved data
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName} now"; Flags: nowait postinstall skipifsilent runasoriginaluser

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
      if (not Exec(OldUninstaller, '/VERYSILENT /NORESTART /SUPPRESSMSGBOXES', '', SW_HIDE, ewWaitUntilTerminated, ResCode)) or (ResCode <> 0) then
      begin
        Result := 'Could not remove the previous version of HeyNova cleanly. Please close any open HeyNova windows and try again.';
        Exit;
      end;
      Sleep(500);
    end;

    { Remove any leftover application binaries only — never touch %LOCALAPPDATA%\HeyNova or parent dirs }
    if (SafeOldDir <> '') and (Pos(UserDataDir, Lowercase(SafeOldDir)) <> 1) and DirExists(SafeOldDir) and
       (FileExists(AddBackslash(SafeOldDir) + 'HeyNova.exe') or FileExists(AddBackslash(SafeOldDir) + 'unins000.exe') or (Lowercase(ExtractFileName(SafeOldDir)) = 'heynova')) then
      DelTree(SafeOldDir, True, True, True);
  end;
end;
