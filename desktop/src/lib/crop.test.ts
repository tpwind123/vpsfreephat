import { describe, expect, it } from "vitest";
import { cropCenter, place } from "./crop";

describe("khung cắt", () => {
  it("nội suy giữa hai mốc và giữ nguyên ngoài khoảng", () => {
    const crop = { mode: "auto" as const, keys: [[0, 0.2], [2, 0.2], [4, 0.6]] as [number, number][] };
    expect(cropCenter(crop, -1)).toBe(0.2);
    expect(cropCenter(crop, 3)).toBeCloseTo(0.4);
    expect(cropCenter(crop, 9)).toBe(0.6);
  });
  it("chế độ tay và chính giữa bỏ qua mốc tự động", () => {
    expect(cropCenter({ mode: "manual", x: 0.8, keys: [[0, 0.1]] }, 0)).toBe(0.8);
    expect(cropCenter({ mode: "center", x: 0.8 }, 0)).toBe(0.5);
  });
  it("không để lộ viền khi khung nằm sát mép", () => {
    expect(place(16 / 9, 9 / 16, 0).left).toBe("0%");
    const right = place(16 / 9, 9 / 16, 1);
    expect(parseFloat(right.left) + parseFloat(right.width)).toBeCloseTo(100);
    expect(parseFloat(place(9 / 16, 16 / 9, 1).top)).toBeLessThan(0);
  });
});
