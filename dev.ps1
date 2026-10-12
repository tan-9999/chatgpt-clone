$global:base = "http://localhost:8080/api/v1"

function global:Get-Token($email, $pw) {
  (Invoke-RestMethod -Method Post -Uri "$base/auth/login/" -ContentType "application/json" `
    -Body (@{email=$email; password=$pw} | ConvertTo-Json)).access
}

function global:api($method, $path, $tok, $body = $null) {
  $h = @{ Authorization = "Bearer $tok" }
  if ($body) { Invoke-RestMethod -Method $method -Uri "$base$path" -Headers $h -ContentType "application/json" -Body ($body | ConvertTo-Json -Depth 5) }
  else       { Invoke-RestMethod -Method $method -Uri "$base$path" -Headers $h }
}