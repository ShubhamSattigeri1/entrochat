$body = '{"display_name": "TestUser"}'
$response = Invoke-RestMethod -Uri 'http://localhost:8000/api/participants' -Method Post -Body $body -ContentType 'application/json'
Write-Host $response