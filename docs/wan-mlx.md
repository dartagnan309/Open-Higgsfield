# Wan 2.1 1.3B on Apple silicon

Start Open Higgsfield with the project virtual environment active and FFmpeg on PATH.
Open Video, search for `MLX`, pick **Wan 2.1 1.3B (MLX)** and choose **This computer**.
Use a text prompt. This checkpoint creates silent MP4s without input frames.
The 2 and 5 second presets use 33 and 81 frames at 16 fps. Landscape is 832 × 480.
The app runs 20 UniPC steps with guidance 5.0. The worker exits after each job to release memory.

## Recreate the worker from the repository root

Use Python 3.12 on Apple silicon. The script below assumes a fresh engine folder for this worker.
The app itself can use a different Python version.

```sh
git clone --filter=blob:none --sparse https://github.com/ml-explore/mlx-examples.git engine/mlx-examples
git -C engine/mlx-examples sparse-checkout set video/wan2.1
git -C engine/mlx-examples checkout 796f5b53cab69a3d48a44233ce21aae889e94a08
python3.12 -m venv engine/wan-env
engine/wan-env/bin/python -m pip install -r engine/mlx-examples/video/wan2.1/requirements.txt 'tokenizers==0.22.2' 'mlx==0.33.0' 'torch==2.16.0'
```

Restart the app after setup. If the model files are missing, choose Download under the prompt.
The app verifies the four files from Wan-AI/Wan2.1-T2V-1.3B before using them (17.56 GB).
The worker reads these files locally from the configured models directory and keeps the text encoder in bfloat16.
