# Design Notes: From Prototype to Production

## 1. Current Prototype

The current prototype addresses a limited inspection task: visualizing an assembly using a real photograph, a CAD reference image, and a corresponding pixel-label mask.

The pipeline accepts four inputs:

1. Real assembly photograph.
2. CAD reference image.
3. Instance-label mask.
4. JSON part information.

It generates an annotated PNG and a CSV report.

### Current Processing Pipeline

```text
Real Assembly Photograph
          |
          v
     Image Loading
          |
          +----------------------+
          |                      |
          v                      v
    CAD Reference           Instance Mask
          |                      |
          v                      v
    Image Alignment        Mask Extraction
          |                      |
          |                      v
          |                Body Overlay
          |                + Contours
          |                + Instance IDs
          |                      |
          +----------+-----------+
                     |
                     v
             Fastener Inspection
                     |
             +-------+--------+
             |                |
             v                v
       Brightness         Edge Density
       Measurement        Measurement
             |                |
             +-------+--------+
                     |
                     v
             Configured Status
                     |
                     v
             Annotated Output
                     |
              +------+------+
              |             |
              v             v
          PNG Image      CSV Report
```

### Body Mask Visualization

The instance mask is used to identify non-background pixels.

The current implementation:

- Extracts the instance IDs from channel 2 of the supplied BMP mask.
- Applies a semi-transparent cyan overlay to all nonzero mask pixels.
- Draws contours around individual instance regions.
- Displays instance IDs where the regions are sufficiently large.

This provides a clear visualization of the available assembly segmentation.

**Limitation:** The visualization cannot recover body regions that are absent from the supplied mask. A complete body segmentation requires a more complete source mask or a separate segmentation method.

### Fastener Inspection

Four front-plate fastener positions are configured using normalized image coordinates.

The current reference-view arrangement is:

| Position | Configured display status | Marker |
|---|---|---|
| Upper-left | Empty candidate | Red |
| Upper-right | Empty candidate | Red |
| Lower-left | Present candidate | Green |
| Lower-right | Present candidate | Green |

The pipeline also calculates local brightness and edge density around each position.

These measurements are retained as diagnostic information. They do not independently determine the displayed status.

The configured positions and statuses are specific to the current reference view. A new camera position or assembly configuration requires recalibration.

---

## 2. Production Architecture: Part Presence

A reliable inspection station should use a more comprehensive processing pipeline.

### Step 1: Export Useful CAD Data

The CAD system should provide:

- Unique ID for every component instance.
- Part name and component class.
- Expected component count.
- Three-dimensional position and orientation.
- Per-instance masks for each camera view.

A class-only mask is insufficient when multiple identical components appear in the same assembly. Each component instance needs its own identity.

### Step 2: Register the Camera View

For a fixed inspection station:

- Calibrate the camera.
- Use fixture landmarks or fiducial markers.
- Align the photograph with the corresponding CAD view.
- Calculate alignment error before inspection.

The supplied sample images are already close to the same view, but a production station should verify alignment for every capture.

### Step 3: Detect Parts in Real Photographs

Train an instance-segmentation model using real assembly images.

The training dataset should include:

- Correctly assembled components.
- Missing-part examples.
- Incorrect fasteners.
- Partially visible components.
- Different lighting conditions.
- Reflections and surface-finish variations.

CAD renders can supplement real training data. However, vary lighting, materials, backgrounds, and camera angles to reduce the gap between synthetic and real images.

Use high-resolution image crops when inspecting small components such as nuts and washers.

### Step 4: Match Detections to CAD Instances

Match each real detection to an expected CAD instance using:

- Component class.
- Image position.
- Mask overlap.
- Visual appearance.

Use one-to-one matching so that a single detected component cannot satisfy multiple expected CAD instances.

### Step 5: Make Cautious Inspection Decisions

The production system should support four outcomes:

| Result | Meaning |
|---|---|
| Present | Expected component was detected |
| Missing candidate | Expected component was not detected |
| Extra | Unexpected component was detected |
| Uncertain / occluded | Available visual evidence is insufficient |

A component hidden behind another component should not automatically be classified as missing.

Each decision should include supporting evidence, confidence information, and an annotated image.

---

## 3. Position and Dimensional Inspection

A single uncalibrated photograph is not a dependable measuring instrument.

### Flat Surfaces

For a flat front face:

1. Calibrate the camera.
2. Identify fixture landmarks.
3. Establish the image-to-plane transformation.
4. Convert image coordinates into physical measurements.
5. Compare observed component positions with CAD coordinates.

### Tilted or Non-Flat Components

For more complex assemblies, consider:

- Multiple calibrated camera views.
- Depth cameras.
- Structured-light scanners.
- Three-dimensional point-cloud reconstruction.

Align measured 3D points with CAD datums before comparing dimensions.

### Tolerance Verification

Compare observed component poses, edges, and diameters against CAD dimensions and specified tolerances.

Include measurement uncertainty in the decision process. When a measurement is close to a tolerance boundary, request another capture instead of forcing a pass/fail result.

---

## 4. Current Implementation Limitations

The current `check_assembly.py` implementation is a visualization and inspection baseline.

Its limitations include:

- Fastener locations are manually configured for one reference view.
- Fastener display statuses are configured rather than learned.
- Brightness and edge density are diagnostic measurements, not reliable classifiers.
- The instance mask may not cover every visible body region.
- Camera shifts, lighting changes, reflections, and occlusions can affect results.
- The JSON part records are loaded, but automatic CAD-instance-to-mask-ID matching is not implemented.
- No calibrated physical dimension or tolerance measurement is performed.

A red marker should be treated as a prompt for verification, not proof that a component is absent.

---

## 5. Recommended Development Roadmap

| Phase | Development goal |
|---|---|
| Phase 1 | Validate CAD masks and improve assembly visualization |
| Phase 2 | Collect and annotate real assembly photographs |
| Phase 3 | Train a real-image instance-segmentation model |
| Phase 4 | Match detections to individual CAD component instances |
| Phase 5 | Add camera calibration and geometric verification |
| Phase 6 | Introduce tolerance analysis and uncertainty-aware decisions |
| Phase 7 | Integrate with an inspection station and reporting system |

## 6. Production Goal

The long-term objective is to move from manually configured visual inspection to automated CAD-guided assembly verification.

The production system should identify individual components, verify their presence and position, detect unexpected parts, and provide explainable inspection results with confidence and measurement information.