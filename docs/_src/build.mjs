// Dựng các file HTML trong docs/ từ mảnh nội dung trong docs/_src/pages/.
// Chạy:  node docs/_src/build.mjs
//
// Vì sao có bước dựng: mười bốn tài liệu dùng chung một bộ style và một thanh
// điều hướng. Chép tay stylesheet vào từng file thì sau vài lần sửa chúng sẽ lệch
// nhau. Sửa nội dung ở docs/_src/pages/, sửa giao diện ở docs/_src/style.css,
// rồi chạy lại lệnh trên.
//
// Bộ tài liệu này song hành với tài liệu front-end ở D:\source\FE_Trade_journal\docs
// và dùng đúng một bộ style để hai bên đọc liền mạch.

import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const HERE = dirname(fileURLToPath(import.meta.url));
const DOCS = join(HERE, "..");

const HUB = "tong-quan-backend.html";

/** Tài liệu nền tảng — đúng ở mọi endpoint, không thuộc một nhóm API nào. */
const FOUNDATION = new Set([HUB, "nen-tang-du-lieu.html", "van-hanh.html"]);

/** Nguồn sự thật cho thanh điều hướng và trang chủ tài liệu. */
export const PAGES = [
  {
    file: HUB,
    title: "Tổng quan backend",
    route: "§",
    scope: null,
    desc: "Kiến trúc bốn tầng, quy ước request và response, envelope lỗi, đa ngôn ngữ, múi giờ và bảng mã lỗi.",
  },
  {
    file: "nen-tang-du-lieu.html",
    title: "Lược đồ và tầng dữ liệu",
    route: "§",
    scope: null,
    desc: "Mười tám bảng, vòng đời kết nối SQLite, luật transaction, khuôn mẫu repository và script chuyển dữ liệu cũ.",
  },
  {
    file: "van-hanh.html",
    title: "Vận hành và kiểm thử",
    route: "§",
    scope: null,
    desc: "Biến môi trường, cách chạy, chiến lược test, dữ liệu demo, triển khai và danh sách code cũ phải dọn.",
  },
  {
    file: "api-auth.html",
    title: "Xác thực và phiên",
    route: "/auth",
    scope: "app/api/v1/auth.py",
    desc: "Bốn endpoint, cặp token, xoay vòng refresh token, giới hạn số lần thử và thu hồi phiên khi đổi mật khẩu.",
  },
  {
    file: "api-settings.html",
    title: "Cài đặt người dùng",
    route: "/settings",
    scope: "app/api/v1/settings.py",
    desc: "Sáu khoá tuỳ chọn trong một bảng key-value, cập nhật từng phần, và nơi duy nhất kiểm kiểu.",
  },
  {
    file: "api-symbols.html",
    title: "Danh mục và báo giá",
    route: "/symbols · /quotes",
    scope: "app/api/v1/symbols.py",
    desc: "Bảy mã giao dịch, tên hiển thị theo ngôn ngữ, và báo giá nhập tay ở giai đoạn chưa nối nhà cung cấp.",
  },
  {
    file: "api-accounts.html",
    title: "Tài khoản và dòng vốn",
    route: "/account · /cash-flows",
    scope: "app/api/v1/accounts.py",
    desc: "Vốn hiện có tính từ bốn thành phần, nạp rút vốn, và vì sao không có cột tổng nào được lưu.",
  },
  {
    file: "api-plans.html",
    title: "Kế hoạch giao dịch",
    route: "/plans",
    scope: "app/api/v1/plans.py",
    desc: "Hai khung thời gian, mười tám trường, kích hoạt trong một transaction và ba nhánh 409 khi xoá.",
  },
  {
    file: "api-trades.html",
    title: "Lệnh giao dịch",
    route: "/trades",
    scope: "app/api/v1/trades.py",
    desc: "Một bản ghi cho cả lệnh mở lẫn lệnh đã đóng, công thức P&L, phân trang và thống kê trên toàn tập lọc.",
  },
  {
    file: "api-overview.html",
    title: "Tổng quan phiên",
    route: "/overview",
    scope: "app/api/v1/overview.py",
    desc: "Một request gom ba khối: bốn thẻ tổng hợp, kế hoạch đang chạy và hướng dẫn chiến lược.",
  },
  {
    file: "api-reports.html",
    title: "Báo cáo hiệu suất",
    route: "/reports",
    scope: "app/api/v1/reports.py",
    desc: "Một tham số khung thời gian, năm chuỗi số liệu, gom nhóm theo múi giờ người dùng bằng SQL.",
  },
  {
    file: "api-market.html",
    title: "Dữ liệu thị trường",
    route: "/market",
    scope: "app/api/v1/market.py",
    desc: "Phân tích AI, tin tức và lịch kinh tế — ba khối đọc cache, chỉ gọi nhà cung cấp khi người dùng bấm.",
  },
  {
    file: "api-market-outlooks.html",
    title: "Nhận định thị trường",
    route: "/market-outlooks",
    scope: "app/api/v1/market_outlooks.py",
    desc: "Năm thẻ nhận định, một khung thời gian một thẻ, luật thẻ mới thay thế thẻ cũ cùng khung.",
  },
  {
    file: "api-strategy-notes.html",
    title: "Chiến lược và bài học kinh nghiệm",
    route: "/strategy-notes",
    scope: "app/api/v1/strategy_notes.py",
    desc: "Hai loại ghi chú tự do trong một bảng, phân biệt bằng kind — CRUD đơn giản, không luật nghiệp vụ khác.",
  },
];

const linksPath = join(HERE, "links.json");
const LINKS = existsSync(linksPath)
  ? JSON.parse(readFileSync(linksPath, "utf8"))
  : {};

/** Địa chỉ của một tài liệu: URL đã publish nếu có, không thì đường dẫn tương đối. */
const href = (file) => LINKS[file] ?? `./${file}`;

const esc = (s) =>
  s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

/**
 * Đổi liên kết tương đối trong nội dung thành URL thật khi tài liệu đó đã publish.
 * Mỗi tài liệu publish thành một trang riêng nên `./api-auth.html` không giải được
 * ở đó; đọc file cục bộ thì đường dẫn tương đối vẫn đúng, nên giữ nguyên khi chưa
 * có URL trong links.json.
 */
function rewriteLinks(html) {
  return html.replace(/href="\.\/([A-Za-z0-9._-]+\.html)(#[A-Za-z0-9_-]+)?"/g,
    (whole, file, hash) => (LINKS[file] ? `href="${LINKS[file]}${hash ?? ""}"` : whole));
}

/** Rút mục lục trong trang từ các thẻ <section id> + <h2>. */
function tocOf(fragment) {
  const out = [];
  const re = /<section id="([^"]+)"[^>]*>[\s\S]*?<h2[^>]*>([\s\S]*?)<\/h2>/g;
  let m;
  while ((m = re.exec(fragment)) !== null) {
    out.push({ id: m[1], title: m[2].replace(/<[^>]+>/g, "").trim() });
  }
  return out;
}

function rail(page, fragment) {
  const isHub = page.file === HUB;
  const toc = tocOf(fragment);
  const parts = [];

  parts.push(`<nav class="rail">`);

  if (isHub) {
    parts.push(`  <div class="rail-brand">
    <div class="rail-mark">M</div>
    <div class="rail-name">Meridian Journal<span>Thiết kế backend</span></div>
  </div>`);
  } else {
    parts.push(`  <a class="back" href="${href(HUB)}">&#8592; Tổng quan backend</a>`);
    parts.push(`  <div class="rail-brand">
    <div class="rail-mark">M</div>
    <div class="rail-name">${esc(page.title)}<span>${esc(page.route)}</span></div>
  </div>`);
  }

  if (toc.length) {
    parts.push(`  <div class="rail-group">Trong trang</div>`);
    for (const t of toc) {
      parts.push(`  <a href="#${t.id}"><span class="r">§</span> ${esc(t.title)}</a>`);
    }
  }

  if (isHub) {
    const link = (p) =>
      `  <a href="${href(p.file)}"><span class="r">${esc(p.route)}</span> ${esc(p.title)}</a>`;

    const foundation = PAGES.filter((p) => p.file !== HUB && FOUNDATION.has(p.file));
    if (foundation.length) {
      parts.push(`  <div class="rail-group">Nền tảng</div>`);
      for (const p of foundation) parts.push(link(p));
    }

    parts.push(`  <div class="rail-group">Thiết kế API</div>`);
    for (const p of PAGES) {
      if (FOUNDATION.has(p.file)) continue;
      parts.push(link(p));
    }
  }

  parts.push(`</nav>`);
  return parts.join("\n");
}

const HEAD = `<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600&display=swap">`;

const css = readFileSync(join(HERE, "style.css"), "utf8");

let built = 0;
for (const page of PAGES) {
  const src = join(HERE, "pages", page.file);
  if (!existsSync(src)) {
    console.warn(`bỏ qua (chưa có mảnh nội dung): ${page.file}`);
    continue;
  }
  const fragment = readFileSync(src, "utf8");
  const titleTag = page.file === HUB
    ? "Thiết kế backend Meridian Journal"
    : `${page.title} · Backend Meridian Journal`;

  const html = [
    `<title>${esc(titleTag)}</title>`,
    HEAD,
    ``,
    `<style>`,
    css.trimEnd(),
    `</style>`,
    ``,
    `<div class="shell">`,
    ``,
    rail(page, fragment),
    ``,
    `<main class="main">`,
    rewriteLinks(fragment.trimEnd()),
    `</main>`,
    `</div>`,
    ``,
  ].join("\n");

  writeFileSync(join(DOCS, page.file), html, "utf8");
  built += 1;
}

console.log(`đã dựng ${built}/${PAGES.length} tài liệu vào docs/`);
