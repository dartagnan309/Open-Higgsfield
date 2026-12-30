"""Isolated Apple MLX worker for Wan 2.1 T2V 1.3B. Only reads downloaded weights."""
import json
import sys
import time
from pathlib import Path


def main():
    started = time.monotonic()
    source, folder, spec, output = map(Path, sys.argv[1:])
    job = json.loads(spec.read_text())
    sys.path.insert(0, str(source))
    import mlx.core as mx
    import torch
    from wan import WanPipeline, utils

    mx.set_default_device(mx.gpu)
    mx.set_cache_limit(0)
    # The upstream example uses HF Hub. Resolve only the pinned files the app verified.
    utils._hf_download = lambda repo, filename: str(folder / Path(filename).name)
    original_load = utils._load_weights

    def load(path):
        if not path.endswith("bf16.pth"):
            return original_load(path)
        # Preserve bfloat16 instead of expanding the 11 GB encoder to 22 GB.
        state = torch.load(path, map_location="cpu", weights_only=True, mmap=True)
        return {k: mx.array(v.view(torch.uint16).numpy()).view(mx.bfloat16)
                if v.dtype == torch.bfloat16 else mx.array(v.numpy()) for k, v in state.items()}

    utils._load_weights = load
    model = WanPipeline("t2v-1.3B", checkpoint=str(folder / "diffusion_pytorch_model.safetensors"))
    model.flow.set_dtype(mx.bfloat16)
    steps = job["steps"]
    latents = model.generate_latents(
        job["prompt"], negative_prompt="Text, watermarks, blurry image, JPEG artifacts",
        size=tuple(job["size"]), frame_num=job["count"], num_steps=steps,
        guidance=5.0, shift=5.0, seed=job["seed"])
    mx.eval(next(latents))
    del model.t5
    mx.clear_cache()
    print(f"Encoded prompt after {time.monotonic()-started:.1f}s", flush=True)
    for step, x in enumerate(latents, 1):
        mx.eval(x)
        print(f"Step {step}/{steps} after {time.monotonic()-started:.1f}s", flush=True)
    del model.flow
    mx.clear_cache()
    frames = model.decode(x)
    mx.eval(frames)
    if not utils.save_video(frames, str(output), fps=16):
        raise RuntimeError("FFmpeg failed to encode Wan output")
    print(f"MLX peak {mx.get_peak_memory()/2**30:.2f} GiB", flush=True)


if __name__ == "__main__":
    main()
