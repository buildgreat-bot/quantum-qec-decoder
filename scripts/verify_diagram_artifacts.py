import os
import sys
import numpy as np
from PIL import Image


def verify_overview(png_path: str, min_w: int = 2500):
    print("\n--- Verifying System Overview Diagram Artifact ---")
    assert os.path.exists(png_path), f"Missing PNG artifact: {png_path}"
    png_bytes = os.path.getsize(png_path)
    print(f"[+] Found PNG: {png_path} ({png_bytes:,} bytes)")
    assert png_bytes > 100 * 1024, f"PNG artifact too small ({png_bytes} bytes)"

    with Image.open(png_path) as img:
        dpi = img.info.get("dpi")
        w, h = img.size
        print(f"    - Dimensions: {w} x {h} px")
        print(f"    - Color Mode: {img.mode}")
        print(f"    - DPI:        {dpi}")
        assert w >= min_w, f"Expected width >= {min_w}, got {w}"
        if dpi:
            assert round(dpi[0]) >= 299, f"Expected ~300 DPI, got {dpi[0]}"

        arr = np.array(img.convert("RGB"))
        mean_brightness = float(np.mean(arr))
        print(f"    - Mean Brightness: {mean_brightness:.1f}")
        assert 150.0 < mean_brightness < 250.0, f"Unexpected brightness {mean_brightness}"


def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.dirname(base_dir) if os.path.basename(base_dir) == "scripts" else base_dir
    figures_dir = os.path.join(repo_root, "figures")

    print("=================================================================")
    print("             Verifying Publication Diagram Artifact              ")
    print("=================================================================")

    verify_overview(os.path.join(figures_dir, "system_overview.png"), min_w=2500)

    print("\n=================================================================")
    print("         PUBLICATION DIAGRAM ARTIFACT VERIFIED (PASS)            ")
    print("=================================================================")
    return 0


if __name__ == "__main__":
    sys.exit(main())
