$base = "http://localhost:8088/api/v1"
$email = "bench$(Get-Random)@example.com"
$reg = Invoke-RestMethod -Method Post -Uri "$base/auth/register/" -ContentType "application/json" `
  -Body (@{ email = $email; password = "S3cure-pass-phrase!" } | ConvertTo-Json)
$c = Invoke-RestMethod -Method Post -Uri "$base/conversations/" -Headers @{ Authorization = "Bearer $($reg.access)" } `
  -ContentType "application/json" -Body (@{ title = "New chat" } | ConvertTo-Json)

'{"content":"Say hello in five words."}' | Set-Content -Encoding ascii bench.json

1..8 | ForEach-Object {
  $out = curl.exe -N -s -X POST "$base/conversations/$($c.id)/stream/" `
    -H "Authorization: Bearer $($reg.access)" -H "Content-Type: application/json" -d "@bench.json"
  $m = [regex]::Match(($out -join "`n"), '"ttft_ms": (\d+), "latency_ms": (\d+)')
  "{0}: first token {1} ms, total {2} ms" -f $_, $m.Groups[1].Value, $m.Groups[2].Value
  Start-Sleep -Seconds 7   # stay under the 10-messages-per-minute limit
}