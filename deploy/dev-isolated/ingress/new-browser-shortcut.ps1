param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9][A-Za-z0-9.-]+[A-Za-z0-9]$')][string]$DnsName,
    [Parameter(Mandatory=$true)][System.Net.IPAddress]$TailscaleIP,
    [ValidateRange(1,65535)][int]$Port = 28443
)
$ErrorActionPreference = 'Stop'
$bytes = $TailscaleIP.GetAddressBytes()
if ($bytes.Length -ne 4 -or $bytes[0] -ne 100 -or $bytes[1] -lt 64 -or $bytes[1] -gt 127) {
    throw '必須使用既有 Tailscale 私有 IPv4，不建立新網路權限。'
}
$candidates = @(
    "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
    "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
)
$browser = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $browser) { throw '未找到既有 Edge／Chrome；不會安裝工具。' }
$client = New-Object System.Net.Sockets.TcpClient
try {
    $task = $client.ConnectAsync($TailscaleIP, $Port)
    if (-not $task.Wait(5000) -or -not $client.Connected) {
        throw '這台電腦尚無既有 Tailscale 路徑，請確認現有 Tailscale 登入；不變更路由或防火牆。'
    }
} finally { $client.Dispose() }
# 只建立目前使用者的獨立瀏覽器設定及桌面捷徑；不改系統 DNS／hosts／TLS 信任。
$profile = Join-Path $env:LOCALAPPDATA 'KMDevPrivateHTTPS'
$desktop = [Environment]::GetFolderPath('Desktop')
$file = Join-Path $desktop 'KM DEV HTTPS.lnk'
$number = 1
while (Test-Path -LiteralPath $file) {
    $file = Join-Path $desktop ("KM DEV HTTPS ({0}).lnk" -f $number)
    $number++
}
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($file)
$link.TargetPath = $browser
$link.Arguments = '--user-data-dir="{0}" --host-resolver-rules="MAP {1} {2}" "https://{1}:{3}/control-login.html"' -f $profile,$DnsName,$TailscaleIP,$Port
$link.Description = 'KM DEV 私有 HTTPS；保留完整憑證驗證與登入，不需 SSH Tunnel。'
$link.Save()
Start-Process -FilePath $file
Write-Host '已建立桌面捷徑。以後直接點選，不需管理者權限或 SSH Tunnel。'
