; Instala so para o usuario atual, sem pedir senha de administrador.
Unicode true
SetCompressor /SOLID lzma
!include "MUI2.nsh"
!include "FileFunc.nsh"
Name "Desafina"
OutFile "${SAIDA}"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\Desafina"
BrandingText "Desafina ${VERSAO}"
VIProductVersion "${VERSAO}.0.0"
VIAddVersionKey "ProductName" "Desafina"
VIAddVersionKey "FileDescription" "Instalador do Desafina"
VIAddVersionKey "FileVersion" "${VERSAO}"
VIAddVersionKey "LegalCopyright" "Rodrigo Batista"
!define MUI_ICON "${ICONE}"
!define MUI_UNICON "${ICONE}"
!define MUI_WELCOMEPAGE_TITLE "Vamos instalar o Desafina"
!define MUI_WELCOMEPAGE_TEXT "Karaokê com nota, no seu PC.$\r$\n$\r$\nLeva um ou dois minutos. Suas músicas e pontuações ficam só neste computador."
!define MUI_FINISHPAGE_TITLE "Pronto pra cantar"
!define MUI_FINISHPAGE_TEXT "Na primeira música, o Desafina baixa uns 400 MB de modelos. Isso só acontece uma vez.$\r$\n$\r$\nAntes de cantar, abra Som e calibre o seu microfone."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Abrir o Desafina"
!define MUI_FINISHPAGE_RUN_FUNCTION Abrir
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "PortugueseBR"
!define REG "Software\Microsoft\Windows\CurrentVersion\Uninstall\Desafina"

Function .onInstSuccess
  IfSilent 0 fim
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/ABRIR" $1
  IfErrors fim
  SetOutPath "$INSTDIR"
  Exec '"$INSTDIR\python\pythonw.exe" -m desafina --atualizado'
  fim:
FunctionEnd

Function Abrir
  SetOutPath "$INSTDIR"
  Exec '"$INSTDIR\python\pythonw.exe" -m desafina'
FunctionEnd

Section
  SetOutPath "$INSTDIR"
  IfFileExists "$INSTDIR\python\python.exe" 0 nova
    DetailPrint "Fechando a versão antiga"
    nsExec::Exec '"$INSTDIR\python\python.exe" -m desafina --fechar'
    ; o Windows so deixa trocar a pasta depois que todos os processos dela fecharem
    StrCpy $0 0
    RMDir /r "$INSTDIR\python.velho"
    tenta:
      ClearErrors
      Rename "$INSTDIR\python" "$INSTDIR\python.velho"
      IfErrors 0 livre
      Sleep 500
      IntOp $0 $0 + 1
      IntCmp $0 40 presa tenta presa
    presa:
      MessageBox MB_OK|MB_ICONEXCLAMATION "O Desafina ainda está aberto. Feche ele e abra o instalador de novo." /SD IDOK
      SetErrorLevel 3
      Quit
    livre:
    RMDir /r "$INSTDIR\python.velho"
    RMDir /r "$INSTDIR\desafina"
  nova:
  File /r "${APP}/*"
  File "/oname=desafina.ico" "${ICONE}"
  CreateShortCut "$DESKTOP\Desafina.lnk" "$INSTDIR\python\pythonw.exe" "-m desafina" "$INSTDIR\desafina.ico"
  CreateShortCut "$SMPROGRAMS\Desafina.lnk" "$INSTDIR\python\pythonw.exe" "-m desafina" "$INSTDIR\desafina.ico"
  WriteUninstaller "$INSTDIR\Desinstalar.exe"
  WriteRegStr HKCU "${REG}" "DisplayName" "Desafina"
  WriteRegStr HKCU "${REG}" "DisplayVersion" "${VERSAO}"
  WriteRegStr HKCU "${REG}" "Publisher" "Rodrigo Batista"
  WriteRegStr HKCU "${REG}" "DisplayIcon" "$INSTDIR\desafina.ico"
  WriteRegStr HKCU "${REG}" "UninstallString" '"$INSTDIR\Desinstalar.exe"'
  WriteRegDWORD HKCU "${REG}" "EstimatedSize" ${TAMANHO}
  WriteRegDWORD HKCU "${REG}" "NoModify" 1
  WriteRegDWORD HKCU "${REG}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  SetOutPath "$INSTDIR"
  nsExec::Exec '"$INSTDIR\python\python.exe" -m desafina --fechar'
  Sleep 1500
  SetOutPath "$TEMP"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\python.velho"
  RMDir /r "$INSTDIR\desafina"
  Delete "$INSTDIR\desafina.ico"
  Delete "$DESKTOP\Desafina.lnk"
  Delete "$SMPROGRAMS\Desafina.lnk"
  MessageBox MB_YESNO|MB_ICONQUESTION "Apagar também as suas músicas e pontuações?" /SD IDNO IDNO fica
    RMDir /r "$INSTDIR\dados"
  fica:
  Delete "$INSTDIR\Desinstalar.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${REG}"
SectionEnd
