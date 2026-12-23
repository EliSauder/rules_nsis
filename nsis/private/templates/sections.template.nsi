{{- /* Components: the Section and SectionGroup blocks, their variables and their uninstall code. */}}

{{define "sectionSelChangeVar"}}
Var SelectRefCnt_{{.Name}}
Var SelectedExplicit_{{.Name}}
Var SectionSelected_{{.Name}}
{{end}}

{{define "sectionGroupSelChangeVar"}}
{{- range .Components }}
{{template "sectionSelChangeVar" .}}
{{- end}}
{{end}}

{{define "sectionVarInit"}}
    IntOp $SelectRefCnt_{{.Name}} 0 & 0
    IntOp $SelectedExplicit_{{.Name}} 0 & 0

    SectionGetFlags {{printf "${%v}" .Name}} $0
    IntOp $0 $0 & ${SF_SELECTED}
    IntOp $SectionSelected_{{.Name}} $0 + 0

    ${If} $0 > 0
        IntOp $SelectedExplicit_{{.Name}} 1 + 0
    ${EndIf}
{{end}}

{{define "sectionGroupVarInit"}}
{{- range .Components }}
{{template "sectionVarInit" .}}
{{- end}}
{{end}}

{{define "sectionGroupDelete"}}
{{- range .ComponentGroups }}
    {{ template "sectionGroupDelete" . }}
{{- end}}
{{- range .Components }}
    {{ template "sectionDelete" . }}
{{- end }}
{{ end }}

{{ define "sectionDelete" }}
{{ if .HasPreUninstall }}
!insertmacro PreUninstall_{{.Name}} "$INSTDIR\{{.Directory}}"
{{ end }}

{{- if .HasShortcuts }}
Push "{{.Name}}"
Call un.__Shortcuts_Remove
{{- end }}

{{- if .AddToPath }}
${un.EnvPath_Remove} "$INSTDIR\{{.Directory}}"
{{- end }}

!insertmacro LogInfo "Removing section {{.Name}}-{{.DisplayName}}"
{{- if .Service }}
!insertmacro Service_StopAndWait "{{ .Name }}" 30000 $0
!insertmacro Service_DeleteAndWait "{{ .Name }}" 30000 $0
{{- end }}

{{- if .Directory }}
{{- $d := .Directory }}
{{- range .Files }}
SetFileAttributes "$INSTDIR\{{$d}}\{{ .Name }}" NORMAL
Delete "$INSTDIR\{{$d}}\{{ .Name }}"
{{- end}}
{{- range .TreeFiles }}
SetFileAttributes "$INSTDIR\{{$d}}\{{.}}" NORMAL
Delete "$INSTDIR\{{$d}}\{{.}}"
{{- end}}
{{- range .TreeDirectories }}
RMDir "$INSTDIR\{{$d}}\{{.}}"
{{- end}}

RMDir "$INSTDIR\{{$d}}"
{{- else}}
{{- range .Files }}
SetFileAttributes "$INSTDIR\{{ .Name }}" NORMAL
Delete "$INSTDIR\{{ .Name }}"
{{- end}}
{{- range .TreeFiles }}
SetFileAttributes "$INSTDIR\{{.}}" NORMAL
Delete "$INSTDIR\{{.}}"
{{- end}}
{{- range .TreeDirectories }}
RMDir "$INSTDIR\{{.}}"
{{- end}}
{{- end}}

{{- range .CreateDirectories }}
RMDir "{{.Path}}"
{{- end}}

{{- if .EventLog }}
{{- with .EventLog}}
!insertmacro un.EventLog_RemoveSource "{{.Key}}" "{{.Source}}"
{{- end}}
{{- end}}

{{ if .HasPostUninstall }}
!insertmacro PostUninstall_{{.Name}} "$INSTDIR\{{.Directory}}"
{{ end }}
{{ end }}

{{define "sectionGroup"}}
SectionGroup {{if .Expanded}}"/e"{{end}}"{{if .Bold}}!{{end}}{{.DisplayName}}" "{{.Name}}"
{{- range .Components }}
    {{ template "section" . }}
{{- end }}
{{- range .ComponentGroups }}
    {{ template "sectionGroup" . }}
{{- end}}
SectionGroupEnd
{{ end }}

{{define "sectionInstallActions"}}
{{- $component := .Component }}
{{- $prefix := .Prefix }}
{{- if $component.HasPreInstall }}
    !insertmacro PreInstall_{{$component.Name}} "$INSTDIR\{{$component.Directory}}"
{{- end }}
    Push $0
    !insertmacro LogInfo "Entering Section {{$component.Name}}-{{$component.DisplayName}}"

    !insertmacro {{$prefix}}SetShellContext
    !insertmacro {{$prefix}}DefineRegView

    SetOutPath "$INSTDIR\{{$component.Directory}}"

{{- if $component.Service }}
    !insertmacro Service_StopAndWait "{{$component.Name}}" 30000 $0
{{- end }}

{{- range $component.Files }}
    File /oname={{.Name}} "{{.Source}}"
{{- end }}

{{- range $component.Directories }}
    File /r "{{ . }}\*.*"
{{- end }}

{{- if $component.Service }}
    Push $1
    !insertmacro Service_Query "{{$component.Name}}" $0 $1
    Pop $1
    ${If} $0 = 0
        !insertmacro Service_Update "{{$component.Name}}" "$OUTDIR\{{$component.ServiceExecutable.Name}} {{$component.ServiceArgs}}" "${SERVICE_DISPLAY_PREFIX} {{$component.DisplayName}}" "{{$component.ServiceStartType}}" "{{$component.ServiceDependencies}}" $0
        !insertmacro Service_SetDescription "{{$component.Name}}" "{{template "nsq" $component.Description}}" $0
    ${Else}
        !insertmacro Service_Create "{{$component.Name}}" "$OUTDIR\{{$component.ServiceExecutable.Name}} {{$component.ServiceArgs}}" "${SERVICE_DISPLAY_PREFIX} {{$component.DisplayName}}" "{{$component.ServiceStartType}}" "{{$component.ServiceDependencies}}" $0
        !insertmacro Service_SetDescription "{{$component.Name}}" "{{template "nsq" $component.Description}}" $0
    ${EndIf}
{{- end }}

{{- range $component.CreateDirectories }}
    {{ $r := conv.ToInt64 .Recursive }}
    {{ $p := .Path }}
    CreateDirectory "{{ $p }}"
    {{- range $old, $new := .Substitutions}}
    !insertmacro iCacls_Substitute "{{$p}}" "{{$old}}" "{{$new}}" {{ $r }} $0
    {{- end}}
    {{- range .GrantsRemove}}
    !insertmacro iCacls_RemoveGrant "{{$p}}" "{{.}}" {{$r}} $0
    {{- end}}
    {{- range .DenialsRemove}}
    !insertmacro iCacls_RemoveDeny "{{$p}}" "{{.}}" {{$r}} $0
    {{- end}}
    {{- range $sid, $perm := .Grants}}
    !insertmacro iCacls_Grant "{{$p}}" "{{$sid}}" "{{$perm}}" {{$r}} $0
    {{- end}}
    {{- range $sid, $perm := .Denials}}
    !insertmacro iCacls_Deny "{{$p}}" "{{$sid}}" "{{$perm}}" {{$r}} $0
    {{- end}}
    {{- if .IntegrityLevel}}
    !insertmacro iCacls_IntegrityLevel "{{$p}}" "{{.IntegrityLevel}}" "{{.IntegrityLevelInheritanceRights}}" {{$r}} $0
    {{- end}}
    {{- end }}

{{- if $component.AddToPath }}
    {{if eq $prefix "un."}}${un.EnvPath_Add}{{else}}${EnvPath_Add}{{end}} "$OUTDIR"
{{- end }}

{{- if $component.EventLog }}
{{- with $component.EventLog }}
    !insertmacro {{$prefix}}EventLog_AddSource "{{.Key}}" "{{.Source}}" "{{.SupportedTypes}}" "{{.EventMessageFile}}" "{{.CategoryMessageFile}}" "{{.ParameterMessageFile}}"
{{- end }}
{{- end }}

    Pop $0

{{- if $component.HasPostInstall }}
    !insertmacro PostInstall_{{$component.Name}} "$OUTDIR"
{{- end }}
{{end}}

{{ define "section" }}
Section {{if .DisabledByDefault}}/o{{end}} "{{if .IsHidden}}-{{end}}{{.DisplayName}}" "{{.Name}}"
    {{- if or .InstallCategories .Required }}
    SectionIn {{if .Required}}RO {{end}}{{.InstallCategories}}
    {{- end }}
    {{template "sectionInstallActions" (coll.Dict "Component" . "Prefix" "")}}
SectionEnd
{{ end }}

{{define "modifySection"}}
Section /o "un.{{if .IsHidden}}-{{end}}{{.DisplayName}}" __modify_{{.Name}}
{{- if .Required }}
    SectionIn RO
{{- end }}
SectionEnd
{{end}}

{{define "modifyGroup"}}
SectionGroup "un.{{.DisplayName}}" __modify_group_{{.Name}}
{{- range .Components }}
    {{template "modifySection" .}}
{{- end }}
{{- range .ComponentGroups }}
    {{template "modifyGroup" .}}
{{- end }}
SectionGroupEnd
{{end}}

{{define "modifySectionApply"}}
    !insertmacro un.GetProductRegistry "Components\\{{.Name}}" $0
    SectionGetFlags ${__modify_{{.Name}}} $1
    IntOp $1 $1 & ${SF_SELECTED}
    ${If} $0 == "1"
    ${AndIf} $1 == 0
        {{template "sectionDelete" .}}
    ${ElseIf} $0 == "0"
    ${AndIf} $1 != 0
        {{template "sectionInstallActions" (coll.Dict "Component" . "Prefix" "un.")}}
    ${EndIf}

    SectionGetFlags ${__modify_{{.Name}}} $0
    IntOp $0 $0 & ${SF_SELECTED}
    ${If} $0 == 0
        StrCpy $0 "0"
    ${Else}
        StrCpy $0 "1"
    ${EndIf}
    !insertmacro un.UpdateProductRegistry "Components\\{{.Name}}" "$0"
{{end}}

{{define "modifySectionInit"}}
    !insertmacro un.GetProductRegistry "Components\\{{.Name}}" $0
    ${If} $0 == "1"
        !insertmacro SelectSection ${__modify_{{.Name}}}
    ${ElseIf} $0 == "0"
        !insertmacro UnselectSection ${__modify_{{.Name}}}
    ${Else}
        !insertmacro LogError "Cannot modify installation: saved state for component {{.Name}} is missing or invalid."
        MessageBox MB_ICONSTOP "This installation cannot be modified because its component state is missing or invalid."
        Abort
    ${EndIf}
{{end}}

{{define "modifyGroupApply"}}
{{- range .Components }}
{{template "modifySectionApply" .}}
{{- end }}
{{- range .ComponentGroups }}
{{template "modifyGroupApply" .}}
{{- end }}
{{end}}

{{define "modifyGroupInit"}}
{{- range .Components }}
{{template "modifySectionInit" .}}
{{- end }}
{{- range .ComponentGroups }}
{{template "modifyGroupInit" .}}
{{- end }}
{{end}}
