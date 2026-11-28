param([Parameter(Mandatory)][ValidateSet('sessions','project','block')][string]$Action)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)

function Read-PlcGroup($Group, $Parents, $Kind) {
    $items = if ($Kind -eq 'block') { $Group.Blocks } else { $Group.TagTables }
    foreach ($item in $items) {
        $row = [ordered]@{ kind = $Kind; groups = @($Parents); name = $item.Name }
        if ($Kind -eq 'block') {
            $row.number = $item.Number
            $row.type = $item.GetType().Name
            $row.language = [string]$item.ProgrammingLanguage
            $row.consistent = $item.IsConsistent
            $row.know_how_protected = $item.IsKnowHowProtected
        } else {
            $row.tag_count = $item.Tags.Count
        }
        $row
    }
    foreach ($child in $Group.Groups) {
        Read-PlcGroup $child (@($Parents) + $child.Name) $Kind
    }
}

function Find-PlcSoftware($Items) {
    foreach ($item in $Items) {
        $container = $getContainer.Invoke($item, $null)
        if ($container -and $container.Software -is [Siemens.Engineering.SW.PlcSoftware]) {
            $container.Software
        }
        Find-PlcSoftware $item.DeviceItems
    }
}

function Read-Devices($Devices, $Groups) {
    foreach ($device in $Devices) {
        if ($Action -eq 'block') {
            if ($device.Name -ceq $request.device) {
                foreach ($plc in (Find-PlcSoftware $device.DeviceItems)) {
                    if ($plc.Name -cne $request.plc) { continue }
                    $group = $plc.BlockGroup
                    foreach ($part in $request.groups) {
                        $group = $group.Groups.Find([string]$part)
                        if ($null -eq $group) { break }
                    }
                    if ($group) {
                        $block = $group.Blocks.Find([string]$request.block)
                        if ($block) { $block }
                    }
                }
            }
            continue
        }
        [ordered]@{
            name = $device.Name
            groups = @($Groups)
            items = @($device.DeviceItems | ForEach-Object { $_.Name })
            plc_software = @(foreach ($plc in (Find-PlcSoftware $device.DeviceItems)) {
                [ordered]@{
                    name = $plc.Name
                    blocks = @(Read-PlcGroup $plc.BlockGroup @() 'block')
                    tag_tables = @(Read-PlcGroup $plc.TagTableGroup @() 'tag_table')
                }
            })
        }
    }
}

function Read-DeviceGroup($Group, $Parents) {
    $names = @($Parents) + $Group.Name
    Read-Devices $Group.Devices $names
    foreach ($child in $Group.Groups) { Read-DeviceGroup $child $names }
}

try {
    $request = [Console]::In.ReadToEnd() | ConvertFrom-Json
    [void][Reflection.Assembly]::LoadFrom($request.dll)
    if ($Action -eq 'sessions') {
        $rows = foreach ($session in [Siemens.Engineering.TiaPortal]::GetProcesses()) {
            [ordered]@{ pid = $session.Id; mode = [string]$session.Mode; project = [string]$session.ProjectPath }
        }
        $result = @{ sessions = @($rows | Where-Object { $_ }) }
    } else {
        $getContainer = [Siemens.Engineering.IEngineeringServiceProvider].GetMethod('GetService').MakeGenericMethod([Siemens.Engineering.HW.Features.SoftwareContainer])
        $tia = [Siemens.Engineering.TiaPortal]::new([Siemens.Engineering.TiaPortalMode]::WithoutUserInterface)
        try {
            $mode = if ($Action -eq 'block') { [Siemens.Engineering.ProjectOpenMode]::Primary } else { [Siemens.Engineering.ProjectOpenMode]::Secondary }
            $project = $tia.Projects.Open([IO.FileInfo]$request.path, $null, $mode)
            try {
                $devices = @(
                    Read-Devices $project.Devices @()
                    foreach ($group in $project.DeviceGroups) { Read-DeviceGroup $group @() }
                    if ($project.UngroupedDevicesGroup) { Read-DeviceGroup $project.UngroupedDevicesGroup @() }
                )
                if ($Action -eq 'block') {
                    if ($devices.Count -ne 1) { throw "Esperado um bloco correspondente. Encontrados: $($devices.Count)." }
                    $devices[0].Export([IO.FileInfo]$request.target, [Siemens.Engineering.ExportOptions]::WithDefaults)
                    $result = @{ exported = $true; name = $devices[0].Name }
                } else {
                    $result = [ordered]@{ name = $project.Name; path = [string]$project.Path; primary = $project.IsPrimary; devices = $devices }
                }
            } finally { $project.Close() }
        } finally { $tia.Dispose() }
    }
    [Console]::WriteLine((ConvertTo-Json -InputObject $result -Depth 32 -Compress))
} catch {
    [Console]::Error.WriteLine($_.Exception.GetBaseException().Message)
    exit 1
}
