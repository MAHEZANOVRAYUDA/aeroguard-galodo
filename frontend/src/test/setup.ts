import "@testing-library/jest-dom/vitest";

if (typeof window !== "undefined" && typeof window.URL.createObjectURL === "undefined") {
  window.URL.createObjectURL = () => "";
}
