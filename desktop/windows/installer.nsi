; Installateur Windows « utilisateur courant » de Klepsydrix — plan_migration_multi_solver.md §3.3,
; point 3. Compilé par scripts/build_windows_package.sh (makensis, depuis Linux ou Windows) :
;   makensis -DVERSION=0.2.0 -DSTAGE=<dossier contenant app-0.2.0> -DOUTFILE=<setup.exe> installer.nsi
;
; - AUCUNE élévation UAC : RequestExecutionLevel user, installation dans
;   %LOCALAPPDATA%\Programs\Klepsydrix, raccourcis et désinstallation dans la branche HKCU
;   uniquement — jamais Program Files, jamais HKLM, jamais le pare-feu.
; - Démarrage automatique à l'ouverture de session : case OPTIONNELLE, DÉCOCHÉE PAR DÉFAUT
;   (Section /o). Cochée, elle pose la valeur HKCU\...\Run "Klepsydrix" — la même que la bascule
;   « Démarrer avec Windows » du menu de l'icône (desktop/klepsydrix_desktop/autostart.py), qui
;   reste l'endroit où changer d'avis ensuite.
; - Aucune JVM, aucun service : le dossier app-<version> contient un CPython autonome, le moteur
;   SolverForge (Rust) et l'application — rien d'autre n'est installé sur le poste.
; - Pas de compression UPX (non utilisée par NSIS), métadonnées VersionInfo renseignées : deux
;   réglages qui limitent les faux positifs antivirus (point 4).

Unicode true
SetCompressor /SOLID lzma
RequestExecutionLevel user
ManifestDPIAware true

!ifndef VERSION
  !error "Définir -DVERSION=X.Y.Z"
!endif
!ifndef STAGE
  !error "Définir -DSTAGE=<dossier contenant app-VERSION>"
!endif
!ifndef OUTFILE
  !define OUTFILE "Klepsydrix-${VERSION}-setup.exe"
!endif

!define APPNAME "Klepsydrix"
!define APPDIR "app-${VERSION}"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APPNAME}"
!define RUN_KEY "Software\Microsoft\Windows\CurrentVersion\Run"
!define PYTHONW "$INSTDIR\current\python\pythonw.exe"

Name "${APPNAME} ${VERSION}"
OutFile "${OUTFILE}"
InstallDir "$LOCALAPPDATA\Programs\${APPNAME}"
InstallDirRegKey HKCU "${UNINST_KEY}" "InstallLocation"
BrandingText "${APPNAME} ${VERSION}"

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "TextFunc.nsh"
!include "Sections.nsh"

!define MUI_ICON "klepsydrix.ico"
!define MUI_UNICON "klepsydrix.ico"
!define MUI_ABORTWARNING
!define MUI_COMPONENTSPAGE_SMALLDESC
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Lancer Klepsydrix maintenant"
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchKlepsydrix

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "French"

; Métadonnées VersionInfo (après la déclaration de la langue 1036 = français).
VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=1036 "ProductName" "${APPNAME}"
VIAddVersionKey /LANG=1036 "CompanyName" "Projet Klepsydrix"
VIAddVersionKey /LANG=1036 "LegalCopyright" "Projet Klepsydrix — voir LICENSE"
VIAddVersionKey /LANG=1036 "FileDescription" "Installateur de ${APPNAME} (emplois du temps)"
VIAddVersionKey /LANG=1036 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=1036 "ProductVersion" "${VERSION}"


Section "Klepsydrix (obligatoire)" SecCore
  SectionIn RO
  ; Une version = un dossier, jamais écrasé : une réinstallation/mise à jour par l'installateur
  ; ajoute app-<version> à côté des précédents, exactement comme la mise à jour automatique.
  SetOutPath "$INSTDIR\${APPDIR}"
  File /r "${STAGE}\${APPDIR}\*.*"
  SetOutPath "$INSTDIR"
  File "${STAGE}\Klepsydrix.cmd"

  ; Pointeur de version (voir desktop/klepsydrix_desktop/versions.py) : previous.txt reçoit
  ; l'ancienne version active pour permettre le retour arrière depuis le menu de l'icône.
  ${If} ${FileExists} "$INSTDIR\current.txt"
    FileOpen $0 "$INSTDIR\current.txt" r
    FileRead $0 $1
    FileClose $0
    ${TrimNewLines} "$1" $1
    ${If} $1 != "${APPDIR}"
    ${AndIf} $1 != ""
      FileOpen $0 "$INSTDIR\previous.txt" w
      FileWrite $0 "$1$\r$\n"
      FileClose $0
    ${EndIf}
  ${EndIf}
  FileOpen $0 "$INSTDIR\current.txt" w
  FileWrite $0 "${APPDIR}$\r$\n"
  FileClose $0

  ; Jonction NTFS "current" -> app-<version> : cible stable des raccourcis. mklink /J ne demande
  ; AUCUN droit administrateur (contrairement à un lien symbolique). RMDir sans /r supprime la
  ; jonction elle-même, jamais le contenu de sa cible.
  RMDir "$INSTDIR\current"
  nsExec::ExecToLog 'cmd.exe /d /c mklink /J "$INSTDIR\current" "$INSTDIR\${APPDIR}"'
  Pop $0
  ${IfNot} ${FileExists} "${PYTHONW}"
    MessageBox MB_ICONSTOP "Impossible de créer la jonction $INSTDIR\current (volume non NTFS ?). Installez Klepsydrix sur un disque NTFS."
    Abort
  ${EndIf}

  ; Menu Démarrer de l'utilisateur courant uniquement.
  CreateDirectory "$SMPROGRAMS\${APPNAME}"
  CreateShortcut "$SMPROGRAMS\${APPNAME}\${APPNAME}.lnk" "${PYTHONW}" "-m klepsydrix_desktop" \
    "$INSTDIR\current\app\klepsydrix_desktop\resources\klepsydrix.ico" 0 SW_SHOWNORMAL "" "Ouvrir Klepsydrix"
  CreateShortcut "$SMPROGRAMS\${APPNAME}\Désinstaller ${APPNAME}.lnk" "$INSTDIR\uninstall.exe"

  ; Désinstallation déclarée dans HKCU (apparaît dans « Applications installées » sans admin).
  WriteUninstaller "$INSTDIR\uninstall.exe"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${APPNAME}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "Projet Klepsydrix"
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\current\app\klepsydrix_desktop\resources\klepsydrix.ico"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR\${APPDIR}" "/S=0K" $0 $1 $2
  WriteRegDWORD HKCU "${UNINST_KEY}" "EstimatedSize" $0
SectionEnd

; /o : DÉCOCHÉE par défaut — le démarrage automatique n'est jamais imposé.
Section /o "Démarrer Klepsydrix à l'ouverture de session" SecAutostart
  ; Même commande que autostart.py::expected_command (via la jonction "current").
  WriteRegStr HKCU "${RUN_KEY}" "${APPNAME}" '"${PYTHONW}" -m klepsydrix_desktop --background'
SectionEnd

Section /o "Raccourci sur le Bureau" SecDesktop
  CreateShortcut "$DESKTOP\${APPNAME}.lnk" "${PYTHONW}" "-m klepsydrix_desktop" \
    "$INSTDIR\current\app\klepsydrix_desktop\resources\klepsydrix.ico" 0 SW_SHOWNORMAL "" "Ouvrir Klepsydrix"
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecCore} "Klepsydrix, son moteur de résolution et son serveur local (aucun droit administrateur, aucune JVM)."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecAutostart} "Démarre le serveur local Klepsydrix (sans ouvrir le navigateur) à chaque ouverture de session. Modifiable à tout moment depuis l'icône Klepsydrix de la zone de notification."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesktop} "Ajoute un raccourci Klepsydrix sur le Bureau."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Function .onInit
  ; Réinstallation : une section décochée NE retire PAS un démarrage automatique déjà activé
  ; depuis l'icône — on reflète l'état actuel plutôt que de le défaire en silence.
  ReadRegStr $0 HKCU "${RUN_KEY}" "${APPNAME}"
  ${If} $0 != ""
    SectionSetFlags ${SecAutostart} ${SF_SELECTED}
  ${EndIf}
FunctionEnd

Function .onInstSuccess
  ; Case décochée lors d'une réinstallation alors que l'option était active : on la retire.
  ${IfNot} ${SectionIsSelected} ${SecAutostart}
    DeleteRegValue HKCU "${RUN_KEY}" "${APPNAME}"
  ${EndIf}
FunctionEnd

Function LaunchKlepsydrix
  Exec '"${PYTHONW}" -m klepsydrix_desktop'
FunctionEnd

Section "Uninstall"
  ; Le serveur doit être arrêté (icône > Quitter) : un fichier encore ouvert ne peut pas être
  ; supprimé — NSIS le signale et propose de réessayer.
  DeleteRegValue HKCU "${RUN_KEY}" "${APPNAME}"
  Delete "$DESKTOP\${APPNAME}.lnk"
  RMDir /r "$SMPROGRAMS\${APPNAME}"
  RMDir "$INSTDIR\current"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKCU "${UNINST_KEY}"

  ; Données utilisateur (%LOCALAPPDATA%\Klepsydrix : bases, journaux, configuration) : conservées
  ; par défaut — une désinstallation n'est pas une demande de suppression des emplois du temps.
  MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 \
    "Supprimer aussi vos données Klepsydrix (bases d'emplois du temps, journaux, configuration) ?$\n$\n$LOCALAPPDATA\${APPNAME}$\n$\nCette suppression est définitive." \
    IDNO keep_data
    RMDir /r "$LOCALAPPDATA\${APPNAME}"
  keep_data:
SectionEnd
