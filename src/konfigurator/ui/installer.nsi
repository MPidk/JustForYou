; Installer für einen Endkunden von JustForYou (Vorlage des Konfigurators).
; @APP_DIR@ (Arbeitsordner mit Basis, gewählten Modulen und lieferung.json) und
; @OUTPUT@ (Pfad des Installers) setzt konfigurator/build.py ein.
; Installiert wird nur für den angemeldeten Benutzer, ohne Administratorrechte.
; Die Ergebnisliste liegt in %APPDATA%\JustForYou und bleibt beim Deinstallieren erhalten.

Unicode true
; Ohne /SOLID: NSIS komprimiert Datei für Datei. Der Konfigurator kann so den
; Fortschritt anzeigen (sonst stünde er eine Minute still), der Installer ist
; dafür nur etwa 6 % größer.
SetCompressor lzma

!include "MUI2.nsh"
!include "LogicLib.nsh"

!define APP_NAME "JustForYou"
!define APP_EXE "JustForYou.exe"
!define UNINSTALLER "Deinstallieren.exe"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\JustForYou"
!define SETTINGS_KEY "Software\JustForYou"

Name "${APP_NAME}"
OutFile "@OUTPUT@"
InstallDir "$LOCALAPPDATA\Programs\${APP_NAME}"
InstallDirRegKey HKCU "${SETTINGS_KEY}" "InstallDir"
RequestExecutionLevel user

!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "JustForYou starten"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "German"

Section "JustForYou"
  SetOutPath "$INSTDIR"
  SetDetailsPrint both
  DetailPrint "Programmdateien werden kopiert …"
  SetDetailsPrint listonly
  File /r "@APP_DIR@\*"
  SetDetailsPrint both
  DetailPrint "Verknüpfungen werden angelegt …"
  WriteRegStr HKCU "${SETTINGS_KEY}" "InstallDir" "$INSTDIR"
  WriteUninstaller "$INSTDIR\${UNINSTALLER}"
  CreateDirectory "$SMPROGRAMS\${APP_NAME}"
  CreateShortcut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}"
  CreateShortcut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\${UNINSTALLER}"'
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
  DetailPrint "Branchenmodule werden geprüft …"
  ExecWait '"$INSTDIR\${APP_EXE}" --register-modules' $0
  DetailPrint "Fertig."
  ${If} $0 != 0
    MessageBox MB_ICONEXCLAMATION "Nicht alle Branchenmodule ließen sich prüfen. JustForYou nennt beim Start die betroffenen Module." /SD IDOK
  ${EndIf}
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\${APP_NAME}.lnk"
  RMDir /r "$SMPROGRAMS\${APP_NAME}"
  RMDir /r "$INSTDIR\_internal"
  RMDir /r "$INSTDIR\branchenmodule"
  Delete "$INSTDIR\${APP_EXE}"
  Delete "$INSTDIR\lieferung.json"
  Delete "$INSTDIR\modules.db"
  Delete "$INSTDIR\${UNINSTALLER}"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UNINSTALL_KEY}"
  DeleteRegKey HKCU "${SETTINGS_KEY}"
SectionEnd
