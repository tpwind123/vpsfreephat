# Cài bộ cài thật, mở app, thao tác giao diện từ đầu đến cuối, rồi gỡ. Chỉ dùng trên máy CI (có ghi registry của người dùng hiện tại).
param([Parameter(Mandatory)][string]$Setup, [Parameter(Mandatory)][string]$Video, [string]$Shots = 'anh-chup')
$ErrorActionPreference = 'Stop'
$fail = $false
$port = 9222
$cdpArgs = "--remote-debugging-port=$port --autoplay-policy=no-user-gesture-required"

Start-Process (Resolve-Path $Setup) -ArgumentList '/S' -Wait
$dir = "$env:LOCALAPPDATA\AI Affiliate Video Cutter"
$exe = Get-ChildItem "$dir\*.exe" | Where-Object Name -NotLike 'unins*' | Select-Object -First 1
if (-not $exe) { throw "Không thấy ứng dụng trong $dir" }
Write-Output "✓ Đã cài: $($exe.FullName)"

# Bỏ ffmpeg của máy CI khỏi PATH: app phải dùng bản đi kèm.
$env:PATH = ($env:PATH -split ';' | Where-Object { $_ -notlike '*ffmpeg*' }) -join ';'
function Wait-Port([int]$seconds) {
  for ($i = 0; $i -lt $seconds; $i++) { try { Invoke-RestMethod "http://127.0.0.1:$port/json/version" -TimeoutSec 2 | Out-Null; return $true } catch { Start-Sleep 1 } }
  $false
}
function Stop-App {
  Get-Process $exe.BaseName -ErrorAction SilentlyContinue | Stop-Process -Force
  Start-Sleep 6
}
$env:WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS = $cdpArgs
function Set-Policy([string]$root) {
  $key = "${root}:\Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments"
  New-Item $key -Force | Out-Null; Set-ItemProperty $key $exe.Name $cdpArgs
}
$ways = [ordered]@{
  'biến môi trường' = { Start-Process $exe.FullName }
  'chính sách cấp máy' = { Set-Policy HKLM; Start-Process $exe.FullName }
  'thư mục dữ liệu riêng' = { $env:WEBVIEW2_USER_DATA_FOLDER = "$env:TEMP\wv2-thu"; Start-Process $exe.FullName }
}
$ready = $false
foreach ($w in $ways.GetEnumerator()) {
  & $w.Value
  $ready = Wait-Port 20
  Write-Output "Mở app bằng [$($w.Key)]: cổng điều khiển $(if ($ready) { 'đã mở' } else { 'KHÔNG mở' })"
  if ($ready) { break }
  Get-CimInstance Win32_Process -Filter "Name='msedgewebview2.exe'" | Where-Object { $_.CommandLine -notmatch '--type=' } | ForEach-Object { "  $($_.CommandLine)" }
  Get-NetTCPConnection -State Listen | Where-Object { $_.LocalPort -in $port, 9223 -or (Get-Process -Id $_.OwningProcess).Name -match 'webview|aivc' } | ForEach-Object { "  nghe $($_.LocalAddress):$($_.LocalPort) $((Get-Process -Id $_.OwningProcess).Name)" }
  Stop-App
}

if ($ready) {
  node desktop/e2e/golden.cjs --cdp "http://127.0.0.1:$port" --video $Video --install 1 --timeout 1500 --shots $Shots
  if ($LASTEXITCODE) { $fail = $true }
} else { $fail = $true }

Stop-App
if (Get-Process aivc-backend -ErrorAction SilentlyContinue) { Write-Output 'LỖI: backend còn chạy sau khi app bị tắt đột ngột'; $fail = $true } else { Write-Output '✓ Backend tự tắt khi app bị tắt đột ngột' }
if ($fail) { Get-Content "$env:LOCALAPPDATA\AIAffiliateCutter\logs\backend.log" -Tail 60 -ErrorAction SilentlyContinue }
Start-Process "$dir\uninstall.exe" -ArgumentList '/S' -Wait; Start-Sleep 5
if (Test-Path "$dir\backend\aivc-backend.exe") { Write-Output 'LỖI: gỡ cài đặt còn sót backend'; $fail = $true } else { Write-Output '✓ Gỡ cài đặt sạch' }
if (Test-Path "$env:LOCALAPPDATA\AIAffiliateCutter\db\app.db") { Write-Output '✓ Gỡ cài đặt giữ dữ liệu người dùng' } else { Write-Output 'LỖI: gỡ cài đặt làm mất dữ liệu người dùng'; $fail = $true }
exit [int]$fail
