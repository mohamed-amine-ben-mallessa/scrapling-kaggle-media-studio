<div align="center">

<img src="../assets/logos/instagram.svg" width="52" height="52" alt="Instagram"/>
&nbsp;&nbsp;
<img src="../assets/logos/whisper_vlm.svg" width="52" height="52" alt="Whisper VLM OpenCV"/>
&nbsp;&nbsp;
<img src="../assets/logos/kaggle.svg" width="52" height="52" alt="Kaggle T4 GPU"/>

# ReelForensics V2 — Multimodal Reverse Engineering & UHD "Creator DNA" Boards

**Frame-by-frame deconstruction (`OpenCV` saliency/bokeh + `EasyOCR` typography `#HEX` + `Whisper` WPM + `Qwen2.5-VL-3B` / `BLIP`) with automatic generation of `3080 × 2940 px` analytics boards + an interactive HTML5 studio.**

[Back to the main monorepo](../README.md) · [Français](../README.fr.md)

</div>

---

## Anatomy of the V2 Forensic Pipeline

1. **`forensic_analyzer.py` — Cinematographic & Audio Engine**:
   - **Cut detection & camera dynamics**: inter-frame HSV histograms + Farnebäck dense optical flow (`cuts/min`, average shot length `ASL`, cut density in the `0–3 s` Hook, *Static / Punch-In / Pan / Handheld* classification).
   - **`DeepFrameInspector` (Framing, Saliency & Bokeh)**: normalized spectral saliency map `(fx, fy)`, multi-scale face detection, composition rule (*Rule of Thirds*, *Symmetrical Centering*, *Vertical 50/50 Split-Screen*) and subject/background Laplacian sharpness ratio (*pronounced Bokeh* vs *Deep Focus*).
   - **Colorimetry & HSV Harmony (36 bins)**: K-Means extraction of the `6` dominant `#HEX` colors + automatic classification (*Teal & Orange*, *Complementary*, *Analogous*, *Monochrome*).
   - **Subtitle Typography & Colors (`EasyOCR`)**: native support for `French`, `English` and `Arabic RTL` (`raqm` / `python-bidi`), stroke-weight measurement (*Regular / Bold / Extra-Bold*), solid pill detection and extraction of text/background `#HEX` codes.
   - **Script & Speech Rate (`Whisper`)**: word-level timestamped transcription, precise speech-rate computation (`words/min`) and temporal alignment under every storyboard thumbnail.
2. **`board_renderer.py` — UHD Graphics Rendering (`3080 × 2940 px`)**:
   - Renders a high-density editorial board including pacing KPIs, a dual Audio Energy + Optical Motion curve with cut markers, an annotated `8`-shot storyboard (saliency crosshair + rule-of-thirds grid + local `#HEX` swatches + spoken excerpt), the Color/Typo DNA and an AI Replication Recipe.
3. **`html_frame_inspector.py` — Interactive HTML5 Studio**:
   - A standalone, network-free application to inspect every shot, filter by creator and copy `#HEX` codes in one click.

---

## Sample Generated Boards (`3080 × 2940 px`)

<div align="center">
  <img src="../assets/boards/board_tech_editorial_v2.png" alt="Tech Editorial V2 forensic board" width="100%"/>
  <br/><br/>
  <img src="../assets/boards/board_cinema_hypercut_v2.png" alt="Cinema Hypercut V2 forensic board" width="100%"/>
  <br/><br/>
  <img src="../assets/boards/board_dark_minimal_arabic_v2.png" alt="Dark Minimal Arabic V2 forensic board" width="100%"/>
  <br/><br/>
  <img src="../assets/boards/board_motion_design_dvebqccescx_v2.png" alt="Motion Design Breakdown V2 forensic board" width="100%"/>
</div>

---

## Benchmarks & Kaggle Cloud Runtimes

| Execution Mode | Active Vision Model | Sample | Total Measured Time | Per-Reel Cadence | Generated Outputs |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **Kaggle Tesla T4 GPU (16 GB)** | `Qwen/Qwen2.5-VL-3B-Instruct` (FP16) | `5` Reels | **`216.3 s`** *(3m 36s)* | **`43.3 s / Reel`** | UHD `.png` boards + `index.html` + JSON |
| **Kaggle 4-vCPU Express (`--cpu-only`)** | `Salesforce/blip-image-captioning-base` (batched MKL) | `7` Reels | **`586.1 s`** *(9m 46s)* | **`83.7 s / Reel`** | `7` `3080×2940` boards + `index.html` + JSON |

---

## Usage

```bash
# Run on Kaggle T4 GPU (recommended: enables Qwen2.5-VL-3B-Instruct)
python3 ReelForensics/kaggle_forensics_cli.py deploy --creators creator_1 creator_2 --per-creator 2
python3 ReelForensics/kaggle_forensics_cli.py status -w
python3 ReelForensics/kaggle_forensics_cli.py reports -o ReelForensics/output_v2

# Express run without GPU quota (4-vCPU MKL)
python3 ReelForensics/kaggle_forensics_cli.py deploy --creators creator_1 creator_2 --cpu-only
python3 ReelForensics/kaggle_forensics_cli.py status -w
```

---

## PDF Report Export

`export_pdf.py` bundles every `3080 × 2940 px` board into a paginated A4 PDF with a cover page and footers. Pillow only — no extra dependency.

```bash
# Standalone
python3 ReelForensics/export_pdf.py -i ReelForensics/output_v2 -o forensic_report.pdf
python3 ReelForensics/export_pdf.py -i ReelForensics/output_v2 --title "Creator DNA — Batch 10"

# Directly after downloading Kaggle reports
python3 ReelForensics/kaggle_forensics_cli.py reports -o output_v2 --pdf report.pdf

# Via the unified CLI
scrapling-studio forensics-pdf -i ReelForensics/output_v2 -o report.pdf
```