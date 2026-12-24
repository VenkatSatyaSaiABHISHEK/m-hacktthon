export const MODEL_PERF_DATA = [
  { model: "ResNet18 (0.3)", accuracy: 96.97, f1: 96.93, precision: 96.8, recall: 97.14 },
  { model: "EfficientNet-B0 (0.7)", accuracy: 99.21, f1: 99.16, precision: 99.08, recall: 99.26 },
  { model: "Weighted Ensemble", accuracy: 99.34, f1: 99.28, precision: 99.2, recall: 99.37 },
];

export const DATASET_SPLIT_DATA = [
  { split: "Training", images: 3534 },
  { split: "Validation", images: 757 },
  { split: "Internal Test", images: 758 },
];

export const CONFUSION_MATRIX = [
  { label: "Glioma", row: [197, 1, 0, 0] },
  { label: "Meningioma", row: [0, 195, 4, 0] },
  { label: "No Tumour", row: [0, 0, 145, 0] },
  { label: "Pituitary", row: [0, 0, 0, 216] },
];

export const MATRIX_COLS = ["Glioma", "Meningioma", "No Tumour", "Pituitary"];
