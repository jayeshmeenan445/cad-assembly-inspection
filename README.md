# CAD-Based Assembly Inspection

A Python and OpenCV prototype for visual inspection of mechanical assemblies using a real assembly photograph, a CAD reference image, an instance-label mask, and part metadata.

The project generates an annotated inspection image that combines the real photograph, a highlighted body mask, and fastener inspection markers alongside the CAD reference.

## Features

- **Assembly body masking:** Applies a semi-transparent cyan overlay to all non-background pixels represented in the instance mask.
- **Instance visualization:** Draws visible boundaries and instance IDs over the masked regions.
- **Fastener highlighting:** Marks four configured front-plate fastener positions using red and green indicators.
- **Image measurements:** Calculates local brightness and edge density around each configured fastener position for diagnostic purposes.
- **CAD comparison view:** Displays the annotated real photograph alongside the CAD reference.
- **CSV report:** Exports fastener positions, diagnostic measurements, and configured statuses.

> **Important:** This is a baseline inspection prototype, not a trained part-detection system. The four fastener statuses are configured for the current reference view. Red and green markers should not be interpreted as independently verified detection results.

## Project Structure

```text
cad_real_inspection/
│
├── check_assembly.py
├── run_check.py
├── README.md
├── design_notes.md
├── requirements.txt
│
└── outputs/
    ├── inspection_result.png
    └── inspection_result.csv
```

The input dataset is stored separately:

```text
uploads/
├── 0000.json
├── BG_00.png
├── FG_00.png
└── Mask_00_00.bmp
```

## Technology Stack

- **Python** – inspection pipeline and image processing
- **OpenCV** – image loading, resizing, overlays, contours, and edge detection
- **NumPy** – mask processing and numerical operations

## Requirements

- Python 3.10 or later
- NumPy
- OpenCV

Install the dependencies:

```powershell
python -m pip install -r requirements.txt
```

## Running the Inspection

Open the project folder in VS Code and start a PowerShell terminal.

Activate the virtual environment if you are using one:

```powershell
..\.venv\Scripts\Activate.ps1
```

Run the inspection using the supplied dataset:

```powershell
python check_assembly.py `
  --real "..\uploads\BG_00.png" `
  --cad "..\uploads\FG_00.png" `
  --mask "..\uploads\Mask_00_00.bmp" `
  --parts "..\uploads\0000.json" `
  --out "outputs\inspection_result.png" `
  --align identity
```

### Command-line arguments

| Argument | Description |
|---|---|
| `--real` | Real assembly photograph |
| `--cad` | CAD reference image |
| `--mask` | Instance-label mask corresponding to the CAD view |
| `--parts` | JSON file containing part information |
| `--out` | Destination path for the inspection PNG |
| `--align` | CAD alignment method: `identity` or `orb` |

The photograph, CAD image, and mask must correspond to the same assembly view. The mask must belong to the supplied CAD image.

For small image shifts, the ORB alignment option can be tested:

```powershell
--align orb
```

It is not intended to correct substantial camera-angle or perspective differences.

## Output

The inspection pipeline generates:

**1. Annotated PNG**

- Real assembly photograph with the available body mask filled in cyan.
- Instance boundaries and labels.
- Four configured front-plate fastener markers.
- CAD reference displayed alongside the annotated photograph.

**2. CSV report**

Contains:

- Fastener name
- Image coordinates
- Local brightness
- Edge density
- Configured inspection status

The output directory is created automatically if it does not exist.

## Current Limitations

- The mask visualization only covers pixels represented in the supplied mask. It cannot reconstruct missing segmentation.
- Fastener positions are calibrated for the current front-view image.
- Fastener statuses are configured rather than inferred by a trained detector.
- Brightness and edge measurements are sensitive to lighting, reflections, and image quality.
- The prototype does not perform calibrated dimensional inspection.
- The JSON part records are loaded, but the current visualization does not automatically associate every JSON part with its corresponding mask region.

See [design_notes.md](design_notes.md) for the proposed production architecture and future improvements.

## Future Improvements

- Train an instance-segmentation model using real assembly photographs.
- Automatically match detected components to individual CAD instances.
- Introduce camera calibration and reliable image registration.
- Add dimensional and positional tolerance verification.
- Include confidence scores and uncertainty-aware inspection decisions.
