# v51.2B.7.1 — No-OCR Drawing Aisle Sequence

Automatic OCR is optional. The primary drawing-guided workflow no longer requires pytesseract/Tesseract.

1. Load the raw warehouse drawing.
2. Mark the rack/zone analysis region.
3. Enter the aisle labels exactly as printed in physical drawing order, e.g. `8,7,6,5,4,3,2,1,0`.
4. Choose vertical or horizontal aisle orientation.
5. Apply the sequence as confirmed drawing evidence.
6. Reconcile against WMS aisle IDs and build suggested aisle placement.

This is often more reliable for CAD/layout images than OCR because dimension numbers, dock numbers, and small annotations can otherwise be mistaken for aisle labels.
