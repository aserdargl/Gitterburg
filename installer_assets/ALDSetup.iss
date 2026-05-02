#define MyAppName "LatticeDesigner"

#ifndef AppVersion
  #define AppVersion "2.0"
#endif

#ifndef OutputBaseFilename
  #define OutputBaseFilename MyAppName + " Setup " + AppVersion
#endif

[Setup]
AppId={{8E2B27A9-4C23-4A5A-8C85-54D4F2C3D921}
AppName={#MyAppName}
AppVersion={#AppVersion}
AppVerName={#MyAppName} {#AppVersion}
AppPublisher=Ahmet Serdar
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\dist_installer
OutputBaseFilename={#OutputBaseFilename}
SetupIconFile=ALD_icon.ico
WizardImageFile=wizard_image.bmp
WizardSmallImageFile=wizard_small.bmp
Compression=lzma
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\LatticeDesigner.exe

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist_release\LatticeDesigner\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\ald_solidworks_bridge.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "solidworks_addin\*"; DestDir: "{app}\solidworks_addin"; Flags: ignoreversion recursesubdirs createallsubdirs

[Registry]
Root: HKCU; Subkey: "SOFTWARE\LatticeDesigner"; ValueType: string; ValueName: "AppExe"; ValueData: "{app}\LatticeDesigner.exe"; Flags: uninsdeletekey
Root: HKCU; Subkey: "SOFTWARE\LatticeDesigner"; ValueType: string; ValueName: "BridgeScript"; ValueData: "{app}\ald_solidworks_bridge.py"
Root: HKCU; Subkey: "SOFTWARE\SolidWorks\AddIns\{{8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0}"; ValueType: dword; ValueName: ""; ValueData: "1"; Flags: uninsdeletekey
Root: HKCU; Subkey: "SOFTWARE\SolidWorks\AddIns\{{8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0}"; ValueType: string; ValueName: "Title"; ValueData: "LatticeDesigner"
Root: HKCU; Subkey: "SOFTWARE\SolidWorks\AddIns\{{8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0}"; ValueType: string; ValueName: "Description"; ValueData: "Generate TPMS / lattice structures from SolidWorks parts."
Root: HKCU; Subkey: "SOFTWARE\SolidWorks\AddInsStartup\{{8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0}"; ValueType: dword; ValueName: ""; ValueData: "1"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\AdvancedLatticeSolidWorksAddin.SolidWorksAddin"; ValueType: string; ValueName: ""; ValueData: "AdvancedLatticeSolidWorksAddin.SolidWorksAddin"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\AdvancedLatticeSolidWorksAddin.SolidWorksAddin\CLSID"; ValueType: string; ValueName: ""; ValueData: "{{8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0}"
Root: HKCU; Subkey: "Software\Classes\CLSID\{{8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0}"; ValueType: string; ValueName: ""; ValueData: "AdvancedLatticeSolidWorksAddin.SolidWorksAddin"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\CLSID\{{8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0}\InprocServer32"; ValueType: string; ValueName: ""; ValueData: "mscoree.dll"
Root: HKCU; Subkey: "Software\Classes\CLSID\{{8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0}\InprocServer32"; ValueType: string; ValueName: "ThreadingModel"; ValueData: "Both"
Root: HKCU; Subkey: "Software\Classes\CLSID\{{8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0}\InprocServer32"; ValueType: string; ValueName: "Class"; ValueData: "AdvancedLatticeSolidWorksAddin.SolidWorksAddin"
Root: HKCU; Subkey: "Software\Classes\CLSID\{{8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0}\InprocServer32"; ValueType: string; ValueName: "Assembly"; ValueData: "AdvancedLatticeSolidWorksAddin, Version=1.0.0.0, Culture=neutral, PublicKeyToken=null"
Root: HKCU; Subkey: "Software\Classes\CLSID\{{8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0}\InprocServer32"; ValueType: string; ValueName: "RuntimeVersion"; ValueData: "v4.0.30319"
Root: HKCU; Subkey: "Software\Classes\CLSID\{{8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0}\InprocServer32"; ValueType: string; ValueName: "CodeBase"; ValueData: "file:///{app}\solidworks_addin\AdvancedLatticeSolidWorksAddin.dll"
Root: HKCU; Subkey: "Software\Classes\CLSID\{{8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0}\InprocServer32\1.0.0.0"; ValueType: string; ValueName: "Class"; ValueData: "AdvancedLatticeSolidWorksAddin.SolidWorksAddin"
Root: HKCU; Subkey: "Software\Classes\CLSID\{{8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0}\InprocServer32\1.0.0.0"; ValueType: string; ValueName: "Assembly"; ValueData: "AdvancedLatticeSolidWorksAddin, Version=1.0.0.0, Culture=neutral, PublicKeyToken=null"
Root: HKCU; Subkey: "Software\Classes\CLSID\{{8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0}\InprocServer32\1.0.0.0"; ValueType: string; ValueName: "RuntimeVersion"; ValueData: "v4.0.30319"
Root: HKCU; Subkey: "Software\Classes\CLSID\{{8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0}\InprocServer32\1.0.0.0"; ValueType: string; ValueName: "CodeBase"; ValueData: "file:///{app}\solidworks_addin\AdvancedLatticeSolidWorksAddin.dll"
Root: HKCU; Subkey: "Software\Classes\CLSID\{{8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0}\ProgId"; ValueType: string; ValueName: ""; ValueData: "AdvancedLatticeSolidWorksAddin.SolidWorksAddin"
Root: HKCU; Subkey: "Software\Classes\CLSID\{{8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0}\Implemented Categories\{{62C8FE65-4EBB-45E7-B440-6E39B2CDBF29}"; Flags: uninsdeletekey

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\LatticeDesigner.exe"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\LatticeDesigner.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\LatticeDesigner.exe"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
