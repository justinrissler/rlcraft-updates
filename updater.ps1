<#
Brings one RLCraft profile up to date with the mods and settings listed in manifest.json.
Works with CurseForge and Prism Launcher. Players start it with Update-RLCraft.cmd.

- Only touches the mods and settings in that list. Everything else in the profile is left alone.
- Checks every download against the list before changing anything.
- Moves whatever it replaces to the profile's updater-backup folder.
- Sends nothing, apart from asking GitHub for the files.
#>
param(
    [string]$ProfilePath,
    # The tests point these somewhere else
    [string]$Source = 'https://raw.githubusercontent.com/justinrissler/rlcraft-updates/main/',
    [string]$StateFolder = "$env:LOCALAPPDATA\RLCraftUpdater"
)

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$SupportedFormat = 1
$Latin1 = [Text.Encoding]::GetEncoding(28591)   # keeps every byte we don't change

# ---------- The list of updates ----------

function Get-Manifest {
    $client = New-Object Net.WebClient
    $client.Encoding = [Text.Encoding]::UTF8
    try { $manifest = $client.DownloadString($Source + 'manifest.json') | ConvertFrom-Json }
    catch { throw "Could not get the list of updates. Check your internet connection. ($($_.Exception.Message))" }
    if ($manifest.format -ne $SupportedFormat) { throw 'The list of updates needs a newer updater. Try again in ten minutes.' }
    foreach ($mod in $manifest.mods) {
        if ($mod.file -notmatch '^[\w.+-]+\.jar$') { throw "Bad file name in the list of updates: $($mod.file)" }
        if (-not ($mod.url.StartsWith('https://') -or $mod.url.StartsWith($Source))) { throw "Bad address in the list of updates: $($mod.url)" }
    }
    foreach ($config in $manifest.configs) {
        if ($config.file -notmatch '^config/' -or $config.file -match '\.\.|:') { throw "Bad file name in the list of updates: $($config.file)" }
    }
    $manifest
}

# ---------- Remembered answers ----------

function Read-State {
    $state = [pscustomobject]@{ profile = ''; optional = [pscustomobject]@{} }
    $file = Join-Path $StateFolder 'settings.json'
    if (Test-Path -LiteralPath $file) {
        try {
            $saved = [IO.File]::ReadAllText($file) | ConvertFrom-Json
            if ($saved.profile) { $state.profile = $saved.profile }
            if ($saved.optional) { $state.optional = $saved.optional }
        } catch { Write-Host 'Your saved choices could not be read, so you will be asked again.' -ForegroundColor Yellow }
    }
    $state
}

function Save-State($State) {
    [void][IO.Directory]::CreateDirectory($StateFolder)
    [IO.File]::WriteAllText((Join-Path $StateFolder 'settings.json'), ($State | ConvertTo-Json))
}

# ---------- Finding the profile ----------

# The folder holding mods and config, if this is a profile the updates are meant for
function Find-GameFolder([string]$Folder, $Manifest) {
    foreach ($sub in '', '.minecraft', 'minecraft') {
        $game = if ($sub) { Join-Path $Folder $sub } else { $Folder }
        $ok = Test-Path -LiteralPath (Join-Path $game 'mods') -PathType Container
        foreach ($need in $Manifest.profileNeeds) {
            $path = Join-Path $game $need.Replace('/', '\')
            $pattern = Split-Path $path -Leaf
            $ok = $ok -and @(Get-FileIn (Split-Path $path) | Where-Object { $_.Name -like $pattern }).Count
        }
        if ($ok) { return $game }
    }
}

function Get-FileIn([string]$Folder) {
    if (Test-Path -LiteralPath $Folder -PathType Container) { Get-ChildItem -LiteralPath $Folder -File }
}

function Get-PrismFolder {
    foreach ($root in "$env:APPDATA\PrismLauncher", "$env:USERPROFILE\scoop\persist\prismlauncher") {
        $folder = 'instances'
        $cfg = Join-Path $root 'prismlauncher.cfg'
        if (Test-Path -LiteralPath $cfg) {
            $line = Get-Content -LiteralPath $cfg | Where-Object { $_ -match '^InstanceDir=(.+)$' } | Select-Object -First 1
            if ($line) { $folder = ($line -replace '^InstanceDir=', '').Trim().Trim('"') -replace '\\\\', '\' -replace '/', '\' }
        }
        if ([IO.Path]::IsPathRooted($folder)) { $folder } else { Join-Path $root $folder }
    }
}

function Get-GameProfile($Manifest) {
    $places = @(
        [pscustomobject]@{ Launcher = 'CurseForge'; Folder = "$env:USERPROFILE\curseforge\minecraft\Instances" }
        [pscustomobject]@{ Launcher = 'CurseForge'; Folder = "$env:USERPROFILE\Documents\curseforge\minecraft\Instances" }
    )
    foreach ($folder in Get-PrismFolder) { $places += [pscustomobject]@{ Launcher = 'Prism'; Folder = $folder } }
    foreach ($place in $places) {
        if (-not (Test-Path -LiteralPath $place.Folder)) { continue }
        foreach ($dir in Get-ChildItem -LiteralPath $place.Folder -Directory) {
            $game = Find-GameFolder $dir.FullName $Manifest
            if (-not $game) { continue }
            $name = $dir.Name
            $instance = Join-Path $dir.FullName 'instance.cfg'
            if (Test-Path -LiteralPath $instance) {
                $line = Get-Content -LiteralPath $instance -Encoding UTF8 | Where-Object { $_ -match '^name=(.+)$' } | Select-Object -First 1
                if ($line) { $name = ($line -replace '^name=', '').Trim() }
            }
            $log = Join-Path $game 'logs\latest.log'
            $played = if (Test-Path -LiteralPath $log) { (Get-Item -LiteralPath $log).LastWriteTime } else { [datetime]::MinValue }
            [pscustomobject]@{ Launcher = $place.Launcher; Name = $name; Game = $game; Played = $played }
        }
    }
}

function Select-GameProfile($Manifest) {
    $found = @(Get-GameProfile $Manifest | Sort-Object Played -Descending)
    if ($found.Count) {
        Write-Host "`nRLCraft profiles, most recently played first:`n"
        for ($i = 0; $i -lt $found.Count; $i++) {
            $when = if ($found[$i].Played -eq [datetime]::MinValue) { 'never played' } else { 'played ' + $found[$i].Played.ToString('yyyy-MM-dd HH:mm') }
            Write-Host ("  {0}. {1}  [{2}, {3}]" -f ($i + 1), $found[$i].Name, $found[$i].Launcher, $when)
        }
        $ask = "`nType the number of the profile you use for our server, or paste a profile folder (Enter to cancel)"
    } else {
        $ask = "`nNo RLCraft profiles found. In your launcher, open the profile's folder and paste its path here (Enter to cancel)"
    }
    while ($true) {
        $answer = "$(Read-Host $ask)".Trim().Trim('"')
        if (-not $answer) { return }
        $number = 0
        if ([int]::TryParse($answer, [ref]$number)) {
            if ($number -ge 1 -and $number -le $found.Count) { return $found[$number - 1].Game }
        } elseif (Test-Path -LiteralPath $answer -PathType Container) {
            $game = Find-GameFolder $answer $Manifest
            if ($game) { return $game }
        }
        Write-Host 'That is not a listed number or an RLCraft profile folder.' -ForegroundColor Yellow
    }
}

# Minecraft keeps its mod files open while it runs
function Test-GameRunning([string]$Game) {
    foreach ($jar in Get-FileIn (Join-Path $Game 'mods') | Where-Object { $_.Extension -eq '.jar' }) {
        try { [IO.File]::Open($jar.FullName, 'Open', 'Read', 'None').Close() } catch [IO.IOException] { return $true }
    }
    $false
}

# ---------- Settings files ----------

# Edits a Forge config file. Returns the new text and what changed, or what it could not find. A setting that has "add", its
# type letter, is added if it isn't there yet. The game puts it in its place the next time it starts.
function Edit-ConfigText([string]$Text, $Config) {
    $output = New-Object Text.StringBuilder
    $sections = New-Object 'Collections.Generic.List[string]'
    $changes = @()
    $seen = @()
    $list = $null
    foreach ($line in [regex]::Split($Text, '(?<=\n)')) {
        $trim = $line.Trim()
        if ($null -ne $list) {
            if ($trim -eq '>') {
                $indent = $line.Substring(0, $line.IndexOf('>')).TrimEnd() + (' ' * 4 * ($sections.Count + 1))
                $ending = if ($line.EndsWith("`r`n")) { "`r`n" } else { "`n" }
                foreach ($wanted in $Config.addToList) {
                    if ($wanted.path -cne $list) { continue }
                    $seen += $wanted.path
                    foreach ($item in $wanted.items) {
                        if ($have -cnotcontains $item) {
                            [void]$output.Append("$indent$item$ending")
                            $changes += "added $item to $($list -replace '^.*\|')"
                        }
                    }
                }
                $list = $null
            } else { $have += $trim }
        } elseif ($trim.StartsWith('#')) {
            # comment
        } elseif ($trim -match '^[BSID]:"?(.*?)"?\s*<$') {
            $list = (@($sections) + $Matches[1]) -join '|'
            $have = @()
        } elseif ($trim -match '^[BSID]:(?:"([^"]*)"|([^=]*))=(.*)$') {
            $name = if ($Matches[1]) { $Matches[1] } else { $Matches[2] }
            $old = $Matches[3]
            $key = (@($sections) + $name) -join '|'
            foreach ($wanted in $Config.set) {
                if ($wanted.path -cne $key) { continue }
                $seen += $wanted.path
                if ($old -cne $wanted.value) {
                    $content = $line.TrimEnd()
                    $line = $content.Substring(0, $content.Length - $old.Length) + $wanted.value + $line.Substring($content.Length)
                    $changes += "$($key -replace '^[^|]*\|' -replace '\|', ' > ') is now $($wanted.value)"
                }
            }
        } elseif ($trim -match '^"?(.*?)"?\s*\{$') {
            $sections.Add($Matches[1])
        } elseif ($trim -eq '}') {
            $sections.RemoveAt($sections.Count - 1)
        }
        [void]$output.Append($line)
    }
    $ending = if ($Text.Contains("`r`n")) { "`r`n" } else { "`n" }
    foreach ($wanted in $Config.set) {
        if (-not $wanted.add -or $seen -ccontains $wanted.path) { continue }
        $names = $wanted.path.Split('|')
        if ($output.Length -and $output[$output.Length - 1] -ne "`n") { [void]$output.Append($ending) }
        for ($i = 0; $i -lt $names.Count - 1; $i++) { [void]$output.Append((' ' * 4 * $i) + "`"$($names[$i])`" {$ending") }
        [void]$output.Append((' ' * 4 * $i) + "$($wanted.add):`"$($names[-1])`"=$($wanted.value)$ending")
        for ($i--; $i -ge 0; $i--) { [void]$output.Append((' ' * 4 * $i) + "}$ending") }
        $seen += $wanted.path
        $changes += "$($wanted.path -replace '^[^|]*\|' -replace '\|', ' > ') is now $($wanted.value)"
    }
    $missing = @(@($Config.set) + @($Config.addToList) | Where-Object { $_ -and $seen -cnotcontains $_.path } | ForEach-Object { $_.path })
    [pscustomobject]@{ Text = $output.ToString(); Changes = $changes; Missing = $missing }
}

# ---------- Mods ----------

function Get-Sha256([string]$File) {
    $sha = [Security.Cryptography.SHA256]::Create()
    $stream = [IO.File]::OpenRead($File)
    try { -join ($sha.ComputeHash($stream) | ForEach-Object { $_.ToString('x2') }) } finally { $stream.Close() }
}

# What has to happen for one mod, or nothing if it is up to date
function Get-ModPlan([string]$Game, $Mod) {
    $target = Join-Path $Game "mods\$($Mod.file)"
    $have = (Test-Path -LiteralPath $target) -and (Get-Sha256 $target) -eq $Mod.sha256
    $old = @(Get-FileIn (Join-Path $Game 'mods') | Where-Object {
        $name = $_.Name
        ($name -like '*.jar') -and ($name -eq $Mod.file -or @($Mod.replaces | Where-Object { $name -like $_ }).Count) -and -not ($have -and $name -eq $Mod.file)
    })
    if (-not $have -or $old.Count) { [pscustomobject]@{ Mod = $Mod; Target = $target; Download = -not $have; Old = $old } }
}

function Save-Download($Mod, [string]$File) {
    Write-Host "Downloading $($Mod.file)"
    try { (New-Object Net.WebClient).DownloadFile($Mod.url, $File) }
    catch { throw "Could not download $($Mod.file), so nothing was changed. ($($_.Exception.Message))" }
    if ((Get-Sha256 $File) -ne $Mod.sha256) { throw "$($Mod.file) did not download correctly, so nothing was changed. Try again in ten minutes." }
}

# ---------- Main ----------

function Invoke-Main {
    $manifest = Get-Manifest
    $state = Read-State

    if ($ProfilePath) {
        $game = Find-GameFolder $ProfilePath $manifest
        if (-not $game) { throw "This is not an RLCraft profile folder: $ProfilePath" }
    } else {
        if ($state.profile) { $game = Find-GameFolder $state.profile $manifest }
        if ($game) {
            Write-Host "Profile: $game"
            if ("$(Read-Host 'Press Enter to update it, or type c to change your choices')".Trim() -eq 'c') {
                $game = $null
                $state.optional = [pscustomobject]@{}
            }
        }
        if (-not $game) { $game = Select-GameProfile $manifest }
        if (-not $game) { Write-Host 'Cancelled. Nothing was changed.'; return }
        $state.profile = $game
    }

    $mods = @(foreach ($mod in $manifest.mods) {
        if ($mod.optional) {
            if ($null -eq $state.optional.($mod.id)) {
                Write-Host "`nOptional: $($mod.name). $($mod.about)"
                do { $answer = "$(Read-Host 'Do you want it? (y/n)')".Trim() } until ($answer -match '^[yn]')
                $state.optional | Add-Member $mod.id ($answer -like 'y*')
            }
            if (-not $state.optional.($mod.id)) { continue }
        }
        $mod
    })
    Save-State $state

    while (Test-GameRunning $game) {
        Write-Host "`nMinecraft is open in this profile. Close it first." -ForegroundColor Yellow
        if ("$(Read-Host 'Press Enter when it is closed, or type q to quit')".Trim() -eq 'q') { Write-Host 'Nothing was changed.'; return }
    }

    # Work everything out first
    $modPlans = @(foreach ($mod in $mods) { Get-ModPlan $game $mod })
    $problems = @()
    $configPlans = @(foreach ($config in $manifest.configs) {
        $file = Join-Path $game $config.file.Replace('/', '\')
        $exists = Test-Path -LiteralPath $file
        if (-not $exists -and ($config.addToList -or @($config.set | Where-Object { -not $_.add }).Count)) { $problems += "$($config.name): $($config.file) is missing"; continue }
        $before = if ($exists) { $Latin1.GetString([IO.File]::ReadAllBytes($file)) } else { '' }
        $edit = Edit-ConfigText $before $config
        if ($edit.Missing.Count) { $problems += "$($config.name): $($config.file) has no setting called $($edit.Missing -join '; ')"; continue }
        if ($edit.Text -cne $before) { [pscustomobject]@{ Config = $config; File = $file; Exists = $exists; Text = $edit.Text; Changes = $edit.Changes } }
    })

    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $backup = Join-Path $game "updater-backup\$stamp"
    $downloads = Join-Path ([IO.Path]::GetTempPath()) "rlcraft-updater-$([guid]::NewGuid().ToString('N'))"
    $undo = New-Object 'Collections.Generic.Stack[scriptblock]'
    try {
        [void][IO.Directory]::CreateDirectory($downloads)
        foreach ($plan in $modPlans) { if ($plan.Download) { Save-Download $plan.Mod (Join-Path $downloads $plan.Mod.file) } }

        foreach ($plan in $modPlans) {
            foreach ($jar in $plan.Old) {
                $from = $jar.FullName
                $to = Join-Path $backup "mods\$($jar.Name)"
                [void][IO.Directory]::CreateDirectory((Split-Path $to))
                [IO.File]::Move($from, $to)
                $undo.Push({ [IO.File]::Move($to, $from) }.GetNewClosure())
            }
            if ($plan.Download) {
                $target = $plan.Target
                $undo.Push({ [IO.File]::Delete($target) }.GetNewClosure())
                [IO.File]::Copy((Join-Path $downloads $plan.Mod.file), $target)
            }
        }
        foreach ($plan in $configPlans) {
            $file = $plan.File
            $to = Join-Path $backup $plan.Config.file.Replace('/', '\')
            if ($plan.Exists) {
                [void][IO.Directory]::CreateDirectory((Split-Path $to))
                [IO.File]::Copy($file, $to)
                $undo.Push({ [IO.File]::Copy($to, $file, $true) }.GetNewClosure())
            } else {
                [void][IO.Directory]::CreateDirectory((Split-Path $file))
                $undo.Push({ [IO.File]::Delete($file) }.GetNewClosure())
            }
            [IO.File]::WriteAllBytes($file, $Latin1.GetBytes($plan.Text))
        }
    } catch {
        $why = $_.Exception.Message
        while ($undo.Count) {
            try { & $undo.Pop() } catch { throw "$why Some files could not be put back. The originals are in $backup" }
        }
        throw $why
    } finally {
        if (Test-Path -LiteralPath $downloads) { Remove-Item -LiteralPath $downloads -Recurse -Force }
    }

    Write-Host ''
    foreach ($plan in $modPlans) {
        if ($plan.Download) { Write-Host "Installed $($plan.Mod.name): $($plan.Mod.file)" }
        foreach ($jar in $plan.Old) { Write-Host "  moved out $($jar.Name)" }
    }
    foreach ($plan in $configPlans) {
        Write-Host "Changed $($plan.Config.name):"
        $plan.Changes | ForEach-Object { Write-Host "  $_" }
    }
    if (Test-Path -LiteralPath $backup) { Write-Host "The old files are in $backup" }
    if ($problems.Count) {
        $problems | ForEach-Object { Write-Host "Skipped $_" -ForegroundColor Yellow }
        throw 'Not everything could be updated. Send a picture of this window to the server owner.'
    }
    # The Update Notice mod tells our server this number, so that it can say when there is something newer
    [IO.File]::WriteAllText((Join-Path $game 'config\rlcraft-updates.txt'), "$($manifest.update)")
    if ($modPlans.Count -or $configPlans.Count) { Write-Host 'Done. You can start the game.' -ForegroundColor Green }
    else { Write-Host 'Everything is already up to date.' -ForegroundColor Green }
}

try { Invoke-Main } catch { Write-Host "`nError: $($_.Exception.Message)" -ForegroundColor Red; exit 1 }
