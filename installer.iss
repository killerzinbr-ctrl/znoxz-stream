; zNoXz Stream — instalador Inno Setup
; Compilar: ISCC.exe installer.iss  (requer Inno Setup 6)
; Pre-requisitos de build: dist\zNoXzStream\* (PyInstaller) e bin\ffmpeg.exe +
; bin\ffprobe.exe (builds estaticos em https://www.gyan.dev/ffmpeg/builds/)

#define MyAppName "zNoXz Stream"
#define MyAppVersion "1.1.1"
#define MyAppPublisher "zNoXz Productions"
#define MyAppExeName "zNoXzStream.exe"

[Setup]
AppId={{0694CB41-40C3-4C89-9F44-66903106A262}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL=https://github.com/killerzinbr-ctrl/znoxz-stream
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=installer
OutputBaseFilename=zNoXzStream-Setup-{#MyAppVersion}
SetupIconFile=static\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
InfoBeforeFile=DEPENDENCIAS.txt
; Dados do app (banco, downloads, logs) vao para %APPDATA%\zNoXz Stream,
; entao o desinstalador nao precisa limpar nada extra.

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "vlc"; Description: "Instalar VLC media player (recomendado — dual-audio, legendas e codecs extras)"; GroupDescription: "Componentes opcionais:"

[Files]
Source: "dist\zNoXzStream\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "bin\ffmpeg.exe"; DestDir: "{app}\bin"; Flags: ignoreversion
Source: "bin\ffprobe.exe"; DestDir: "{app}\bin"; Flags: ignoreversion
Source: "bin\LICENSE-FFmpeg.txt"; DestDir: "{app}\bin"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[Code]
function IsWebView2Installed: Boolean;
var
  Pv: String;
begin
  Result := RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Pv) and (Pv <> '');
end;

function IsVCRedistInstalled: Boolean;
var
  Installed: Cardinal;
begin
  Result := RegQueryDwordValue(HKLM, 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\X64', 'Installed', Installed) and (Installed = 1);
end;

function IsVLCInstalled: Boolean;
var
  P: String;
begin
  Result := FileExists(ExpandConstant('{autopf}\VideoLAN\VLC\vlc.exe'))
    or (RegQueryStringValue(HKLM, 'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\vlc.exe', 'Path', P) and FileExists(P + 'vlc.exe'));
end;

{ Tarefa VLC fica desmarcada por padrao (usuario marca se quiser);
  a API de checklist do Inno nao expoe escrita nesta versao. }

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
  FileName: String;
begin
  { upgrade com o app aberto: fecha para liberar os arquivos }
  FileName := ExpandConstant('{sys}\taskkill.exe');
  if Exec(FileName, '/IM zNoXzStream.exe /F', '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
    Sleep(1200);
  Result := '';
end;

function DownloadAndRun(const Url, DestFile, Params: String): Boolean;
var
  ResultCode: Integer;
  CurlExe: String;
begin
  Result := False;
  CurlExe := ExpandConstant('{sys}\curl.exe');
  if Exec(CurlExe, '-fSL --retry 3 -o "' + DestFile + '" ' + Url, '', SW_HIDE, ewWaitUntilTerminated, ResultCode) and (ResultCode = 0) then
    Result := Exec(DestFile, Params, '', SW_HIDE, ewWaitUntilTerminated, ResultCode) and (ResultCode = 0);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Tmp: String;
begin
  if CurStep = ssPostInstall then
  begin
    Tmp := ExpandConstant('{tmp}');
    if not IsWebView2Installed then
      DownloadAndRun('https://go.microsoft.com/fwlink/p/?LinkId=2124703', Tmp + '\MicrosoftEdgeWebview2Setup.exe', '/silent /install');
    if not IsVCRedistInstalled then
      DownloadAndRun('https://aka.ms/vs/17/release/vc_redist.x64.exe', Tmp + '\vc_redist.x64.exe', '/install /quiet /norestart');
    if WizardIsTaskSelected('vlc') and not IsVLCInstalled then
      DownloadAndRun('https://download.videolan.org/pub/videolan/vlc/3.0.24/win64/vlc-3.0.24-win64.exe', Tmp + '\vlc-setup.exe', '/S');
  end;
end;
