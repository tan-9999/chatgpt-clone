$root = "V:\Tan\AI\Projects\chatgpt-clone"

docker compose -f "$root\docker-compose.yml" up -d

Start-Process powershell -ArgumentList "-NoExit","-Command","cd $root\backend; .\.venv\Scripts\Activate.ps1; uvicorn config.asgi:application --reload --port 8080"
Start-Process powershell -ArgumentList "-NoExit","-Command","cd $root\frontend; npm run dev"
Start-Process powershell -ArgumentList "-NoExit","-Command","wsl -d Ubuntu-24.04 --cd ~ -- bash -ic 'source ~/vllm-env/bin/activate && vllm serve Qwen/Qwen2.5-1.5B-Instruct --host 0.0.0.0 --port 8000 --max-model-len 4096 --gpu-memory-utilization 0.80 --api-key dev-vllm-key'"