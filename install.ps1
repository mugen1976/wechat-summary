<#
wechat-summary one-line installer for Windows (PowerShell 5.1+ / 7).

  irm https://raw.githubusercontent.com/Andrew-liu/wechat-summary/main/install.ps1 | iex

With arguments:
  & ([scriptblock]::Create((irm https://raw.githubusercontent.com/Andrew-liu/wechat-summary/main/install.ps1))) -Agent claude

From a local checkout or zip:
  powershell -ExecutionPolicy Bypass -File install.ps1 -Source D:\path\to\wechat-summary
  powershell -ExecutionPolicy Bypass -File install.ps1 -Source D:\Downloads\wechat-summary-main.zip

What it does (safe to re-run; re-running = update):
  1. find Python 3.10+
  2. clone / pull / download the skill into ~/.wechat-report/skill (or use -Source in place)
  3. run `wechat_summary.py install --json`: preflight, install zstandard, link the skill
     into Codex (~/.agents/skills) and any detected Claude Code / With skills directory
It never touches WeChat, never extracts keys, and never stores chat data in the skill dir.
After the "[wechat-summary] ..." progress lines it prints one JSON object (the result of
`install --json`, or an error object with code/fix); agents should parse it and follow `next`.

This file is intentionally ASCII-only so Windows PowerShell 5.1 reads it correctly without a BOM.
#>
param(
    [string]$Agent = $(if ($env:WECHAT_SUMMARY_AGENT) { $env:WECHAT_SUMMARY_AGENT } else { 'auto' }),
    [string]$Repo = $(if ($env:WECHAT_SUMMARY_REPO) { $env:WECHAT_SUMMARY_REPO } else { 'https://github.com/Andrew-liu/wechat-summary.git' }),
    [string]$Ref = $(if ($env:WECHAT_SUMMARY_REF) { $env:WECHAT_SUMMARY_REF } else { 'main' }),
    [string]$Source = $env:WECHAT_SUMMARY_SOURCE,
    [string]$Dir = $(if ($env:WECHAT_SUMMARY_DIR) { $env:WECHAT_SUMMARY_DIR } else { Join-Path $HOME '.wechat-report\skill' }),
    [switch]$Force
)

function Write-Step([string]$msg) { Write-Host "[wechat-summary] $msg" }

function Write-Result([string]$status, [string]$code, [string]$message, [string]$fix) {
    $obj = [ordered]@{ ok = $false; status = $status; code = $code; message = $message; fix = $fix }
    Write-Output ($obj | ConvertTo-Json -Compress)
}

function Find-Python {
    $candidates = @(@('py', '-3'), @('python'), @('python3'))
    foreach ($c in $candidates) {
        $cmd = Get-Command $c[0] -ErrorAction SilentlyContinue
        if (-not $cmd) { continue }
        $pyArgs = @($c | Select-Object -Skip 1) + @('-c', 'import sys;print(sys.executable);print(int(sys.version_info>=(3,10)))')
        try { $out = @(& $cmd.Source @pyArgs 2>$null) } catch { continue }
        if ($LASTEXITCODE -eq 0 -and $out.Count -ge 2 -and "$($out[1])".Trim() -eq '1') {
            return "$($out[0])".Trim()
        }
    }
    return $null
}

function Test-SkillDir([string]$path) {
    return (Test-Path -LiteralPath (Join-Path $path 'wechat_summary.py')) -and (Test-Path -LiteralPath (Join-Path $path 'SKILL.md'))
}

# Replace $target with $new. Refuses to delete a non-empty directory that is not a skill checkout.
function Set-SkillDir([string]$new, [string]$target) {
    if (Test-Path -LiteralPath $target) {
        $items = @(Get-ChildItem -LiteralPath $target -Force)
        if ($items.Count -gt 0 -and -not (Test-SkillDir $target) -and -not $Force) {
            throw "target_not_skill:$target"
        }
        $old = "$target.old-$PID"
        Move-Item -LiteralPath $target -Destination $old
        Move-Item -LiteralPath $new -Destination $target
        Remove-Item -LiteralPath $old -Recurse -Force -ErrorAction SilentlyContinue
    } else {
        $parent = Split-Path -Parent $target
        if ($parent -and -not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent | Out-Null }
        Move-Item -LiteralPath $new -Destination $target
    }
}

function Expand-SkillZip([string]$zip, [string]$target) {
    $tmp = "$target.unzip-$PID"
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force }
    Expand-Archive -LiteralPath $zip -DestinationPath $tmp -Force
    $root = $tmp
    if (-not (Test-SkillDir $root)) {
        $sub = @(Get-ChildItem -LiteralPath $tmp -Directory | Where-Object { Test-SkillDir $_.FullName })
        if ($sub.Count -ne 1) {
            Remove-Item -LiteralPath $tmp -Recurse -Force
            throw "zip_invalid:$zip"
        }
        $root = $sub[0].FullName
    }
    Set-SkillDir $root $target
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue }
}

function Get-ZipUrl([string]$repo, [string]$ref) {
    if ($repo -match '^https://github\.com/([^/]+)/([^/]+?)(\.git)?/?$') {
        return "https://github.com/$($Matches[1])/$($Matches[2])/archive/refs/heads/$ref.zip"
    }
    return $null
}

function Invoke-Main {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 3072
    $Dir = [IO.Path]::GetFullPath($Dir)

    Write-Step 'checking Python 3.10+ ...'
    $py = Find-Python
    if (-not $py) {
        Write-Result 'needs_user' 'python_missing' 'Python 3.10+ not found.' 'Ask the user to approve: winget install -e --id Python.Python.3.12  (then open a new terminal and re-run this installer)'
        return
    }
    Write-Step "python: $py"

    $git = Get-Command git -ErrorAction SilentlyContinue
    $skillDir = $Dir
    try {
        if ($Source) {
            $src = (Resolve-Path -LiteralPath $Source).Path
            if ((Get-Item -LiteralPath $src).PSIsContainer) {
                if (-not (Test-SkillDir $src)) { throw "source_invalid:$src" }
                $skillDir = $src
                Write-Step "using local checkout in place: $src"
            } else {
                Write-Step "extracting $src -> $Dir"
                Expand-SkillZip $src $Dir
            }
        } elseif (Test-Path -LiteralPath (Join-Path $Dir '.git')) {
            Write-Step "updating $Dir (git pull) ..."
            & git -C $Dir pull --ff-only -q
            if ($LASTEXITCODE -ne 0) { throw "update_failed:$Dir" }
        } else {
            if ($git) {
                $tmp = "$Dir.clone-$PID"
                if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force }
                Write-Step "cloning $Repo ($Ref) ..."
                & git clone -q --depth 1 --branch $Ref $Repo $tmp
                if ($LASTEXITCODE -ne 0) { throw "download_failed:$Repo" }
                Set-SkillDir $tmp $Dir
            } else {
                $url = Get-ZipUrl $Repo $Ref
                if (-not $url) { throw "git_missing:$Repo" }
                $zip = Join-Path ([IO.Path]::GetTempPath()) "wechat-summary-$PID.zip"
                Write-Step "git not found, downloading $url ..."
                Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip
                Expand-SkillZip $zip $Dir
                Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue
            }
        }
    } catch {
        $raw = "$($_.Exception.Message)"
        $code = ($raw -split ':', 2)[0]
        $fixes = @{
            'repo_not_set'     = 'The installer has no repository URL. Pass -Repo <git url>, set WECHAT_SUMMARY_REPO, or use -Source <local dir or zip>.'
            'source_invalid'   = '-Source must be a wechat-summary checkout (contains wechat_summary.py and SKILL.md) or its zip.'
            'zip_invalid'      = 'The zip does not contain a wechat-summary checkout.'
            'update_failed'    = 'git pull failed (local edits or network). Ask the user before running: git -C <dir> stash  or re-run with -Force after deleting the dir.'
            'download_failed'  = 'Clone failed. Check network/proxy access to the repository, then re-run.'
            'git_missing'      = 'git is not installed and the repo is not on GitHub. Install git (winget install -e --id Git.Git) or use -Source.'
            'target_not_skill' = 'The install dir exists and is not a wechat-summary checkout. Choose another -Dir, or confirm with the user and add -Force.'
        }
        $fix = if ($fixes.ContainsKey($code)) { $fixes[$code] } else { 'See the message; fix it and re-run the same command.' }
        if (-not $fixes.ContainsKey($code)) { $code = 'install_failed' }
        Write-Result 'error' $code $raw $fix
        return
    }

    $entry = Join-Path $skillDir 'wechat_summary.py'
    $installArgs = @($entry, 'install', '--json')
    foreach ($a in ($Agent -split ',')) { if ($a.Trim()) { $installArgs += @('--agent', $a.Trim()) } }
    if ($Force) { $installArgs += '--force' }
    Write-Step "linking skill ($Agent) ..."
    & $py @installArgs
}

Invoke-Main
