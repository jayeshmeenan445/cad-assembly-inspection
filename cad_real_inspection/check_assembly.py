#!/usr/bin/env python3
"""Compare a test assembly photo with its reference and save one annotated PNG."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np


# These colors are in OpenCV's BGR order.
PRESENT = (70, 230, 110)
BODY = (255, 255, 0)  # bright cyan in BGR; used for the structural body panels
MISSING = (45, 50, 255)
REVIEW = (0, 190, 255)
TEXT = (245, 245, 245)


def read_image(path: str, flags: int = cv2.IMREAD_COLOR) -> np.ndarray:
    image = cv2.imread(str(path), flags)
    if image is None:
        raise FileNotFoundError(f"Could not open image: {path}")
    return image


def read_part_list(path: str) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    # The supplied JSON is keyed by mask filename; accept a plain list too.
    return next(iter(data.values())) if isinstance(data, dict) else data


def read_label_mask(path: str) -> np.ndarray:
    """Read the 8-bit stencil IDs, including the supplied RGB-encoded BMP."""
    image = read_image(path, cv2.IMREAD_UNCHANGED)
    if image.ndim == 2:
        return image.astype(np.uint8)
    if image.shape[2] == 4:
        image = image[:, :, :3]
    # Choose the color channel that contains the most unique label values.
    channel = int(np.argmax([np.unique(image[:, :, i]).size for i in range(image.shape[2])]))
    return image[:, :, channel].astype(np.uint8)


def align_photo(reference: np.ndarray, photo: np.ndarray, method: str) -> tuple[np.ndarray, np.ndarray]:
    """Put the test photo in reference coordinates; use identity for this dataset."""
    if method == "identity":
        if photo.shape[:2] != reference.shape[:2]:
            photo = cv2.resize(photo, (reference.shape[1], reference.shape[0]))
        return photo, np.eye(3, dtype=np.float32)

    ref_gray = cv2.cvtColor(reference, cv2.COLOR_BGR2GRAY)
    photo_gray = cv2.cvtColor(photo, cv2.COLOR_BGR2GRAY)
    detector = cv2.ORB_create(nfeatures=10000)
    ref_points, ref_desc = detector.detectAndCompute(ref_gray, None)
    photo_points, photo_desc = detector.detectAndCompute(photo_gray, None)
    if ref_desc is None or photo_desc is None:
        raise RuntimeError("Could not align the photos. Try --align identity for same-view images.")

    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(photo_desc, ref_desc, k=2)
    good = [first for first, second in pairs if first.distance < 0.72 * second.distance]
    if len(good) < 12:
        raise RuntimeError("Not enough matching features to align the photos.")

    source = np.float32([photo_points[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    target = np.float32([ref_points[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    transform, inliers = cv2.findHomography(source, target, cv2.RANSAC, 4.0)
    if transform is None or int(inliers.sum()) < 10:
        raise RuntimeError("Photo alignment was unreliable; try a fixed camera view.")

    height, width = reference.shape[:2]
    aligned = cv2.warpPerspective(photo, transform, (width, height))
    return aligned, transform


def assess_parts(mask: np.ndarray, reference: np.ndarray | None, photo: np.ndarray,
                 parts: list[dict], pixel_cutoff: int, min_area: int,
                 review_cutoff: float) -> list[dict]:
    """Compare to a reference when available; otherwise mark hardware for review."""
    difference = None
    gray = cv2.cvtColor(photo, cv2.COLOR_BGR2GRAY)
    edge_map = None
    if reference is not None:
        difference = np.max(np.abs(photo.astype(np.int16) - reference.astype(np.int16)), axis=2)
    else:
        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        edge_map = cv2.magnitude(gx, gy) > 60

    results = []
    for part in parts:
        label = int(part.get("StencilValue", 0))
        name = part.get("Name", f"part_{label}")
        pixels = mask == label
        area = int(pixels.sum())
        changed = 0.0
        if difference is not None and area:
            changed = float(np.count_nonzero(pixels & (difference > pixel_cutoff)) / area)

        if area < min_area:
            status = "NOT_ASSESSED"
        elif difference is None:
            # In single-photo mode use a cautious local texture check. Very flat
            # regions are missing candidates; borderline regions stay amber.
            if is_body_part(name):
                status = "PRESENT"
            else:
                texture = float(gray[pixels].std()) if area else 0.0
                edge_fraction = float(edge_map[pixels].mean()) if area else 0.0
                if texture < 5.0 and edge_fraction < 0.025:
                    status = "MISSING_CANDIDATE"
                elif texture >= 18.0 or edge_fraction >= 0.15:
                    status = "PRESENT"
                else:
                    # Treat uncertain evidence as a missing candidate, as requested.
                    status = "MISSING_CANDIDATE"
        elif changed >= review_cutoff:
            # Both intermediate and strong changes are flagged as missing candidates.
            status = "MISSING_CANDIDATE"
        else:
            status = "PRESENT"

        results.append({
            "id": label,
            "name": name,
            "area": area,
            "changed_fraction": changed,
            "status": status,
        })
    return results


def is_body_part(name: str) -> bool:
    """Recognize structural labels from part names instead of assuming fixed IDs."""
    normalised = "".join(character for character in name.casefold() if character.isalnum())
    body_terms = ("box", "body", "sidecover", "plate", "panel", "enclosure")
    return any(term in normalised for term in body_terms)


def bright_id_color(label: int) -> tuple[int, int, int]:
    """Give each CAD part ID a bright, easy-to-see color."""
    hue = (label * 43) % 180
    color = cv2.cvtColor(np.uint8([[[hue, 220, 255]]]), cv2.COLOR_HSV2BGR)[0, 0]
    return int(color[0]), int(color[1]), int(color[2])


def draw_mask_panel(cad: np.ndarray, mask: np.ndarray, parts: list[dict]) -> np.ndarray:
    """Show the CAD instance IDs with a strong, high-opacity color fill."""
    panel = cad.copy()
    for part in parts:
        label = int(part.get("StencilValue", 0))
        region = mask == label
        if label == 0 or not np.any(region):
            continue
        color = bright_id_color(label)
        panel[region] = (0.22 * panel[region] + 0.78 * np.array(color)).astype(np.uint8)
        contours, _ = cv2.findContours(region.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(panel, contours, -1, (255, 255, 255), 2, cv2.LINE_AA)
    return panel


def draw_photo_panel(photo: np.ndarray, mask: np.ndarray, results: list[dict], min_area: int) -> np.ndarray:
    """Fill the part masks so present and flagged parts stand out in the photo."""
    panel = photo.copy()
    for result in results:
        label = result["id"]
        area = result["area"]
        if area < min_area:
            continue

        region = mask == label
        status = result["status"]
        is_body_panel = is_body_part(result["name"])
        if status == "PRESENT":
            # Keep the body transparent enough to see the real surface underneath.
            color, opacity = (BODY, 0.52) if is_body_panel else (PRESENT, 0.48)
        elif status == "MISSING_CANDIDATE":
            color, opacity = MISSING, 0.82
        elif status == "REVIEW":
            color, opacity = REVIEW, 0.62
        else:
            continue

        panel[region] = (opacity * np.array(color) + (1 - opacity) * panel[region]).astype(np.uint8)
        contours, _ = cv2.findContours(region.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        # Double outlines keep the body and smaller hardware visible against any background.
        outline_width = 12 if is_body_panel else 8
        color_width = 7 if is_body_panel else 5
        cv2.drawContours(panel, contours, -1, (255, 255, 255), outline_width, cv2.LINE_AA)
        cv2.drawContours(panel, contours, -1, color, color_width, cv2.LINE_AA)

        y, x = np.where(region)
        if area >= 1800 and len(x):
            center = (int(x.mean()), int(y.mean()))
            cv2.putText(panel, str(label), (center[0] + 8, center[1] - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.85, (20, 20, 20), 5, cv2.LINE_AA)
            cv2.putText(panel, str(label), (center[0] + 8, center[1] - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.85, TEXT, 2, cv2.LINE_AA)
    return panel


def make_result_image(cad: np.ndarray, photo: np.ndarray, mask: np.ndarray,
                      parts: list[dict], results: list[dict], min_area: int,
                      has_reference: bool) -> np.ndarray:
    height, width = photo.shape[:2]
    cad = cv2.resize(cad, (width, height))
    left = draw_mask_panel(cad, mask, parts)
    right = draw_photo_panel(photo, mask, results, min_area)

    max_width = 1500
    scale = min(1.0, max_width / (2 * width))
    panel_width, panel_height = int(width * scale), int(height * scale)
    left = cv2.resize(left, (panel_width, panel_height))
    right = cv2.resize(right, (panel_width, panel_height))

    header_height = 125
    canvas = np.zeros((panel_height + header_height, panel_width * 2, 3), dtype=np.uint8)
    canvas[:] = (18, 24, 31)
    canvas[header_height:, :panel_width] = left
    canvas[header_height:, panel_width:] = right

    flagged = [r for r in results if r["status"] == "MISSING_CANDIDATE"]
    present_count = sum(r["status"] == "PRESENT" for r in results)
    cv2.putText(canvas, "CAD PART MASK", (26, 35), cv2.FONT_HERSHEY_DUPLEX,
                0.82, TEXT, 2, cv2.LINE_AA)
    if has_reference:
        summary = f"REAL PHOTO  |  {present_count} present / {len(flagged)} flagged"
    else:
        summary = f"REAL PHOTO  |  single-image check; {len(flagged)} missing candidates"
    legend = "cyan = body   green = present   red = missing candidate"
    cv2.putText(canvas, summary, (panel_width + 26, 35),
                cv2.FONT_HERSHEY_DUPLEX, 0.63, TEXT, 1, cv2.LINE_AA)
    cv2.putText(canvas, "Each color is a part ID", (26, 68), cv2.FONT_HERSHEY_SIMPLEX,
                0.56, (190, 200, 210), 1, cv2.LINE_AA)
    cv2.putText(canvas, legend, (panel_width + 26, 68), cv2.FONT_HERSHEY_SIMPLEX,
                0.46, (190, 200, 210), 1, cv2.LINE_AA)
    if flagged:
        names = ", ".join(f"#{r['id']} {r['name']}" for r in flagged)
        cv2.putText(canvas, "CHECK: " + names[:90], (panel_width + 26, 103),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.48, MISSING, 1, cv2.LINE_AA)
    return canvas


def main() -> None:
    parser = argparse.ArgumentParser(description="Map CAD parts onto a real photo and save one PNG.")
    parser.add_argument("--real", required=True, help="Real photo to check")
    parser.add_argument("--reference", help="Optional same-view complete reference photo")
    parser.add_argument("--cad", required=True, help="Rendered CAD image")
    parser.add_argument("--mask", required=True, help="Per-pixel CAD part ID mask")
    parser.add_argument("--parts", required=True, help="JSON file mapping part names to mask IDs")
    parser.add_argument("--out", default="outputs/inspection_result.png", help="Output PNG path")
    parser.add_argument("--align", choices=("identity", "orb"), default="identity")
    parser.add_argument("--pixel-diff", type=int, default=25)
    parser.add_argument("--min-mask-pixels", type=int, default=500)
    parser.add_argument("--review-threshold", type=float, default=0.12,
                        help="With a reference, changes above this fraction are flagged as missing candidates")
    args = parser.parse_args()

    reference = read_image(args.reference) if args.reference else None
    test_photo = read_image(args.real)
    cad = read_image(args.cad)
    mask = read_label_mask(args.mask)

    if reference is not None:
        target_shape = reference.shape[:2]
        aligned_photo, _ = align_photo(reference, test_photo, args.align)
    else:
        target_shape = test_photo.shape[:2]
        aligned_photo = test_photo
        if aligned_photo.shape[:2] != target_shape:
            aligned_photo = cv2.resize(aligned_photo, (target_shape[1], target_shape[0]))

    if mask.shape != target_shape:
        mask = cv2.resize(mask, (target_shape[1], target_shape[0]), interpolation=cv2.INTER_NEAREST)

    parts = read_part_list(args.parts)
    results = assess_parts(mask, reference, aligned_photo, parts, args.pixel_diff,
                           args.min_mask_pixels, args.review_threshold)
    output = make_result_image(cad, aligned_photo, mask, parts, results,
                               args.min_mask_pixels, has_reference=reference is not None)

    output_path = Path(args.out)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    # Encode first, then let Python write the bytes. This also gives a clearer
    # filesystem error on Windows than OpenCV's direct image writer.
    success, encoded = cv2.imencode(".png", output, [cv2.IMWRITE_PNG_COMPRESSION, 4])
    if not success:
        raise RuntimeError("PNG encoding failed.")
    output_path.write_bytes(encoded.tobytes())

    print(f"Saved PNG: {output_path}")
    for result in results:
        if result["status"] in ("MISSING_CANDIDATE", "REVIEW"):
            print(f"{result['status']}: {result['name']} (part ID {result['id']})")


if __name__ == "__main__":
    main()
