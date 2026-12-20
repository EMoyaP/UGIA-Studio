$ErrorActionPreference = 'Stop'
$app = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$homeRoot = [IO.Path]::GetFullPath((Join-Path $app '..'))
$data = Join-Path $homeRoot 'Data'
$logs = Join-Path $data 'logs'
$temp = Join-Path $data 'temp'
$cargoHome = Join-Path $data 'cargo-cache'
$projects = Join-Path $homeRoot 'workspaces'
$launchData = Join-Path $data 'PolyStrata\studio-test'
$studioPy = Join-Path $app 'runtime\python\python.exe'
$studio = Join-Path $app 'app.py'
$model = Join-Path $homeRoot 'Models\Qwen4-35B-A3B-Uncensored-Q4_K_M\Qwen4-35B-A3B-Uncensored-Q4_K_M.gguf'
$studioPort = 8765
$manifest = Join-Path $launchData 'studio-processes.json'
foreach ($f in @($studioPy,$studio,$model)) {
    if (-not (Test-Path -LiteralPath $f -PathType Leaf)) { throw "Falta un componente de UG.IA Studio: $f" }
}
New-Item -ItemType Directory -Force -Path $logs,$temp,$projects,$launchData,$cargoHome | Out-Null
$env:PYTHONUTF8='1'
$env:NEMOTRON_MODEL='qwen4-35b-a3b-uncensored-q4_k_m'
$env:NEMOTRON_LLM_PORT='8088'
$env:NEMOTRON_PORT=[string]$studioPort
$env:NEMOTRON_DATA=$data
$env:NEMOTRON_PROJECTS=$projects
$env:UGIA_RUNTIME_ENGINE='strata'
$env:UGIA_VISION_PORT='8088'
$env:UGIA_VISION_MODEL='qwen4-35b-a3b-uncensored-q4_k_m'
$env:UGIA_CODEX_EXE=Join-Path $app 'agent\codex.exe'
$env:UGIA_CODEX_SHA256='ab1015a9ca50a0cb7cbc97a80b7d4f8f91472a5f9d66c44db25eb357b9d56f50'
$env:CODEX_HOME=Join-Path $data 'CodexHome'
$env:UGIA_LOCAL_API_KEY='local-polystrata-only'
$env:TEMP=$temp
$env:TMP=$temp
$env:HF_HUB_OFFLINE='1'
$env:TRANSFORMERS_OFFLINE='1'
function Get-Api([string]$url, [int]$timeout=12) { try { Invoke-RestMethod -Uri $url -TimeoutSec $timeout } catch { $null } }
$statusUrl = "http://127.0.0.1:$studioPort/api/status"
$apiStatus = Get-Api $statusUrl
if (-not $apiStatus) {
    if (Get-NetTCPConnection -LocalPort $studioPort -State Listen -ErrorAction SilentlyContinue) {
        for ($i = 0; $i -lt 20 -and -not $apiStatus; $i++) {
            Start-Sleep -Seconds 1
            $apiStatus = Get-Api $statusUrl
        }
        if (-not $apiStatus) { throw 'El servicio local de UG.IA Studio ocupa su puerto, pero no respondió a la comprobación de salud.' }
    }
}
if (-not $apiStatus) {
    $stamp=Get-Date -Format 'yyyyMMdd-HHmmss'
    $out=Join-Path $logs "studio-$stamp.out.log"
    $err=Join-Path $logs "studio-$stamp.err.log"
    $proc=Start-Process -FilePath $studioPy -ArgumentList ('"' + $studio + '"') -WorkingDirectory $app -PassThru -WindowStyle Hidden -RedirectStandardOutput $out -RedirectStandardError $err
    if (Test-Path -LiteralPath $manifest) { $m=Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json }
    else { $m=[pscustomobject]@{created=(Get-Date).ToString('o');engine_pid=$null;engine_port=8088;studio_pid=$null;studio_port=$studioPort;image_pid=$null;image_port=8188} }
    $m.studio_pid=$proc.Id
    $m | ConvertTo-Json | Set-Content -LiteralPath $manifest -Encoding UTF8
    for ($i=0; $i -lt 30; $i++) {
        $proc.Refresh()
        if ($proc.HasExited) { throw "UG.IA Studio se cerró al iniciar. Consulta $err" }
        if (Get-Api $statusUrl) { break }
        Start-Sleep -Seconds 1
    }
    if (-not (Get-Api $statusUrl)) { throw "UG.IA Studio no respondió. Consulta $err" }
}
$nativeUi = Join-Path $app 'native-studio\staged-target\release\ugia-studio-native.exe'
if (-not (Test-Path -LiteralPath $nativeUi -PathType Leaf)) { throw "Falta la interfaz nativa de UG.IA Studio: $nativeUi" }
$nativeRunning = Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'ugia-studio-native.exe' -and $_.ExecutablePath -eq $nativeUi } | Select-Object -First 1
if (-not $nativeRunning) { Start-Process -FilePath $nativeUi -WorkingDirectory (Split-Path -Parent $nativeUi) }

