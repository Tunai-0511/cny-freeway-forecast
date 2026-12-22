// freeway.tun9i.com：http 轉 https、/api/trip 把一句話交給 Claude 拆成行程需求，其餘交給靜態檔。
// wrangler dev 只跑 http，而且會把 request.url 改寫成正式網域，所以本機預覽要加
// --var LOCAL_DEV:1 關掉轉址（npm run preview 已經帶了）。
import Anthropic from '@anthropic-ai/sdk';
import { parseAnyTrip } from './ai-trip.js';

const MAX_CHARS = 200;

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.protocol === 'http:' && env.LOCAL_DEV !== '1') {
      url.protocol = 'https:';
      return Response.redirect(url.toString(), 301);
    }
    if (url.pathname === '/api/trip') return tripApi(request, env);
    return env.ASSETS.fetch(request);
  },
};

const json = (body, status = 200) => new Response(JSON.stringify(body), {
  status, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' },
});

// 回 { need } 或 { error }；error 是 off（沒設金鑰）、busy（次數到了）、bad（句子不合格）、ai（Claude 沒回好）。
// 不論哪種錯，網頁都會改用關鍵字比對，所以這裡不重試。句子不記錄。
async function tripApi(request, env) {
  if (request.method !== 'POST') return json({ error: 'bad' }, 405);
  // 只收這個網站自己送來的 JSON（別的網站的網頁送不了 application/json 又沒有 CORS）
  if (!(request.headers.get('content-type') || '').startsWith('application/json')) return json({ error: 'bad' }, 415);
  const ip = request.headers.get('cf-connecting-ip') || 'local';
  for (const [lim, key] of [[env.PLAN_PER_IP, ip], [env.PLAN_ALL, 'all']]) {
    if (lim && !(await lim.limit({ key })).success) return json({ error: 'busy' }, 429);
  }
  if (!env.ANTHROPIC_API_KEY) return json({ error: 'off' }, 503);

  let text;
  try { ({ text } = await request.json()); } catch { return json({ error: 'bad' }, 400); }
  if (typeof text !== 'string' || !text.trim() || text.length > MAX_CHARS) return json({ error: 'bad' }, 400);

  // 本機預覽（LOCAL_DEV）多回 token 用量和錯誤原因，給 deploy/tools/try-trip.mjs 算花費；正式站不回
  const dev = env.LOCAL_DEV === '1';
  try {
    const { need, usage, stop } = await parseAnyTrip(env.ANTHROPIC_API_KEY, text.trim());
    const extra = dev ? { usage, stop } : {};
    return need ? json({ need, ...extra }) : json({ error: 'ai', ...extra }, 502);
  } catch (e) {
    const extra = dev ? { debug: { type: e.constructor.name, status: e.status ?? null, message: String(e.message).slice(0, 300) } } : {};
    if (e instanceof Anthropic.AuthenticationError || e instanceof Anthropic.PermissionDeniedError) return json({ error: 'off', ...extra }, 503);
    if (e instanceof Anthropic.RateLimitError) return json({ error: 'busy', ...extra }, 429);
    return json({ error: 'ai', ...extra }, 502);   // 其他 API 錯誤、逾時、連不上、JSON 壞掉
  }
}
