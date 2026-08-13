"""Recommendation engine for the PC Upgrade Advisor.

Given a current build (CPU + GPU + resolution + use case) and a budget
preference, it decides which part is the bottleneck, finds concrete
upgrade candidates and estimates the FPS gain of each one.
"""

from data import (
    CPUS,
    GPUS,
    RESOLUTIONS,
    USE_CASES,
    PERFORMANCE_TARGET,
    REF_CPU_PRICES,
    REF_GPU_PRICES,
    MOTHERBOARDS,
    RAM_KITS,
)

BUDGET_TARGETS = {
    "Good value (smallest step up)": 1.30,
    "Balanced (+~50% performance)": 1.60,
    "Performance (+~100% performance)": 2.20,
}

# Curated list of modern CPUs used for platform-jump suggestions
# (needs a new motherboard, sometimes new DDR5 RAM).
PLATFORM_CPUS = [
    "AMD Ryzen 5 7600",
    "AMD Ryzen 5 9600X",
    "AMD Ryzen 7 7700",
    "Intel Core i5-14600K",
    "AMD Ryzen 7 9700X",
    "AMD Ryzen 7 7800X3D",
    "AMD Ryzen 7 9800X3D",
]


def estimate_fps(cpu_score: int, gpu_score: int, res_label: str, use_factor: float) -> float:
    """Rough FPS estimate (ultra settings) from CPU/GPU scores."""
    res = RESOLUTIONS.get(res_label)
    if res is None:
        res = next(
            (v for k, v in RESOLUTIONS.items() if v["label"] == res_label), None
        )
    target = PERFORMANCE_TARGET[res["label"]]
    gpu_fps = gpu_score / target["fps_norm"]
    cpu_fps = (cpu_score * use_factor) / (target["fps_norm"] * res["cpu_factor"])
    return min(gpu_fps, cpu_fps)


def analyze(cpu_name: str, gpu_name: str, res_label: str, use_case: str) -> dict:
    cpu = CPUS[cpu_name]
    gpu = GPUS[gpu_name]
    res = RESOLUTIONS[res_label]
    use_factor = USE_CASES[use_case]

    eff_cpu = cpu["score"] * res["cpu_factor"] * use_factor
    eff_gpu = gpu["score"] * res["gpu_factor"]

    if eff_gpu > eff_cpu:
        side, pct = "CPU", (1 - eff_cpu / eff_gpu) * 100
    else:
        side, pct = "GPU", (1 - eff_gpu / eff_cpu) * 100

    est_fps = estimate_fps(cpu["score"], gpu["score"], res_label, use_factor)

    return {
        "cpu": cpu,
        "gpu": gpu,
        "res": res,
        "side": side,
        "pct": pct,
        "est_fps": est_fps,
        "use_factor": use_factor,
        "target": PERFORMANCE_TARGET[res["label"]],
    }


def verdict(pct: float) -> str:
    if pct <= 5:
        return "Excellent balance"
    if pct <= 10:
        return "Good balance, small bottleneck"
    if pct <= 15:
        return "Noticeable bottleneck"
    if pct <= 25:
        return "Significant bottleneck"
    return "Severe bottleneck"


def psu_wattage(cpu_tdp: int, gpu_tdp: int) -> int:
    import math

    total = cpu_tdp + gpu_tdp
    watts = int(math.ceil((total + 150) / 50.0) * 50)
    return max(watts, 500)


def check_compatibility(
    cpu_name: str, mb_name: str, ram_name: str, gpu_name: str
) -> list[tuple[str, str]]:
    """Return a list of (level, message) notes about the build.

    level is one of: "error", "warn", "info", "success".
    """
    cpu = CPUS[cpu_name]
    mb = MOTHERBOARDS[mb_name]
    ram = RAM_KITS[ram_name]
    gpu = GPUS[gpu_name]
    issues: list[tuple[str, str]] = []

    if cpu["socket"] != mb["socket"]:
        issues.append(
            (
                "error",
                f"**Socket mismatch:** CPU is **{cpu['socket']}** but the "
                f"motherboard is **{mb['socket']}**. They are physically incompatible.",
            )
        )
    if ram["type"] != mb["memory_type"]:
        issues.append(
            (
                "error",
                f"**RAM type mismatch:** motherboard supports **{mb['memory_type']}** "
                f"but the selected kit is **{ram['type']}**. "
                f"A {mb['memory_type']} kit is required.",
            )
        )
    else:
        if ram["speed"] > mb["memory_speed"]:
            issues.append(
                (
                    "warn",
                    f"**RAM speed note:** the kit is **{ram['speed']} MT/s** but the "
                    f"motherboard officially supports up to **{mb['memory_speed']} MT/s**. "
                    "It will run at the supported speed (XMP/EXPO overclocking may still reach higher).",
                )
            )
        if ram["speed"] > cpu["memory_speed"] and ram["type"] == cpu["memory_type"]:
            issues.append(
                (
                    "info",
                    f"CPU natively supports up to **{cpu['memory_speed']} MT/s**. "
                    "Faster RAM will work but only with an enabled memory profile.",
                )
            )
    if cpu["memory_type"] != mb["memory_type"]:
        issues.append(
            (
                "error",
                f"**Memory support mismatch:** the **{cpu_name}** officially supports "
                f"**{cpu['memory_type']}**, while the motherboard is **{mb['memory_type']}**.",
            )
        )
    if gpu["tdp"] >= 450:
        issues.append(
            (
                "info",
                "**High-power GPU detected.** Make sure your power supply has the "
                "required 12VHPWR/16-pin cable and enough capacity.",
            )
        )
    return issues


def _cpu_option(name: str, info: dict, kind: str = "socket") -> dict:
    spec = CPUS[name]
    new_fps = estimate_fps(
        spec["score"], info["gpu"]["score"], info["res"]["label"], info["use_factor"]
    )
    gain = (new_fps - info["est_fps"]) / info["est_fps"] * 100 if info["est_fps"] else 0
    return {
        "kind": kind,
        "name": name,
        "score": spec["score"],
        "price_ref": REF_CPU_PRICES.get(name),
        "gain_pct": gain,
        "new_fps": new_fps,
        "extra": f"{spec['socket']} · {spec['cores']}C/{spec['threads']}T",
    }


def _gpu_option(name: str, info: dict) -> dict:
    spec = GPUS[name]
    new_fps = estimate_fps(
        info["cpu"]["score"], spec["score"], info["res"]["label"], info["use_factor"]
    )
    gain = (new_fps - info["est_fps"]) / info["est_fps"] * 100 if info["est_fps"] else 0
    vram_note = ""
    if spec["vram"] > info["gpu"]["vram"]:
        vram_note = f" (+{spec['vram'] - info['gpu']['vram']} GB VRAM)"
    return {
        "kind": "gpu",
        "name": name,
        "score": spec["score"],
        "price_ref": REF_GPU_PRICES.get(name),
        "gain_pct": gain,
        "new_fps": new_fps,
        "extra": f"{spec['vram']} GB VRAM{vram_note} · TDP {spec['tdp']}W",
    }


def _pick_platform(cpu: dict, threshold: float) -> str | None:
    """Cheapest modern CPU that reaches the score target, or None."""
    for name in PLATFORM_CPUS:
        spec = CPUS[name]
        if spec["score"] >= threshold and spec["score"] > cpu["score"]:
            return name
    return None


def recommend(cpu_name: str, gpu_name: str, res_label: str, use_case: str, budget: str) -> dict:
    info = analyze(cpu_name, gpu_name, res_label, use_case)
    multiplier = BUDGET_TARGETS[budget]
    cpu = info["cpu"]
    gpu = info["gpu"]

    result = {
        "info": info,
        "verdict": verdict(info["pct"]),
        "primary": None,
        "options": [],
        "notes": [],
    }

    cpu_threshold = cpu["score"] * multiplier
    gpu_threshold = gpu["score"] * multiplier

    # ---- candidate pools (independent of which side is the bottleneck)
    socket_cands = [
        o
        for name, spec in CPUS.items()
        if spec["socket"] == cpu["socket"]
        and spec["score"] > cpu["score"]
        and spec["score"] >= cpu_threshold
        for o in [_cpu_option(name, info)]
    ]
    socket_cands.sort(key=lambda o: o["score"])

    platform_name = _pick_platform(cpu, cpu_threshold)
    platform_opt = _cpu_option(platform_name, info, kind="platform") if platform_name else None

    gpu_cands = [
        o
        for name, spec in GPUS.items()
        if spec["score"] > gpu["score"] and spec["score"] >= gpu_threshold
        for o in [_gpu_option(name, info)]
    ]
    gpu_cands.sort(key=lambda o: o["price_ref"] if o["price_ref"] else 10 ** 9)

    if info["side"] == "CPU":
        result["primary"] = "cpu"
        strong = [o for o in socket_cands if o["gain_pct"] >= 5]

        if strong:
            best = strong[0]
            opts = [best]
            fastest = max(socket_cands, key=lambda o: o["score"])
            if fastest["name"] != best["name"]:
                opts.append(fastest)
            result["options"] = opts
            result["notes"].append(
                "Same-socket drop-in upgrade - no motherboard change needed."
            )
        elif platform_opt:
            result["options"] = [platform_opt]
            result["notes"].append(
                "Platform upgrade: the recommended CPU needs a new motherboard "
                "(and possibly DDR5 RAM). Budget the extra cost."
            )
        elif gpu_cands:
            result["options"] = gpu_cands[:2]
            result["notes"].append(
                f"No worthwhile CPU upgrade - the {gpu_name} is the real cap. "
                "Upgrade the GPU instead."
            )
        else:
            result["notes"].append("top")
    else:
        result["primary"] = "gpu"
        if gpu_cands:
            result["options"] = gpu_cands[:2]
            if gpu["vram"] < 12:
                result["notes"].append(
                    "A card with 12GB+ VRAM is recommended for modern games "
                    "at higher settings and future titles."
                )
        elif platform_opt or socket_cands:
            result["options"] = [platform_opt] if platform_opt else socket_cands[:2]
            result["notes"].append(
                "Your GPU is already near the top - a CPU upgrade is the only "
                "meaningful step left."
            )
        else:
            result["notes"].append("top")

    if (
        result["primary"] == "cpu"
        and result["options"]
        and result["options"][0]["kind"] != "gpu"
        and result["options"][0]["gain_pct"] < 5
    ):
        result["notes"].append(
            f"Your FPS is currently capped by the {gpu_name} at this resolution "
            "and settings - a CPU upgrade alone gains little unless you also "
            "upgrade the GPU."
        )

    if info["pct"] <= 8 and result["options"]:
        result["notes"].append(
            f"The build is well balanced ({info['pct']:.0f}% bottleneck) - "
            "the upgrade is optional, not urgent."
        )

    return result
