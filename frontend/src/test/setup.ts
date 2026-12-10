import "@testing-library/jest-dom/vitest";

if (typeof window !== "undefined" && typeof window.URL.createObjectURL === "undefined") {
  window.URL.createObjectURL = () => "";
}

if (typeof HTMLCanvasElement !== "undefined") {
  HTMLCanvasElement.prototype.getContext = (() => null) as typeof HTMLCanvasElement.prototype.getContext;
}
