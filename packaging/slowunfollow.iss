; SlowUnfollow installer (Inno Setup 6). Built by packaging/build.py, which passes:
;   /DAppVersion=0.1.0 /DSourceDir=...\SlowUnfollow /DOutputDir=dist /DIconFile=...\slowunfollow.ico
;
; - Per user, no administrator rights: the app, its data and "start with Windows" all live in the
;   user's own folders. (Run elevated, the app would also start Chrome as administrator.)
; - "Start with Windows" is always ticked when the installer is run by hand: the cleanup runs in the
;   background after a reboot. It's the same Startup shortcut as Settings → Start with Windows; a
;   silent update (the app updating itself) keeps the choice made there.
; - An update pauses the cleanup (quit --for-update) and the updated app carries on with it;
;   uninstalling stops it. The user's data (%APPDATA%\SlowUnfollow) is kept unless they choose.
; - The app updates itself with: SlowUnfollow-x.y.z-setup.exe /SILENT /SUPPRESSMSGBOXES /NORESTART

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppId "{6E3B7C51-2F4A-4D9B-9C1E-5A7D2B8F0C34}"

[Setup]
AppId={{#AppId}
AppName=SlowUnfollow
AppVersion={#AppVersion}
AppVerName=SlowUnfollow {#AppVersion}
AppPublisher=SlowUnfollow (open source, MIT)
AppPublisherURL=https://github.com/Moanesbbr/slow-unfollow
AppSupportURL=https://github.com/Moanesbbr/slow-unfollow/issues
AppUpdatesURL=https://github.com/Moanesbbr/slow-unfollow/releases
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\SlowUnfollow
DisableProgramGroupPage=yes
DisableDirPage=auto
DisableReadyPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename=SlowUnfollow-{#AppVersion}-setup
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\SlowUnfollow.exe
UninstallDisplayName=SlowUnfollow
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
; Start with Windows is ticked every time the installer is run by hand
UsePreviousTasks=no
LicenseFile=..\LICENSE

[Tasks]
Name: "startup"; Description: "Start SlowUnfollow with Windows (the cleanup carries on after a reboot)"
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; an update replaces the whole app folder: no files left over from the previous version
Type: filesandordirs; Name: "{app}\_internal"
; an older start-up script (.vbs) gives way to the shortcut
Type: files; Name: "{userstartup}\SlowUnfollow.vbs"

[Icons]
Name: "{autoprograms}\SlowUnfollow"; Filename: "{app}\SlowUnfollow.exe"
Name: "{autodesktop}\SlowUnfollow"; Filename: "{app}\SlowUnfollow.exe"; Tasks: desktopicon
; same name and command as Settings → Start with Windows (slowunfollow/app/procs.py)
Name: "{userstartup}\SlowUnfollow"; Filename: "{app}\SlowUnfollow.exe"; Parameters: "app --hidden"; WorkingDir: "{app}"; Comment: "SlowUnfollow (opens in the tray)"; Tasks: startup

[Run]
Filename: "{app}\SlowUnfollow.exe"; Description: "Open SlowUnfollow"; Flags: nowait postinstall skipifsilent
; a silent install is the app updating itself: open it again
Filename: "{app}\SlowUnfollow.exe"; Parameters: "app"; Flags: nowait; Check: WizardSilent

[UninstallDelete]
Type: files; Name: "{userstartup}\SlowUnfollow.lnk"
Type: files; Name: "{userstartup}\SlowUnfollow.vbs"

[Code]
var
  WasInstalled, StartupWasOn: Boolean;

function InitializeSetup(): Boolean;
begin
  WasInstalled := RegKeyExists(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#AppId}_is1');
  StartupWasOn := FileExists(ExpandConstant('{userstartup}\SlowUnfollow.lnk'))
               or FileExists(ExpandConstant('{userstartup}\SlowUnfollow.vbs'));
  Result := True;
end;

{ For a silent update: on for a first install, else as the user left it in Settings. }
function StartupDefault(): Boolean;
begin
  Result := (not WasInstalled) or StartupWasOn;
end;

{ Ask the app and the cleanup engine to finish the step they're on and exit, so no file is in use. }
procedure QuitEverything(const Exe, Params: String);
var
  Code: Integer;
begin
  if FileExists(Exe) then
    Exec(Exe, Params, '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  QuitEverything(ExpandConstant('{app}\SlowUnfollow.exe'), 'quit --wait 120 --for-update');
  Result := '';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  { unticked, or turned off in Settings before a silent update: no start-up shortcut }
  if (CurStep = ssPostInstall) and
     ((not WizardIsTaskSelected('startup')) or (WizardSilent() and not StartupDefault())) then
    DeleteFile(ExpandConstant('{userstartup}\SlowUnfollow.lnk'));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Data: String;
begin
  if CurUninstallStep = usUninstall then
    QuitEverything(ExpandConstant('{app}\SlowUnfollow.exe'), 'quit --wait 120');
  if CurUninstallStep = usPostUninstall then
  begin
    Data := ExpandConstant('{userappdata}\SlowUnfollow');
    if DirExists(Data) and not UninstallSilent and
       (MsgBox('Also delete your SlowUnfollow data on this PC (snapshots, settings, logs and the ' +
               'Instagram sign-in saved in the app''s browser)?' + #13#10#13#10 +
               'Nothing on Instagram changes. Choose No to keep it for a later install.',
               mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES) then
      DelTree(Data, True, True, True);
  end;
end;
