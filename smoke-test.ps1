$base = "http://localhost:8088/api/v1"
$email = "smoke$(Get-Random)@example.com"

Write-Host "health:"; Invoke-RestMethod "$base/health/"

$reg = Invoke-RestMethod -Method Post -Uri "$base/auth/register/" -ContentType "application/json" `
  -Body (@{ email = $email; password = "S3cure-pass-phrase!" } | ConvertTo-Json)
$h = @{ Authorization = "Bearer $($reg.access)" }

$c = Invoke-RestMethod -Method Post -Uri "$base/conversations/" -Headers $h -ContentType "application/json" `
  -Body (@{ title = "New chat" } | ConvertTo-Json)

'{"content":"Say hello in five words."}' | Set-Content -Encoding ascii smoke.json
Write-Host "stream (events should arrive one by one):"
curl.exe -N -s -X POST "$base/conversations/$($c.id)/stream/" -H "Authorization: Bearer $($reg.access)" -H "Content-Type: application/json" -d "@smoke.json"