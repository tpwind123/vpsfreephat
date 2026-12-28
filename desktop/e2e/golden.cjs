/* Đi hết đường chính như người dùng: nhập video → phân tích → duyệt → sửa → xuất.
   Trình duyệt: node golden.cjs --url "http://127.0.0.1:1420/?port=…&token=…" --video X.mp4 [--shots DIR]
   App Windows đã cài: node golden.cjs --cdp http://127.0.0.1:9222 --video X.mp4 [--shots DIR] */
let pw; try { pw = require("playwright"); } catch { pw = require("playwright-core"); }
const { chromium } = pw;
const fs = require("fs");
const arg = (k, d) => { const i = process.argv.indexOf(`--${k}`); return i < 0 ? d : process.argv[i + 1]; };
const video = arg("video"), shots = arg("shots"), scale = Number(arg("scale", "1"));
const passed = [];
const ok = (name, cond, extra = "") => { if (!cond) throw new Error(`KHÔNG ĐẠT: ${name} ${extra}`); passed.push(name); console.log(`✓ ${name} ${extra}`); };

(async () => {
  const cdp = arg("cdp");
  const browser = cdp ? await chromium.connectOverCDP(cdp) : await chromium.launch();
  const page = cdp ? browser.contexts()[0].pages()[0] : await browser.newPage({ viewport: { width: 1360, height: 860 }, deviceScaleFactor: scale });
  page.setDefaultTimeout(20000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("dialog", (d) => d.dismiss());
  const shot = async (n) => { if (shots) { fs.mkdirSync(shots, { recursive: true }); await page.waitForTimeout(500); await page.screenshot({ path: `${shots}/${n}.png` }); } };
  const nav = (t) => page.getByRole("navigation").getByRole("link", { name: t, exact: true }).click();
  const btn = (name, scope = page) => scope.getByRole("button", { name });
  try {
    if (!cdp) await page.goto(arg("url"));
    await page.getByRole("heading", { name: "Tổng quan" }).waitFor({ timeout: 90000 });
    ok("App mở và nối được backend", true);

    await nav("Model AI");
    await page.getByRole("heading", { name: "Whisper small" }).waitFor();
    if (arg("install")) {
      await nav("Tổng quan");
      await btn(/^Tải Whisper/).click();
      const d = page.getByRole("dialog");
      await d.getByText("Ổ đĩa còn trống").waitFor();
      await shot("00-xin-tai-model");
      ok("Hỏi xác nhận trước khi tải model", true, await btn(/^Tải \d/, d).innerText());
      await btn(/^Tải \d/, d).click();
      await page.getByText("Cần tải model nhận giọng nói").waitFor({ state: "detached", timeout: 60000 });
      await page.getByText("Đang tải model nhận giọng nói").waitFor({ state: "detached", timeout: 900000 });
      ok("Tải và cài model qua giao diện", true);
    }

    await nav("Nhập video");
    await page.getByLabel("Đường dẫn file video").fill(video);
    await btn("Thêm").click();
    await shot("01-nhap-video");
    await btn("Nhập và phân tích").click();
    await page.getByRole("heading", { name: /Các bước xử lý/ }).waitFor();
    await page.waitForTimeout(6000);
    await shot("02-dang-phan-tich");
    const t0 = Date.now();
    await btn(/^Duyệt \d+ clip$/).waitFor({ timeout: Number(arg("timeout", "900")) * 1000 });
    ok("Phân tích xong", true, `${Math.round((Date.now() - t0) / 1000)} giây`);
    await page.locator("main h3").nth(2).waitFor().catch(() => {});
    const names = await page.locator("main h3").allInnerTexts();
    ok("Tìm được ít nhất 3 sản phẩm", names.length >= 3, names.join(", "));
    await shot("03-ket-qua");
    await page.locator("main").getByRole("button", { name: /độ tin cậy/ }).first().click();
    await page.getByRole("dialog").getByLabel("Đoạn này đang bán gì?").waitFor();
    await shot("04-bang-chung-doan");
    await btn("Đúng sản phẩm này").click();
    await page.getByRole("dialog").waitFor({ state: "detached" });

    await btn(/^Duyệt \d+ clip$/).click();
    await page.getByRole("heading", { name: "Thư viện clip" }).waitFor();
    await shot("05-thu-vien-clip");
    await btn(/^Xem /).first().click();
    const dlg = page.getByRole("dialog");
    await dlg.locator("video").waitFor();
    await btn("Phát", dlg).and(dlg.locator('[aria-label="Phát"]')).click();
    await page.waitForTimeout(2500);
    const played = await dlg.locator("video").evaluate((v) => ({ paused: v.paused, w: v.videoWidth, t: v.currentTime }));
    ok("Xem clip ngay từ video gốc", !played.paused && played.w > 0, JSON.stringify(played));
    await shot("06-xem-clip");
    await page.keyboard.press("a");
    await page.waitForTimeout(800);
    await btn("Đóng", dlg).click();
    ok("Duyệt bằng phím A", await page.getByRole("button", { name: "Đã duyệt (1)" }).isVisible());

    await btn("Sửa").first().click();
    await page.getByRole("heading", { name: "Bấm vào một từ để chọn điểm cắt" }).waitFor();
    const end = page.getByRole("textbox", { name: "Kết thúc" });
    const before = await end.inputValue();
    await page.locator("main button.text-ink.rounded.px-0\\.5").nth(-4).click();
    await shot("07-cat-theo-loi-noi");
    await btn("Kết thúc clip ở đây").click();
    await page.waitForFunction((b) => document.querySelector('input[aria-label="Kết thúc"]').value !== b, before);
    ok("Cắt clip theo lời nói", true, `${before} → ${await end.inputValue()}`);
    await btn("Phụ đề").click();
    const cue = page.getByLabel("Phụ đề 1", { exact: true });
    await cue.fill("Phụ đề đã sửa: ưu đãi hôm nay");
    await cue.blur();
    await btn("Lấy lại bản tự động").waitFor();
    await page.getByRole("slider", { name: "Vị trí phát" }).fill(String(Number(await page.getByRole("slider", { name: "Vị trí phát" }).getAttribute("min")) + 0.6));
    await shot("08-phu-de");
    ok("Sửa phụ đề", true);
    await btn("Khung hình").click();
    await page.getByRole("radio", { name: /Tự đặt/ }).click();
    await page.getByRole("radio", { name: /Tự đặt/, checked: true }).waitFor();
    await shot("09-khung-hinh");
    await btn("Xem đúng như file xuất").click();
    await page.getByRole("dialog", { name: "Bản xem trước" }).locator("video").waitFor({ timeout: 120000 });
    await page.waitForFunction(() => document.querySelector("dialog video")?.videoWidth > 0);
    const pv = await page.locator("dialog video").evaluate((v) => [v.videoWidth, v.videoHeight, v.duration]);
    ok("Dựng bản xem trước 9:16", Math.abs(pv[0] / pv[1] - 9 / 16) < 0.01, pv.join("×"));
    await shot("10-xem-truoc");
    await btn("Đóng", page.getByRole("dialog")).click();

    await nav("Thư viện clip");
    await btn("Duyệt cả nhóm").last().click();
    await page.getByRole("button", { name: /Đã duyệt \([2-9]/ }).waitFor();
    await btn(/^Xuất \d+ clip đã duyệt/).click();
    await shot("11-hop-xuat");
    const label = await btn(/^Xuất \d+ clip$/, page.getByRole("dialog")).innerText();
    const n = Number(label.match(/\d+/)[0]);
    await btn(/^Xuất \d+ clip$/, page.getByRole("dialog")).click();
    await page.getByRole("heading", { name: `Đã xuất (${n})` }).waitFor({ timeout: 600000 });
    await page.getByRole("heading", { name: "Đang xuất" }).waitFor({ state: "detached", timeout: 60000 });
    ok("Xuất hàng loạt", true, `${n} clip`);
    await shot("12-da-xuat");
    await btn(/^Phát /).first().click();
    await page.waitForFunction(() => document.querySelector("dialog video")?.currentTime > 0.5);
    ok("Phát được file đã xuất", true);
    await btn("Đóng", page.getByRole("dialog")).click();

    for (const [t, h] of [["Thư viện sản phẩm", "Thư viện sản phẩm"], ["Tác vụ", "Tác vụ"], ["Model AI", "Model AI"], ["Cài đặt", "Cài đặt"], ["Tổng quan", "Tổng quan"]]) {
      await nav(t); await page.getByRole("heading", { name: h, exact: true }).waitFor(); await shot(`13-${t}`);
    }
    await nav("Cài đặt");
    await btn("Lưu trữ và sao lưu").click();
    await btn("Sao lưu ngay").click();
    await btn("Khôi phục", page.locator("main ul")).first().waitFor();
    await btn("Kiểm tra", page.locator("main")).last().click();
    await page.getByText(/Không phát hiện vấn đề nào/).waitFor({ timeout: 60000 });
    ok("Sao lưu và kiểm tra toàn vẹn", true);
    await shot("14-luu-tru");
    ok("Không có lỗi JavaScript", !errors.length, errors.join(" | "));
    console.log(`\nĐẠT ${passed.length}/${passed.length} bước giao diện`);
  } catch (e) {
    console.error(String(e.message ?? e).split("\n").slice(0, 12).join("\n"));
    console.error("Màn hình lúc lỗi:\n" + await page.locator("body").innerText().catch(() => "(không đọc được)"));
    if (errors.length) console.error("Lỗi console:", errors.join(" | "));
    if (shots) await page.screenshot({ path: `${shots}/LOI.png` }).catch(() => {});
    process.exitCode = 1;
  } finally { await browser.close(); }
})();
