; Installer hooks (bundle.windows.nsis.installerHooks). Runs before Tauri copies the new files.
;
; An update or reinstall over an old install used to leave stale files (old DLLs and Python modules of the engine) that
; the new engine could load by mistake. The engine folder and the browser extension are shipped whole with every
; version, so they are removed first. Only folders inside $INSTDIR are touched: the library, settings and logs live in
; %APPDATA%\Oly, %APPDATA%\ir.oly.app and %LOCALAPPDATA%\ir.oly.app, never here.

; The product was renamed from Oly to Pisheyar. Tauri keys the install folder, the Start-menu entry and the uninstall
; registration by productName, so a plain install would leave the old "Oly" copy next to the new one and the old copy
; would never be updated again. Before copying, the old install is removed through its own uninstaller in silent mode
; (/S, and /UPDATE so it keeps app data). The library, settings and logs are NOT in the install folder: they stay in
; %APPDATA%\Oly (the engine's APP_NAME is unchanged on purpose) and %APPDATA%\ir.oly.app (the identifier is unchanged).
; Best effort: when the old uninstaller cannot be run, the new copy is still installed and the old one can be removed
; from Windows "Installed apps".
!macro PISHEYAR_REMOVE_OLD_OLY
  ReadRegStr $R0 SHCTX "Software\Microsoft\Windows\CurrentVersion\Uninstall\Oly" "UninstallString"
  ReadRegStr $R1 SHCTX "Software\Microsoft\Windows\CurrentVersion\Uninstall\Oly" "InstallLocation"
  ${If} $R0 != ""
  ${AndIf} $R1 != ""
  ${AndIf} $R1 != $INSTDIR
    ; Stop an engine that still runs from the OLD folder, then let its uninstaller do the normal removal.
    nsExec::Exec `powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process -Filter \"Name='pardeh-backend.exe'\" | Where-Object { $$_.ExecutablePath -and $$_.ExecutablePath.StartsWith('$R1\', [StringComparison]::OrdinalIgnoreCase) } | ForEach-Object { Stop-Process -Id $$_.ProcessId -Force -ErrorAction SilentlyContinue }"`
    Pop $0
    Sleep 1000
    ExecWait '$R0 /S /UPDATE _?=$R1'
    Delete "$R1\uninstall.exe"
    RMDir /r "$R1\pardeh-backend"
    RMDir /r "$R1\extension"
    RMDir "$R1" ; only when empty: nothing else of the user is ever removed here
  ${EndIf}
!macroend

!macro NSIS_HOOK_PREINSTALL
  !insertmacro PISHEYAR_REMOVE_OLD_OLY
  ; Stop an engine that still runs from THIS install folder (Tauri's own check closes oly-desktop.exe, not the engine).
  ; The path filter leaves other pardeh-backend.exe copies (development runs) alone.
  nsExec::Exec `powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process -Filter \"Name='pardeh-backend.exe'\" | Where-Object { $$_.ExecutablePath -and $$_.ExecutablePath.StartsWith('$INSTDIR\', [StringComparison]::OrdinalIgnoreCase) } | ForEach-Object { Stop-Process -Id $$_.ProcessId -Force -ErrorAction SilentlyContinue }"`
  Pop $0
  Sleep 1000 ; let Windows release the file handles
  ; Best effort: a locked file stays and is overwritten by the copy below, as before.
  RMDir /r "$INSTDIR\pardeh-backend"
  RMDir /r "$INSTDIR\extension"
!macroend
