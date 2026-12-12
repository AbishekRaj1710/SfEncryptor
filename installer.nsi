Unicode True

!include "MUI2.nsh"
!ifndef APP_VERSION
  !define APP_VERSION "3.1.0"
!endif

!define APP_NAME "SF-Encryptor"
!define APP_EXE "SFEncryptor.exe"
!define APP_PUBLISHER "SF-Encryptor"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\SF-Encryptor"

Name "${APP_NAME} ${APP_VERSION}"
OutFile "dist\SFEncryptor-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\SF-Encryptor"
RequestExecutionLevel user
ShowInstDetails show
ShowUninstDetails show
VIProductVersion "3.1.0.0"
VIAddVersionKey /LANG=${LANG_ENGLISH} "ProductName" "${APP_NAME}"
VIAddVersionKey /LANG=${LANG_ENGLISH} "CompanyName" "${APP_PUBLISHER}"
VIAddVersionKey /LANG=${LANG_ENGLISH} "FileDescription" "SF-Encryptor Setup"
VIAddVersionKey /LANG=${LANG_ENGLISH} "FileVersion" "${APP_VERSION}"
VIAddVersionKey /LANG=${LANG_ENGLISH} "ProductVersion" "${APP_VERSION}"

!define MUI_ICON "assets\Sf_encryptor.ico"
!define MUI_UNICON "assets\Sf_encryptor.ico"
!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Section "Install"
  SetShellVarContext current
  SetOutPath "$INSTDIR"
  File /r "dist\SFEncryptor\*.*"

  CreateDirectory "$SMPROGRAMS\SF-Encryptor"
  CreateShortcut "$SMPROGRAMS\SF-Encryptor\SF-Encryptor.lnk" "$INSTDIR\${APP_EXE}"
  CreateShortcut "$DESKTOP\SF-Encryptor.lnk" "$INSTDIR\${APP_EXE}"
  WriteUninstaller "$INSTDIR\Uninstall.exe"

  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "URLInfoAbout" "https://github.com/AbishekRaj1710/SfEncryptor"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  Delete "$DESKTOP\SF-Encryptor.lnk"
  Delete "$SMPROGRAMS\SF-Encryptor\SF-Encryptor.lnk"
  RMDir "$SMPROGRAMS\SF-Encryptor"
  DeleteRegKey HKCU "${UNINSTALL_KEY}"
  RMDir /r "$INSTDIR"
SectionEnd
