# Cài bộ cài thật, mở app, thao tác giao diện từ đầu đến cuối, rồi gỡ. Chỉ dùng trên máy CI (có ghi chính sách WebView2 vào registry của máy).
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
# CI chạy bằng quyền quản trị; đã thử biến môi trường và chính sách HKCU đều không mở được cổng, chỉ HKLM có tác dụng.
$key = 'HKLM:\Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments'
New-Item $key -Force | Out-Null; Set-ItemProperty $key $exe.Name $cdpArgs
Start-Process $exe.FullName
$ready = Wait-Port 60
if (-not $ready) { Write-Output 'LỖI: app không mở cổng điều khiển sau 60 giây' }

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
