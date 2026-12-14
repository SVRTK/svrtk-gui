# svrtk-gui

Local browser interface for automated fetal brain MRI reconstruction and segmentation with
[auto-proc-svrtk](https://github.com/SVRTK/auto-proc-svrtk). Runs on your own machine through Docker, so no data leave the computer.

> **Status: prototype / placeholder.** The interface design is in `docs/prototype.html` (simulated run, no backend).
> The backend in `app.py` is an early, untested implementation. Research use only; not for diagnosis or any medical use.

## Features

| Tab | Input | Output |
|---|---|---|
| 3D brain SVR | `.zip` with motion-corrupted T2w stacks (`.nii.gz`) | 3D reconstructed brain, 0.8 mm, standard radiological space |
| 3D brain segmentation | `.nii.gz` 3D SVR brain (or `.zip` of them) | BOUNTI brain tissue parcellation (`mask-brain_bounti`) |

The GUI calls the following scripts inside the `fetalsvrtk/svrtk` container:

```
auto-brain-reconstruction-2026.sh   <in> <out> 1 <slice thickness, 3.0> <resolution, 0.8> 1
auto-brain-bounti-segmentation-fetal.sh <in> <out>
```

## Interface (prototype mock-up)

Screenshots of `docs/prototype.html` (simulated run).

**3D brain SVR**

![3D brain SVR tab](docs/screenshots/recon.png)

**3D brain segmentation**

![3D brain segmentation tab](docs/screenshots/seg.png)

**Acknowledgments**

![Acknowledgments tab](docs/screenshots/ack.png)

## Input requirements (from auto-proc-svrtk)

- Reconstruction: more than 5-6 stacks, full ROI coverage, 21-40 weeks GA, singleton, 0.55 / 1.5 / 3T, TE 80-180 ms
- Segmentation: good-quality SVR image in standard radiological space, 20-38 weeks GA, no extreme anomalies, TE 80-250 ms

## Installation (macOS, Apple silicon)

1. Install and start [Docker Desktop](https://www.docker.com/products/docker-desktop/) and Python 3.9+.
2. Pull the ARM image:
   ```
   docker pull fetalsvrtk/svrtk:general_auto_arm
   ```
   (Intel/Linux: `fetalsvrtk/svrtk:general_auto_amd`; override with `SVRTK_TAG`.)
3. Install and run:
   ```
   git clone https://github.com/SVRTK/svrtk-gui.git
   cd svrtk-gui
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   python app.py
   ```
4. Open http://127.0.0.1:5001

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `SVRTK_TAG` | `fetalsvrtk/svrtk:general_auto_arm` on Apple silicon, `..._amd` otherwise | Docker image |
| `SVRTK_PORT` | `5001` (macOS AirPlay Receiver occupies 5000) | Port (server binds to 127.0.0.1 only) |
| `SVRTK_JOBS` | `./jobs` | Working folder for inputs and outputs |

## Repository layout

```
app.py              Flask backend: upload, job queue, docker run, download
templates/index.html  GUI
docs/prototype.html   Standalone GUI mock-up (simulated run)
docs/screenshots/     PNGs used in this README
```

## Roadmap

- [ ] Test end-to-end on Apple silicon
- [ ] Input QC (stack count, orientation, GA range) before launch
- [ ] Slice viewer for outputs
- [ ] Packaged macOS app
- [ ] Additional auto-proc-svrtk modules (reorientation, volumetry report)

## Acknowledgements and citation

Processing code and Docker images: King's College London, [SVRTK/auto-proc-svrtk](https://github.com/SVRTK/auto-proc-svrtk) and [fetalsvrtk/svrtk](https://hub.docker.com/r/fetalsvrtk/svrtk). Interface concept follows the online demo by Uus Lab OU. If you use this tool, cite the SVRTK work:

- Uus A. et al. (2025) Scanner-based real-time 3D brain + body SVR for T2w 0.55-T fetal MRI. Pediatr Radiol 55(3):556-569. https://doi.org/10.1007/s00247-025-06165-x
- Kuklisova-Murgasova M. et al. (2012) Reconstruction of fetal brain MRI with intensity matching and complete outlier removal. Med Image Anal 16(8):1550-1564. https://doi.org/10.1016/j.media.2012.07.004
- Uus A. U. et al. (2023) BOUNTI. eLife 12:RP88818. https://doi.org/10.7554/eLife.88818.1

## Licence

auto-proc-svrtk is GPL-3.0; choose a compatible licence (GPL-3.0 recommended) and add a `LICENSE` file.

## Disclaimer

This software is a prototype for medical research purposes only. It is not designed or intended for diagnosis, classification of any medical complaint, or any other medical use. Provided "AS IS", without warranty of any kind.
