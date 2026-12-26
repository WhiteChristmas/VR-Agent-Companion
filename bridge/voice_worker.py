"""Offline GPU worker. Only the parent owns the model selection and the IPC pipes."""
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent / "models" / "voices"
SIGNATURE = ROOT.parents[2] / "app/src/main/assets/naiwa-gaga.wav"


def cosy_reference(role):
    # Fixed paths only. A missing optional pair must never inherit Naiwa's voice.
    if role not in ("naiwa", "whale", "dragon"):
        raise ValueError("Unknown reference role")
    ref = ROOT / ("reference.wav" if role == "naiwa" else f"reference-{role}.wav")
    if role == "naiwa" and not ref.is_file():
        return SIGNATURE, "嘎嘎滴辣虾！"
    if not ref.is_file():
        raise FileNotFoundError("Missing character reference")
    transcript = ref.with_suffix(".txt").read_text(encoding="utf-8-sig").strip()
    if not transcript:
        raise ValueError("Missing reference transcript")
    return ref, transcript


def cosy_generator(model):
    loaded = set()
    initial_hop = model.model.token_hop_len

    def generate(text, role):
        if role not in loaded:
            ref, transcript = cosy_reference(role)
            model.add_zero_shot_spk("You are a helpful assistant.<|endofprompt|>" + transcript,
                                    str(ref), role)
            loaded.add(role)
        model.model.token_hop_len = initial_hop
        for item in model.inference_zero_shot(text, "", "", zero_shot_spk_id=role, stream=True):
            yield item["tts_speech"].flatten().cpu().float().numpy(), model.sample_rate

    return generate


def load(engine):
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA unavailable")
    torch.set_num_threads(4)
    if engine == "qwen":
        from qwen_tts import Qwen3TTSModel
        model = Qwen3TTSModel.from_pretrained(
            str(ROOT / "Qwen"), device_map="cuda:0", dtype=torch.bfloat16,
            attn_implementation="sdpa", local_files_only=True)

        def generate(text, preset):
            waves, rate = model.generate_custom_voice(
                text=text, language="Chinese", speaker=preset,
                max_new_tokens=min(1200, 64 + 12 * len(text)))
            yield waves[0], rate

    elif engine == "cosy":
        sys.path[:0] = [str(ROOT / "cosy-deps"), str(ROOT / "CosyVoice"),
                        str(ROOT / "CosyVoice/third_party/Matcha-TTS")]
        from cosyvoice.cli.cosyvoice import CosyVoice3
        model = CosyVoice3(str(ROOT / "FunAudioLLM"), fp16=True)
        generate = cosy_generator(model)
    else:
        raise ValueError("Unknown engine")
    return generate


def main():
    # Keep native libraries' console output off the binary protocol.
    pipe = os.fdopen(os.dup(sys.stdout.fileno()), "wb")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    import numpy as np
    import torch
    generate = load(sys.argv[1])
    for line in sys.stdin.buffer:
        request = json.loads(line)
        torch.cuda.reset_peak_memory_stats()
        for samples, rate in generate(request["text"], request["preset"]):
            if rate != 24000 or not np.isfinite(samples).all():
                raise ValueError("Invalid audio")
            if not len(samples):
                continue
            pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
            pipe.write(len(pcm).to_bytes(4, "little"))
            pipe.write(pcm)
            pipe.flush()
        pipe.write(bytes(4))
        pipe.write((torch.cuda.max_memory_allocated() // 1048576).to_bytes(4, "little"))
        pipe.flush()


if __name__ == "__main__":
    main()
