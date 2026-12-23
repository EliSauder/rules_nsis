!include "MUI2.nsh"

UninstPage components

Section "un.Payload probe"
    ${GetParameters} $0
    ${GetOptions} $0 "/PROBE_DIR=" $1
    SetOutPath "$1"
    File /oname=payload.txt "tests/testdata/uninstaller_payload_probe.nsh"
SectionEnd

Function un.PayloadProbe
FunctionEnd
