import { describe, expect, it } from "vitest";
import { bytes, clock, eta, length, parseClock } from "./format";

describe("định dạng", () => {
  it("đồng hồ", () => {
    expect(clock(65)).toBe("1:05");
    expect(clock(3661)).toBe("1:01:01");
    expect(clock(5.25, true)).toBe("0:05.3");
    expect(clock(59.98, true)).toBe("1:00.0");
  });
  it("đọc lại đồng hồ người dùng nhập", () => {
    expect(parseClock("1:05")).toBe(65);
    expect(parseClock("1:01:01,5")).toBe(3661.5);
    expect(parseClock("abc")).toBeNull();
    expect(parseClock("")).toBeNull();
  });
  it("độ dài và dung lượng", () => {
    expect(length(45)).toBe("45 giây");
    expect(length(9000)).toBe("2 giờ 30 phút");
    expect(bytes(1536 * 1024)).toBe("1,5 MB");
  });
  it("không ước lượng khi chưa đủ dữ liệu", () => {
    const t = Date.parse("2026-01-01T00:00:00Z");
    expect(eta("2026-01-01T00:00:00Z", 0.01, t + 60000)).toBe("");
    expect(eta("2026-01-01T00:00:00Z", 0.5, t + 600000)).toBe("còn khoảng 10 phút");
  });
});
