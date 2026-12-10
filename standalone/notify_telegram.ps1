param(
    [string]$MessageFile = 'd:\AI STUFF\testproject\standalone\latest_telegram.txt'
)

$ErrorActionPreference = 'Stop'
$utf8 = [System.Text.UTF8Encoding]::new($false)

$envMap = @{}
Get-Content 'D:\AI STUFF\ALGO TRADING NEW\.env' | ForEach-Object {
    if ($_ -match '^\s*([^#=]+?)\s*=\s*(.*)\s*$') {
        $envMap[$matches[1].Trim()] = $matches[2].Trim().Trim('"').Trim("'")
    }
}

$token = $envMap['TELEGRAM_BOT_TOKEN']
$chatId = $envMap['TELEGRAM_CHAT_ID']
if (-not $token -or -not $chatId) {
    throw 'Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID in D:\AI STUFF\ALGO TRADING NEW\.env'
}

$msg = [System.IO.File]::ReadAllText($MessageFile, $utf8)
$body = @{
    chat_id    = $chatId
    text       = $msg
    parse_mode = 'Markdown'
} | ConvertTo-Json -Compress

$resp = Invoke-RestMethod -Uri "https://api.telegram.org/bot$token/sendMessage" -Method Post -ContentType 'application/json; charset=utf-8' -Body ([System.Text.Encoding]::UTF8.GetBytes($body))
Write-Output "SENT_OK message_id=$($resp.result.message_id)"
