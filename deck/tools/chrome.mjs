// 找瀏覽器執行檔（shot、notes、anim、scan 共用）：先看環境變數 CHROME，再找常見的安裝位置。
// puppeteer-core 不會自己下載瀏覽器，都找不到就停下來，說明怎麼指定。
import fs from 'node:fs';

const CANDIDATES = [
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',   // Mac
  '/Applications/Chromium.app/Contents/MacOS/Chromium',
  '/snap/bin/chromium',                                               // Linux
  '/usr/bin/chromium-browser',
  '/usr/bin/chromium',
  '/usr/bin/google-chrome',
  '/usr/bin/google-chrome-stable',
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',       // Windows
  'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
];

export function findChrome() {
  const p = process.env.CHROME || CANDIDATES.find((c) => fs.existsSync(c));
  if (!p) {
    console.error('找不到 Chrome／Chromium。請用環境變數指定瀏覽器執行檔的完整路徑，例如：\n'
      + '  CHROME=/path/to/chrome node tools/shot.mjs');
    process.exit(1);
  }
  return p;
}

// 筆刷要用 WebGL。Mac 用內建的 Metal；Linux 用軟體繪圖（Chromium 159 起要明講，不然拿不到 WebGL），不跟別的程式搶顯示卡
export const GL_ARGS = process.platform === 'darwin' ? ['--use-angle=metal'] : ['--allow-file-access-from-files', '--enable-unsafe-swiftshader'];
