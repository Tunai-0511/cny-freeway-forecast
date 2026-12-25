// 台灣的真實地形，太陽照日期和時刻的真實方位打光；國道上的車照那一刻的車速開。純 WebGL2，沒有外部套件。
// 座標：x 往東、y 往南（公里，和 net.js 同一套），z 往上（高度放大 EX 倍才看得出山）。鏡頭在南邊往北看，北邊永遠在上。
import TER from './data/terrain.js';
import { NET, speedAt, xyAt, LEVEL } from './trip.js';

const EX = 3.5, FOV = Math.tan((26 / 2) * Math.PI / 180);
const COL = ['#fff8ea', '#ffbe5c', '#ff6b4a'];   // 順、塞、很塞；線也跟著變粗
const FAT = [1, 1.9, 2.9];
const RGB = COL.map((c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16) / 255));
const mix = (a, b, u) => a.map((v, i) => v + (b[i] - v) * u), clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), smooth = (a, b, x) => { const u = clamp((x - a) / (b - a)); return u * u * (3 - 2 * u); };

// ---------- 太陽 ----------
/** 台灣中部、某一天、某個鐘點的太陽：高度角（度）和方向（x 東、y 南、z 上） */
export function sun(hour, date) {
  const n = Math.floor((Date.parse(date) - Date.parse(`${date.slice(0, 4)}-01-01`)) / 864e5) + 1, dec = (-23.44 * Math.cos(((n + 10) / 365) * 2 * Math.PI) * Math.PI) / 180;
  const lat = (23.8 * Math.PI) / 180, b = ((n - 81) / 364) * 2 * Math.PI, eot = 9.87 * Math.sin(2 * b) - 7.53 * Math.cos(b) - 1.5 * Math.sin(b);
  const H = (((hour + (121 - 120) / 15 + eot / 60 - 12) * 15) * Math.PI) / 180;
  const up = Math.sin(lat) * Math.sin(dec) + Math.cos(lat) * Math.cos(dec) * Math.cos(H), east = -Math.cos(dec) * Math.sin(H), north = Math.cos(lat) * Math.sin(dec) - Math.sin(lat) * Math.cos(dec) * Math.cos(H);
  return { alt: (Math.asin(up) * 180) / Math.PI, dir: [east, -north, up] };
}
const KEY = [   // 太陽高度 → 天光、直射光、霧色、海的亮度
  [-14, [.030, .052, .130], [0, 0, 0], [.012, .026, .070], .30],
  [-6, [.095, .090, .250], [0, 0, 0], [.110, .075, .235], .42],
  [-1, [.300, .190, .360], [1.05, .43, .24], [.620, .250, .300], .62],
  [4, [.315, .290, .420], [3.20, 2.00, 1.02], [.900, .500, .340], .86],
  [14, [.270, .345, .500], [2.05, 1.62, 1.10], [.520, .640, .760], 1],
  [40, [.235, .335, .490], [1.52, 1.38, 1.14], [.330, .520, .690], .96],
  [90, [.235, .340, .500], [1.50, 1.39, 1.18], [.330, .530, .700], .96],
];
function light(hour, date) {
  const s = sun(hour, date); let i = 0; while (i < KEY.length - 2 && KEY[i + 1][0] <= s.alt) i++;
  const a = KEY[i], b = KEY[i + 1], u = clamp((s.alt - a[0]) / (b[0] - a[0]));
  return { ...s, amb: mix(a[1], b[1], u), sun: mix(a[2], b[2], u), haze: mix(a[3], b[3], u), sea: a[4] + (b[4] - a[4]) * u, night: 1 - smooth(-7, 3, s.alt), low: smooth(-9, -3, s.alt) * (1 - smooth(6, 18, s.alt)), glow: smooth(-11, -2, s.alt) * (1 - smooth(-1, 5, s.alt)), mist: smooth(-6, 3, s.alt) * (1 - smooth(9, 24, s.alt)) * (s.dir[0] > 0 ? 1 : .45) };
}
/** 給時刻表那條天色帶用 */
export function skyColor(hour, date) { const l = light(hour, date), c = mix(l.haze, l.amb, .35).map((v) => Math.round(255 * clamp(v * 1.25) ** (1 / 1.9))); return `rgb(${c})`; }

// ---------- 著色器 ----------
const HEAD = `#version 300 es
precision highp float; precision highp sampler2D;
uniform vec3 eye, fwd, up; uniform vec2 lens, res; uniform float ex;
vec4 proj(vec3 p){ vec3 d=p-eye; float w=dot(d,fwd); return vec4(d.x/lens.x, dot(d,up)/lens.y, ((w-20.)/(6000.-20.)*2.-1.)*w, w); }
`;
const FIELD = `uniform sampler2D fine, wide, shade; uniform vec4 fbox, wbox;   // x0,y0,寬,高（公里）
vec2 fuv(vec2 p){ return (p-fbox.xy)/fbox.zw; } vec2 wuv(vec2 p){ return (p-wbox.xy)/wbox.zw; }
float inside(vec2 p){ vec2 u=fuv(p); vec2 e=min(u,1.-u)*fbox.zw; return smoothstep(0.,14.,min(e.x,e.y)); }
vec4 ground(vec2 p){ vec4 w=texture(wide,wuv(p)); float k=inside(p); if(k<=0.) return w; return mix(w,texture(fine,fuv(p)),k); }   // 高度、凹凸、東西坡度、南北坡度
`;
const VS_LAND = HEAD + FIELD + `uniform ivec2 cells; uniform vec4 box; uniform float drop, wideOnly; out vec3 P;
void main(){ int q=gl_VertexID; ivec2 c=ivec2(q%(cells.x+1),q/(cells.x+1)); vec2 p=box.xy+box.zw*vec2(c)/vec2(cells);
 if(wideOnly>.5) p+=700.*(vec2(equal(c,cells))-vec2(equal(c,ivec2(0))));   // 最外圈往外拉，海一直鋪到畫面外
 float h=max(ground(p).r,0.); P=vec3(p,h); gl_Position=proj(vec3(p,h*ex-drop)); }`;
const FS_LAND = HEAD + FIELD + `in vec3 P; out vec4 o; uniform vec3 L, sunC, amb, haze, moonD, moonC; uniform float seaL, time, pxkm, dist, wideOnly, mist;
float hs(vec2 p){ p=fract(p*vec2(.1031,.1130)); p+=dot(p,p.yx+33.33); return fract((p.x+p.y)*p.x*7.13); }
float n2(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f); return mix(mix(hs(i),hs(i+vec2(1,0)),f.x),mix(hs(i+vec2(0,1)),hs(i+vec2(1,1)),f.x),f.y)*2.-1.; }
vec3 landC(float h,float ao){ // 平原、丘陵林、深山林、高山草坡、岩石
 vec3 c=mix(vec3(.165,.185,.080),vec3(.105,.165,.055),smoothstep(.02,.14,h)); c=mix(c,vec3(.040,.108,.034),smoothstep(.10,.6,h)); c=mix(c,vec3(.026,.082,.036),smoothstep(.7,1.9,h));
 c=mix(c,vec3(.125,.130,.060),smoothstep(2.2,2.9,h)); c=mix(c,vec3(.36,.325,.28),smoothstep(2.85,3.45,h)); return c*(1.+ao*.35); }
void main(){ vec2 p=P.xy; float in0=inside(p); if(wideOnly>.5&&in0>=1.) discard;
 vec4 g=ground(p); vec2 sl=g.ba; float cn=smoothstep(30.,-40.,p.y-200.+1.13*(p.x+110.));   // 海峽對岸：退到海的顏色裡，只留一點海岸
 vec3 V=normalize(eye-vec3(p,max(g.r,0.)*ex)); vec3 col=vec3(0.); float land=smoothstep(-.004,.006,g.r)*(1.-.93*cn);
 float sh=in0>0.?mix(1.,texture(shade,fuv(p)).r,in0):1.;
 if(land>0.){ vec3 N=normalize(vec3(-sl*2.3,1.)); vec3 A=landC(max(g.r,0.),g.g); if(in0<=0.) A=mix(A,vec3(.2,.22,.2),.45);
   float d=max(dot(N,L),0.)*sh, m=max(dot(N,moonD),0.), sky=.72+.28*N.z+g.g*.28; col=A*(amb*sky*1.25+sunC*d*1.55+moonC*m); }
 if(land<1.){ float dep=max(max(-g.r,0.),max(cn,smoothstep(-52.,-95.,p.x))*.13); vec3 N=normalize(vec3(-sl*1.1*(1.-.9*cn),1.));
   vec3 S=mix(vec3(.026,.262,.312),vec3(.006,.108,.212),smoothstep(.003,.042,dep)); S=mix(S,vec3(.004,.075,.185),smoothstep(.06,.4,dep)); S=mix(S,vec3(.002,.036,.120),smoothstep(.4,2.6,dep)); S=mix(S,vec3(.001,.018,.072),smoothstep(2.6,5.5,dep));
   vec3 l0=normalize(vec3(-.55,-.6,.75)); S*=.70+.52*max(dot(N,l0),0.)+g.g*.14; S*=seaL*(.45+.60*clamp((amb+sunC*.24)*1.35,0.,1.7));
   float k=1./(pxkm*2.6); vec2 w=vec2(n2(p*k+time*.5),n2(p.yx*k*1.07-time*.45))*.085+vec2(n2(p*k*.13-time*.2),n2(p.yx*k*.12+time*.22))*.055;
   vec3 W=normalize(vec3(w,1.)); float sp=pow(max(dot(reflect(-L,W),V),0.),42.)*step(0.,L.z)*sh; S+=sunC*sp*.34; vec3 M=reflect(-moonD,W); S+=moonC*pow(max(dot(M,V),0.),30.)*.03;
   float fo=smoothstep(.030,.0,dep)*(1.-land)*(1.-cn); S=mix(S,S*1.5+amb*.22,fo*.75); col=mix(S,col,land); }
 float far=length(p-eye.xy); float hz=1.-exp(-max(far-dist*.72,0.)/(dist*2.1)); hz=clamp(hz*.62+exp(-max(g.r,0.)*3.2)*.022,0.,.8); col=mix(col,haze*.62,hz);
 // 清晨、傍晚山谷裡的薄霧
 if(mist*land>.01&&g.r>.25&&g.r<2.2){float mi=mist*land*smoothstep(.25,.7,g.r)*(1.-smoothstep(1.1,2.2,g.r))*smoothstep(-.1,1.,.6*n2(p*.05+time*.012)+.4*n2(p*.13-time*.016)-g.g*.35); col=mix(col,amb*1.05+vec3(.10)+sunC*.12,mi*.22*clamp((dist-150.)/900.,.18,1.)); }
 float y=dot(col,vec3(.2126,.7152,.0722)); col=max(mix(vec3(y),col,1.12),0.); col*=1.06; col=(col*(2.51*col+.03))/(col*(2.43*col+.59)+.14); o=vec4(pow(clamp(col,0.,1.),vec3(1./2.2)),1.); }`;
const VS_FULL = `#version 300 es
out vec2 u; void main(){ vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2); u=p; gl_Position=vec4(p*2.-1.,0.,1.); }`;
const FS_SHADE = `#version 300 es
precision highp float; precision highp sampler2D; in vec2 u; out vec4 o; uniform sampler2D fine; uniform vec2 size; uniform vec3 L;
void main(){ if(L.z<=0.){ o=vec4(0.); return; } vec2 d=normalize(L.xy+1e-5); float slope=L.z/max(length(L.xy),1e-4); float h=max(texture(fine,u).r,0.), lit=1., t=.45;
 for(int i=0;i<44;i++){ vec2 q=u+d*t/size; if(any(lessThan(q,vec2(0.)))||any(greaterThan(q,vec2(1.)))) break; float z=h+.012+t*slope/2.4; float b=max(texture(fine,q).r,0.); lit=min(lit,1.-clamp((b-z)*14./(1.+t*.05),0.,1.)); if(z>4.2||lit<=0.) break; t*=1.13; t+=.12; }
 o=vec4(lit); }`;
// 線：每個點左右各推出半個線寬（像素）
const VS_LINE = HEAD + `layout(location=0) in vec3 a; layout(location=1) in vec3 b; layout(location=2) in float s; layout(location=3) in vec4 c; uniform float w, grow; out vec4 C; out float S, R;
void main(){ vec4 p=proj(vec3(a.xy,a.z*ex)), q=proj(vec3(b.xy,b.z*ex)); vec2 d=(q.xy/q.w-p.xy/p.w)*res; d=length(d)>1e-6?normalize(d):vec2(1,0); R=w*.5*abs(s)+grow; S=sign(s)*(R+1.); p.xy+=vec2(-d.y,d.x)*S/res*2.*p.w; gl_Position=p; C=c; }`;
const FS_LINE = `#version 300 es
precision highp float; in vec4 C; in float S, R; uniform float alpha, soft; uniform vec4 tint; uniform vec2 fade; out vec4 o; void main(){ float a=clamp((R+.5-abs(S))/soft,0.,1.)*smoothstep(fade.x,fade.y,gl_FragCoord.x); vec4 c=mix(C,vec4(tint.rgb,1.),tint.a); o=vec4(c.rgb,c.a*a*alpha); }`;
const VS_CAR = HEAD + `layout(location=0) in vec3 a; layout(location=1) in vec3 b; layout(location=2) in float k; uniform float w, side, halo; out vec2 q; out float K, T;
void main(){ vec2 c=vec2(gl_VertexID&1,gl_VertexID>>1)*2.-1.; vec4 p=proj(vec3(a.xy,a.z*ex)), r=proj(vec3(b.xy,b.z*ex)); vec2 d=(p.xy/p.w-r.xy/r.w)*res; float m=length(d); vec2 t=m>1e-4?d/m:vec2(1,0), n=vec2(t.y,-t.x);
 vec4 o=halo>.5?p:(c.x>0.?p:r); vec2 x=n*side+(halo>.5?t*c.x*w+n*c.y*w:n*c.y*w+t*c.x*w*.35); o.xy+=x/res*2.*o.w; gl_Position=o; q=c; K=k; T=c.x*.5+.5; }`;
const FS_CAR = `#version 300 es
precision highp float; in vec2 q; in float K, T; uniform float night, halo, alpha; uniform vec2 fade; out vec4 o;
void main(){ float seen=alpha*smoothstep(fade.x,fade.y,gl_FragCoord.x); vec3 c=mix(vec3(1.,.98,.92),K>.5?vec3(1.,.20,.12):vec3(1.,.87,.60),night); if(halo>.5){ o=vec4(c,pow(max(1.-length(q),0.),2.2)*seen); return; }
 float t=clamp(T,0.,1.); c=mix(c,vec3(1.),smoothstep(.80,1.,t)*(K>.5?.35:.8)); o=vec4(c,smoothstep(1.,.45,abs(q.y))*pow(t,1.5)*seen); }`;
const VS_LAMP = HEAD + `layout(location=0) in vec3 a; layout(location=1) in vec2 k; uniform float size, on; out vec4 C; void main(){ gl_Position=proj(vec3(a.xy,a.z*ex)); gl_PointSize=max(1.,size*k.x); C=vec4(mix(vec3(1.,.66,.30),vec3(1.,.90,.70),fract(k.y*7.)),k.y*on*min(1.,size*k.x)); }`;
const FS_LAMP = `#version 300 es
precision mediump float; in vec4 C; out vec4 o; void main(){ float r=length(gl_PointCoord*2.-1.); o=vec4(C.rgb,C.a*smoothstep(1.,.2,r)); }`;
const FS_COPY = `#version 300 es
precision highp float; out vec4 o; uniform sampler2D t; uniform vec4 zone; uniform vec2 foot; uniform float H, dim;
void main(){ vec2 q=gl_FragCoord.xy; vec3 c=texelFetch(t,ivec2(q),0).rgb; float y=H-q.y, L=dot(c*c,vec3(.2126,.7152,.0722));
 float a=max(1.-smoothstep(zone.x,zone.y,q.x),1.-smoothstep(zone.z,zone.w,y)), b=1.-smoothstep(foot.x,foot.y,q.y);
 c*=mix(vec3(1.),vec3(.76,.88,1.),a)/sqrt(1.+L*(a/.21+b/.10+dim/.02)); o=vec4(mix(c,vec3(.012,.066,.140),b*.52),1.); }`;

function program(g, vs, fs) {
  const p = g.createProgram();
  for (const [t, s] of [[g.VERTEX_SHADER, vs], [g.FRAGMENT_SHADER, fs]]) { const x = g.createShader(t); g.shaderSource(x, s); g.compileShader(x); if (!g.getShaderParameter(x, g.COMPILE_STATUS)) throw new Error(g.getShaderInfoLog(x)); g.attachShader(p, x); }
  g.linkProgram(p); if (!g.getProgramParameter(p, g.LINK_STATUS)) throw new Error(g.getProgramInfoLog(p));
  const u = {}; for (let i = 0; i < g.getProgramParameter(p, g.ACTIVE_UNIFORMS); i++) { const n = g.getActiveUniform(p, i).name; u[n] = g.getUniformLocation(p, n); }
  return { p, u };
}
/** 原始海深在淺海有一格一格的小坑（每 11 格一個），取 11 格平均磨掉；陸地和岸邊不動 */
function calm(z, W, H) {
  let a = z.map((v) => Math.min(v, 0));
  for (const [n, m, s, t] of [[H, W, 1, W], [W, H, W, 1], [H, W, 1, W], [W, H, W, 1]]) {   // 橫、直各兩次；n 條線、每條 m 格、一格跳 s、一條跳 t
    const b = new Float32Array(a.length);
    for (let q = 0; q < n; q++) { const o = q * t, v = (i) => a[o + clamp(i, 0, m - 1) * s]; let sum = 0; for (let i = -5; i <= 5; i++) sum += v(i); for (let i = 0; i < m; i++) { b[o + i * s] = sum / 11; sum += v(i + 6) - v(i - 5); } }
    a = b;
  }
  for (let i = 0; i < z.length; i++) if (z[i] < -.004) z[i] += (a[i] - z[i]) * smooth(.004, .012, -z[i]);
  return z;
}
async function heights(url, { W, H, res }, flat) {
  const im = new Image(); im.src = new URL(url, import.meta.url); await im.decode();
  const c = document.createElement('canvas'); c.width = W; c.height = H; const x = c.getContext('2d', { willReadFrequently: true }); x.drawImage(im, 0, 0);
  const d = x.getImageData(0, 0, W, H).data, f = new Float32Array(W * H * 4), z = new Float32Array(W * H), h = (i, j) => z[clamp(j, 0, H - 1) * W + clamp(i, 0, W - 1)];
  for (let i = 0; i < z.length; i++) z[i] = ((d[i * 4] << 8 | d[i * 4 + 1]) - 12000) / 1000;
  if (flat) calm(z, W, H);
  for (let j = 0, k = 0; j < H; j++) for (let i = 0; i < W; i++, k += 4) { f[k] = h(i, j); f[k + 1] = (d[k + 2] - 127.5) / 127.5; f[k + 2] = (h(i + 1, j) - h(i - 1, j)) / (2 * res); f[k + 3] = (h(i, j + 1) - h(i, j - 1)) / (2 * res); }
  return f;
}

// ---------- 車流 ----------
const ROADS = ['N1', 'N3', 'N5'], LINK = NET.links.map(([road, dir, a, b], i) => ({ i, road, dir, a, b }));
const LANES = ROADS.flatMap((r) => ['S', 'N'].map((dir) => { const L = LINK.filter((l) => l.road === r && l.dir === dir); return { road: r, dir, s: dir === 'S' ? 1 : -1, L, a: L[0].a, b: L[L.length - 1].b, cars: [], next: 0 }; }));
/** 把折來折去的座標磨平（只影響畫面，不影響計算） */
export function soft(P, n = 7) { return P.map((p, i) => { const m = Math.min(n, i, P.length - 1 - i); let x = 0, y = 0, s = 0; for (let k = -m; k <= m; k++) { const w = m + 1 - Math.abs(k), q = P[i + k]; x += q[0] * w; y += q[1] * w; s += w; } return [x / s, y / s]; }); }
const STEP = .5, WAY = Object.fromEntries(ROADS.map((r) => { const k0 = NET.roads[r].pts[0][0], k1 = NET.roads[r].pts.at(-1)[0], P = []; for (let k = k0; k <= k1; k += STEP) P.push(xyAt(r, k)); return [r, { k0, P: soft(P) }]; }));
const on = (r, km) => { const { k0, P } = WAY[r], u = clamp((km - k0) / STEP, 0, P.length - 1.001), i = u | 0, f = u - i, a = P[i], b = P[i + 1]; return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f]; };
const linkAt = (lane, km) => { let lo = 0, hi = lane.L.length - 1; const v = km * lane.s; while (lo < hi) { const m = (lo + hi + 1) >> 1; if (lane.L[m].a * lane.s <= v) lo = m; else hi = m - 1; } return lane.L[lo].i; };
const THIN = 3.8;   // 每幾台車畫一台
const ease = (u) => (u < .5 ? 4 * u * u * u : 1 - (-2 * u + 2) ** 3 / 2);
const HOME = [[208, 28], [110, 385], [28, 270], [40, 215], [196, 120]];

export class Scene {
  constructor(canvas, labels) {
    this.cv = canvas; this.labels = labels; this.hour = 12; this.date = NET.from; this.pack = null; this.day = 0; this.route = null; this.box = null; this.pad = null; this.cam = null; this.time = 0; this.ready = false; this.want = [0, 1, 0, 1, 0, 1, 0];   // 要壓暗的範圍（像素）：字的右邊從哪到哪、上面從哪到哪、底下從哪到哪、整片
    this.still = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const g = (this.g = canvas.getContext('webgl2', { antialias: false, alpha: false, powerPreference: 'high-performance' }));
    if (!g) throw new Error('webgl');
    g.getExtension('EXT_color_buffer_float'); g.getExtension('OES_texture_float_linear');
    this.P = { land: program(g, VS_LAND, FS_LAND), shade: program(g, VS_FULL, FS_SHADE), line: program(g, VS_LINE, FS_LINE), car: program(g, VS_CAR, FS_CAR), copy: program(g, VS_FULL, FS_COPY), lamp: program(g, VS_LAMP, FS_LAMP) };
    this.carBuf = g.createBuffer(); this.carVao = g.createVertexArray();
    g.bindVertexArray(this.carVao); g.bindBuffer(g.ARRAY_BUFFER, this.carBuf);
    for (const [i, n, o] of [[0, 3, 0], [1, 3, 12], [2, 1, 24]]) { g.enableVertexAttribArray(i); g.vertexAttribPointer(i, n, g.FLOAT, false, 28, o); g.vertexAttribDivisor(i, 1); }
    this.empty = g.createVertexArray();
  }
  async load() {
    const g = this.g, { fine, wide } = TER;
    const [f, w] = await Promise.all([heights('./data/terrain.webp', fine, true), heights('./data/sea.webp', wide)]);
    this.h = f; const cbf = g.getExtension('EXT_color_buffer_float') || g.getExtension('EXT_color_buffer_half_float'), aniso = g.getExtension('EXT_texture_filter_anisotropic');
    const tex = (W, H, d) => { const t = g.createTexture(); g.bindTexture(g.TEXTURE_2D, t); g.texImage2D(g.TEXTURE_2D, 0, g.RGBA16F, W, H, 0, g.RGBA, g.FLOAT, d); if (cbf) g.generateMipmap(g.TEXTURE_2D); if (cbf && aniso) g.texParameterf(g.TEXTURE_2D, aniso.TEXTURE_MAX_ANISOTROPY_EXT, 4); for (const [k, v] of [[g.TEXTURE_MIN_FILTER, cbf ? g.LINEAR_MIPMAP_LINEAR : g.LINEAR], [g.TEXTURE_MAG_FILTER, g.LINEAR], [g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE], [g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE]]) g.texParameteri(g.TEXTURE_2D, k, v); return t; };
    this.T = { fine: tex(fine.W, fine.H, f), wide: tex(wide.W, wide.H, w) };
    this.sw = fine.W / 2 | 0; this.sh = fine.H / 2 | 0;
    const t = (this.T.shade = g.createTexture()); g.bindTexture(g.TEXTURE_2D, t); g.texImage2D(g.TEXTURE_2D, 0, g.RGBA8, this.sw, this.sh, 0, g.RGBA, g.UNSIGNED_BYTE, null);
    for (const k of [g.TEXTURE_MIN_FILTER, g.TEXTURE_MAG_FILTER]) g.texParameteri(g.TEXTURE_2D, k, g.LINEAR); for (const k of [g.TEXTURE_WRAP_S, g.TEXTURE_WRAP_T]) g.texParameteri(g.TEXTURE_2D, k, g.CLAMP_TO_EDGE);
    this.fb = g.createFramebuffer(); g.bindFramebuffer(g.FRAMEBUFFER, this.fb); g.framebufferTexture2D(g.FRAMEBUFFER, g.COLOR_ATTACHMENT0, g.TEXTURE_2D, t, 0); g.bindFramebuffer(g.FRAMEBUFFER, null);
    this.mesh = { fine: this.grid(300, 510), wide: this.grid(150, 150) };
    this.fbox = [fine.X0, fine.Y0, fine.W * fine.res, fine.H * fine.res]; this.wbox = [wide.X0, wide.Y0, wide.W * wide.res, wide.H * wide.res];
    this.roads = ROADS.map((r) => { const W = WAY[r]; W.P = W.P.map((q) => this.at3(q)); return this.ribbon(W.P, () => [1, 1, 1, 1]); });
    this.lamps(); this.resize(); this.ready = true; this.lit = null;
  }
  grid(a, b) { const g = this.g, I = new Uint32Array(a * b * 6); let n = 0; for (let y = 0; y < b; y++) for (let x = 0; x < a; x++) { const i = y * (a + 1) + x; I.set([i, i + 1, i + a + 1, i + 1, i + a + 2, i + a + 1], n); n += 6; } const e = g.createBuffer(), v = g.createVertexArray(); g.bindVertexArray(v); g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, e); g.bufferData(g.ELEMENT_ARRAY_BUFFER, I, g.STATIC_DRAW); g.bindVertexArray(null); return { v, n, c: [a, b] }; }
  /** 夜裡的燈火：撒在每個交流道附近的平地上（交流道密的地方就是城市），花東沒有國道，另外加兩處 */
  lamps() {
    let a = 7; const g = this.g, rnd = () => ((a = (a * 16807) % 2147483647) / 2147483647), D = [], at = ROADS.flatMap((r) => NET.roads[r].ic.map((q) => xyAt(r, q[1])));
    at.push([172.2, 157], [172.2, 157], [126.3, 292.3], [126.3, 292.3]);
    for (const [x, y] of at) {   // 附近交流道越多，燈越密、散得越開
      const m = at.filter(([a, b]) => Math.hypot(a - x, b - y) < 9).length, n = 30 + 16 * m, big = 1.5 + .36 * m;
      for (let i = 0; i < n; i++) { const q = rnd() * 6.283, d = big * Math.sqrt(-2 * Math.log(1 - rnd() * .98)) * .8, X = x + Math.cos(q) * d, Y = y + Math.sin(q) * d, z = this.z(X, Y); if (z > .004 && z < .14) D.push(X, Y, z + .01, .5 + .9 * rnd() ** 4, (.3 + .7 * rnd() ** 2) * Math.exp(-d / (big * 3))); }
    }
    const v = g.createVertexArray(), b = g.createBuffer(); g.bindVertexArray(v); g.bindBuffer(g.ARRAY_BUFFER, b); g.bufferData(g.ARRAY_BUFFER, new Float32Array(D), g.STATIC_DRAW);
    for (const [i, n, o] of [[0, 3, 0], [1, 2, 12]]) { g.enableVertexAttribArray(i); g.vertexAttribPointer(i, n, g.FLOAT, false, 20, o); } g.bindVertexArray(null); this.town = { v, n: D.length / 5 };
  }
  /** 地面高度（公里） */
  z(x, y) { const { X0, Y0, W, H, res } = TER.fine, i = clamp(Math.round((x - X0) / res - .5), 0, W - 1), j = clamp(Math.round((y - Y0) / res - .5), 0, H - 1); return Math.max(0, this.h[(j * W + i) * 4]); }
  at3([x, y]) { return [x, y, this.z(x, y) + .02]; }
  /** color(i) → 顏色和透明度；fat(i) → 這一點要多粗（1＝平常） */
  ribbon(P, color, old, fat = () => 1) {
    const g = this.g, n = P.length, d = new Float32Array(n * 2 * 11);
    P.forEach((p, i) => { const a = P[Math.max(0, i - 1)], b = P[Math.min(n - 1, i + 1)], q = [p[0] + (b[0] - a[0]), p[1] + (b[1] - a[1]), p[2] + (b[2] - a[2])], c = color(i), f = fat(i); for (const s of [-1, 1]) d.set([...p, ...q, s * f, ...c], (i * 2 + (s > 0 ? 1 : 0)) * 11); });
    const R = old || { v: g.createVertexArray(), b: g.createBuffer() };
    g.bindVertexArray(R.v); g.bindBuffer(g.ARRAY_BUFFER, R.b); g.bufferData(g.ARRAY_BUFFER, d, g.DYNAMIC_DRAW);
    for (const [i, k, o] of [[0, 3, 0], [1, 3, 12], [2, 1, 24], [3, 4, 28]]) { g.enableVertexAttribArray(i); g.vertexAttribPointer(i, k, g.FLOAT, false, 44, o); }
    g.bindVertexArray(null); R.n = n * 2; return R;
  }

  resize() {
    const d = Math.min(2, devicePixelRatio || 1) * (this.q ?? 1); this.W = innerWidth; this.H = innerHeight; this.d = d; this.cv.width = Math.round(this.W * d); this.cv.height = Math.round(this.H * d); this.makeLayer();
    this.lens = [FOV * (this.W / this.H), FOV];
    if (this.h) { const m = this.move; this.look(this.box, this.pad || undefined, m ? Math.max(1, m.ms - (performance.now() - m.t0)) : 0); }
  }
  makeLayer() {
    const g = this.g, w = this.cv.width, h = this.cv.height; if (this.lay) { g.deleteTexture(this.lay.t); g.deleteRenderbuffer(this.lay.r); g.deleteFramebuffer(this.lay.f); }
    const t = g.createTexture(), r = g.createRenderbuffer(), f = g.createFramebuffer(); g.bindTexture(g.TEXTURE_2D, t); g.texStorage2D(g.TEXTURE_2D, 1, g.RGBA8, w, h); g.bindRenderbuffer(g.RENDERBUFFER, r); g.renderbufferStorage(g.RENDERBUFFER, g.DEPTH_COMPONENT24, w, h);
    g.bindFramebuffer(g.FRAMEBUFFER, f); g.framebufferTexture2D(g.FRAMEBUFFER, g.COLOR_ATTACHMENT0, g.TEXTURE_2D, t, 0); g.framebufferRenderbuffer(g.FRAMEBUFFER, g.DEPTH_ATTACHMENT, g.RENDERBUFFER, r); g.bindFramebuffer(g.FRAMEBUFFER, null); this.lay = { t, r, f }; this.landAt = 0;
  }
  /** 畫太慢就降一點解析度；降了沒有比較快（例如顯示晶片在忙別的），就調回來、不再試 */
  adapt(dt) {
    if (document.hidden || dt > .5 || this.fixed) return; this.slow = (this.slow ?? .016) * .94 + dt * .06; this.n = (this.n || 0) + 1; if (this.n < 50) return;
    const q = this.q ?? 1;
    if (this.was) { if (this.slow > this.was * .85) { this.q = Math.min(1, q / .8); this.fixed = true; this.resize(); return; } this.was = 0; }
    if (this.slow > .034 && q > .55) { this.was = this.slow; this.q = q * .8; this.n = 0; this.resize(); }
  }
  eyeOf(c) { const s = Math.sin(c.p), k = Math.cos(c.p); return { E: [c.x, c.y + c.d * s, c.d * k], F: [0, -s, -k], U: [0, -k, s] }; }
  /** 公里座標（含高度）→ 畫面像素 */
  px(p, c = this.cam) {
    const { E, F, U } = c === this.cam && this.eo ? this.eo : this.eyeOf(c), z = (p[2] ?? this.z(p[0], p[1])) * EX, X = p[0] - E[0], Y = p[1] - E[1], Z = z - E[2];
    const w = Y * F[1] + Z * F[2]; return [(X / (w * this.lens[0]) + 1) * this.W / 2, (1 - (Y * U[1] + Z * U[2]) / (w * this.lens[1])) * this.H / 2];
  }
  look(pts, pad = { t: 40, r: 40, b: 40, l: 40 }, ms = 1700) {
    this.box = pts; this.pad = pad;
    const P = (pts || HOME).filter((_, i, a) => a.length < 60 || i % 8 === 0 || i === a.length - 1).map((p) => [p[0], p[1], this.z(p[0], p[1])]);
    const w = Math.max(80, this.W - pad.l - pad.r), h = Math.max(80, this.H - pad.t - pad.b), cx = pad.l + w / 2, cy = pad.t + h / 2;
    const c = { x: 120, y: 200, d: 900, p: (pts ? 36 : 33) * Math.PI / 180 };
    for (let i = 0; i < 14; i++) {
      const Q = P.map((p) => this.px(p, c)), x0 = Math.min(...Q.map((q) => q[0])), x1 = Math.max(...Q.map((q) => q[0])), y0 = Math.min(...Q.map((q) => q[1])), y1 = Math.max(...Q.map((q) => q[1]));
      c.d = clamp(c.d * clamp(Math.max((x1 - x0) / w, (y1 - y0) / h), .5, 2), 420, 2600);
      const km = (2 * c.d * FOV) / this.H; c.x += ((x0 + x1) / 2 - cx) * km; c.y += (((y0 + y1) / 2 - cy) * km) / Math.cos(c.p);
    }
    if (!this.cam || !ms || this.still) { this.cam = c; this.move = null; } else this.move = { a: this.cam, b: c, t0: performance.now(), ms };
    this.eo = null;
  }
  /** 開場：從高空降下來 */
  intro() { const b = this.cam; this.cam = { ...b, d: b.d * 2.3, p: .12, y: b.y - 40 }; this.move = { a: this.cam, b, t0: performance.now(), ms: 3600 }; }
  setPack(P, day = 0, date) { this.pack = P; this.day = day; if (date) this.date = date; this.jam = null; if (!LANES[0].cars.length) this.fill(); }
  setHour(h) { this.hour = h; }
  /** 要開的這條路；live＝拖時刻的時候直接換，不重畫一次開頭 */
  setRoute(R, live) {
    this.route = R; if (!R) return;
    const n = R.lv.length, C = R.lv.map((l) => [...RGB[l], FAT[l]]), G = C.map((_, i) => { const o = [0, 0, 0, 0]; let s = 0; for (let k = Math.max(0, i - 4); k <= Math.min(n - 1, i + 4); k++, s++) for (let j = 0; j < 4; j++) o[j] += C[k][j]; return o.map((v) => v / s); }), at = (i) => G[Math.min(i, n - 1)];
    this.rb = this.ribbon(R.pts.map((p) => this.at3(p)), (i) => [...at(i).slice(0, 3), 1], this.rb, (i) => at(i)[3]); if (!live) this.rev = 0;
  }
  v(link) { return this.pack ? speedAt(this.pack, this.day, link, this.hour * 60) || 90 : 95; }
  fill() { for (const L of LANES) { L.cars = []; const len = Math.abs(L.b - L.a); for (let q = Math.random() * 2; q < len;) { const km = L.a + L.s * q; L.cars.push(km); q += clamp(this.v(linkAt(L, km)) / 38, .35, 3.2) * THIN * (.5 + Math.random()); } } }
  step(dt) {
    for (const L of LANES) {
      const C = L.cars; let n = 0;
      for (let i = 0; i < C.length; i++) { const k = C[i] + L.s * this.v(linkAt(L, C[i])) * dt * .062; if ((L.b - k) * L.s > 0) C[n++] = k; } C.length = n;
      if ((L.next -= dt) <= 0) { C.push(L.a); L.next = (THIN / (38 * .062)) * (.5 + Math.random()); }
      if (C.length > 1400) C.splice(0, C.length - 1400);
    }
  }

  use(P) { const g = this.g, { E, F, U } = this.eo; g.useProgram(P.p); g.uniform3fv(P.u.eye, E); g.uniform3fv(P.u.fwd, F); g.uniform3fv(P.u.up, U); g.uniform2fv(P.u.lens, this.lens); g.uniform2f(P.u.res, this.cv.width, this.cv.height); g.uniform1f(P.u.ex, EX); return P.u; }
  frame(now, dt) {
    if (!this.ready) return;
    const g = this.g; this.dt = Math.min(.25, dt); this.time += Math.min(.05, dt);
    if (this.move) { const m = this.move, u = Math.min(1, (now - m.t0) / m.ms), e = ease(u), d = m.a.d * (m.b.d / m.a.d) ** e, w = m.a.d === m.b.d ? e : (d - m.a.d) / (m.b.d - m.a.d); this.cam = { d, x: m.a.x + (m.b.x - m.a.x) * w, y: m.a.y + (m.b.y - m.a.y) * w, p: m.a.p + (m.b.p - m.a.p) * e }; if (u >= 1) this.move = null; }
    this.adapt(dt); this.eo = this.eyeOf(this.cam);
    if (this.pack && !this.still) this.step(Math.min(.05, dt));
    const l = light(this.hour, this.date), key = Math.round(this.hour * 20);
    if (this.lit !== key + this.date) {      // 太陽動了才重算山的影子
      this.lit = key + this.date; const { p, u } = this.P.shade; g.bindFramebuffer(g.FRAMEBUFFER, this.fb); g.viewport(0, 0, this.sw, this.sh); g.disable(g.DEPTH_TEST); g.disable(g.BLEND); g.useProgram(p); g.activeTexture(g.TEXTURE0); g.bindTexture(g.TEXTURE_2D, this.T.fine); g.uniform1i(u.fine, 0); g.uniform2f(u.size, this.fbox[2], this.fbox[3]); g.uniform3fv(u.L, l.dir); g.bindVertexArray(this.empty); g.drawArrays(g.TRIANGLES, 0, 3); g.bindFramebuffer(g.FRAMEBUFFER, null);
    }
    const fresh = this.move || !this.landAt || now - this.landAt > 48; g.viewport(0, 0, this.cv.width, this.cv.height);
    if (fresh) {
    this.landAt = now; g.bindFramebuffer(g.FRAMEBUFFER, this.lay.f); g.clearColor(...l.haze.map((v) => v ** (1 / 2.2)), 1); g.clear(g.COLOR_BUFFER_BIT | g.DEPTH_BUFFER_BIT); g.enable(g.DEPTH_TEST); g.disable(g.BLEND);
    const U = this.use(this.P.land);
    ['fine', 'wide', 'shade'].forEach((k, i) => { g.activeTexture(g.TEXTURE0 + i); g.bindTexture(g.TEXTURE_2D, this.T[k]); g.uniform1i(U[k], i); });
    g.uniform4fv(U.fbox, this.fbox); g.uniform4fv(U.wbox, this.wbox); g.uniform3fv(U.L, l.dir); g.uniform3fv(U.sunC, l.sun); g.uniform3fv(U.amb, l.amb.map((v, i) => v * (1 + ([.74, 1.15, 1.04][i] - 1) * l.low))); g.uniform3fv(U.haze, l.haze);
    { const q = Math.hypot(l.dir[0], l.dir[1]) || 1, D = mix([-.46, -.52, .72], [l.dir[0] / q, l.dir[1] / q, .42], l.glow), m = Math.hypot(...D), n = l.night * (1 - l.glow); g.uniform3fv(U.moonD, D.map((v) => v / m)); g.uniform3f(U.moonC, (.15 * n + .43 * l.glow), (.27 * n + .355 * l.glow), (.60 * n + .40 * l.glow)); } g.uniform1f(U.seaL, l.sea); g.uniform1f(U.mist, l.mist); g.uniform1f(U.time, this.time); g.uniform1f(U.pxkm, (2 * this.cam.d * FOV) / this.cv.height); g.uniform1f(U.dist, this.cam.d);
    for (const k of ['wide', 'fine']) { const m = this.mesh[k]; g.uniform1f(U.wideOnly, k === 'wide' ? 1 : 0); g.uniform1f(U.drop, 0); g.uniform2iv(U.cells, m.c); g.uniform4fv(U.box, k === 'wide' ? this.wbox : this.fbox); g.bindVertexArray(m.v); g.drawElements(g.TRIANGLES, m.n, g.UNSIGNED_INT, 0); }
    if (l.night > .3) { const V = this.use(this.P.lamp); g.enable(g.BLEND); g.blendFunc(g.SRC_ALPHA, g.ONE); g.uniform1f(V.size, clamp(900 / this.cam.d, .8, 1.8) * 2.1 * this.d); g.uniform1f(V.on, smooth(.3, .95, l.night)); g.bindVertexArray(this.town.v); g.drawArrays(g.POINTS, 0, this.town.n); g.disable(g.BLEND); }
    }
    // 用貼圖畫回畫面。不用 blitFramebuffer：同一格剛算過山影時，Chrome 會把 blit 的結果清成黑的
    g.bindFramebuffer(g.FRAMEBUFFER, null); g.viewport(0, 0, this.cv.width, this.cv.height); g.clearColor(0, 0, 0, 1); g.clear(g.COLOR_BUFFER_BIT); g.disable(g.DEPTH_TEST); g.disable(g.BLEND);
    g.useProgram(this.P.copy.p); g.activeTexture(g.TEXTURE3); g.bindTexture(g.TEXTURE_2D, this.lay.t); g.uniform1i(this.P.copy.u.t, 3);
    { const u = this.P.copy.u, d = this.d, W = this.want, Z = (this.zone ||= [...W]), k = this.still ? 1 : 1 - Math.exp(-this.dt * 5); W.forEach((v, i) => { Z[i] += (v - Z[i]) * k; }); g.uniform4f(u.zone, Z[0] * d, Z[1] * d, Z[2] * d, Z[3] * d); g.uniform2f(u.foot, Z[4] * d, Z[5] * d); g.uniform1f(u.dim, Z[6]); g.uniform1f(u.H, this.cv.height); }
    g.bindVertexArray(this.empty); g.drawArrays(g.TRIANGLES, 0, 3); g.bindTexture(g.TEXTURE_2D, null); g.activeTexture(g.TEXTURE0);
    g.disable(g.DEPTH_TEST); g.enable(g.BLEND); g.blendFunc(g.SRC_ALPHA, g.ONE_MINUS_SRC_ALPHA);
    this.lines(l); this.drawCars(l); g.bindVertexArray(null); this.labels?.(this, l);
  }
  lines(l) {
    const g = this.g, U = this.use(this.P.line), d = this.d, z = clamp(900 / this.cam.d, .85, 1.5);
    const draw = (R, w, a, { grow = 0, blur = 1, t = [0, 0, 0, 0] } = {}) => { g.uniform1f(U.w, w * d); g.uniform1f(U.grow, grow * d); g.uniform1f(U.soft, blur * d); g.uniform1f(U.alpha, a * this.seen); g.uniform4fv(U.tint, t); g.bindVertexArray(R.v); g.drawArrays(g.TRIANGLE_STRIP, 0, R.n); };
    this.seen = 1 - .86 * (this.zone || this.want)[6]; const INK = [.01, .05, .09, 1], a = this.route ? .5 : 1, Z = this.zone || this.want, fade = [Z[0] * d - 60 * d, Z[1] * d]; g.uniform2fv(U.fade, fade); this.fade = fade;
    for (const R of this.roads) { draw(R, 1.8 * z, .30 * a, { grow: 1.8, blur: 2.2, t: INK }); draw(R, 1.5 * z, (.66 - .30 * l.night) * a, { t: [1, .97, .90, 1] }); }
    const key = `${Math.floor(this.hour * 2)}|${this.day}|${this.date}`;
    if (!this.route && this.jam?.key !== key && this.pack) {   // 整個路網哪裡在塞：變粗、變色（順的不畫）
      const old = this.jam?.R || [];
      this.jam = { key, R: LANES.map((L, i) => { const p = [], c = []; for (let k = Math.min(L.a, L.b); k < Math.max(L.a, L.b); k += .6) { const v = this.v(linkAt(L, k)), e = LEVEL(100 / v); p.push(on(L.road, k)); c.push(e); } return this.ribbon(p, (j) => [...RGB[c[j]], c[j] ? 1 : 0], old[i], (j) => FAT[c[j]]); }) };
    }
    if (this.jam && !this.route) for (const R of this.jam.R) draw(R, 1.7 * z, .9);
    if (this.route) {
      g.uniform2f(U.fade, -2, -1); this.rev = this.still ? 1 : Math.min(1, this.rev + (this.dt || .016) / 2.1); const R = { v: this.rb.v, n: Math.max(4, Math.round((this.rb.n / 2) * ease(this.rev)) * 2) };
      draw(R, 3.4, .42, { grow: 5, blur: 6, t: INK }); draw(R, 3.4, .8, { grow: 1.2, t: INK }); draw(R, 3.4, 1);
    }
  }
  drawCars(l) {
    const g = this.g, z = clamp(900 / this.cam.d, .8, 1.9), d = this.d, MAX = 5000, D = (this.D ||= new Float32Array(MAX * 7)), px = (2 * this.cam.d * FOV) / this.H; let n = 0;
    for (const L of LANES) for (const k of L.cars) {   // 開得越快，尾巴越長
      if (n >= MAX) break;
      const a = on(L.road, k), b = on(L.road, k - L.s * (8 + 9 * (1 - l.night)) * z * px * clamp(this.v(linkAt(L, k)) / 110, .2, 1));
      D[n * 7] = a[0]; D[n * 7 + 1] = a[1]; D[n * 7 + 2] = a[2]; D[n * 7 + 3] = b[0]; D[n * 7 + 4] = b[1]; D[n * 7 + 5] = b[2]; D[n * 7 + 6] = L.dir === 'N' ? 1 : 0; n++;
    }
    const U = this.use(this.P.car); g.uniform2fv(U.fade, this.fade); g.bindVertexArray(this.carVao); g.bindBuffer(g.ARRAY_BUFFER, this.carBuf);
    g.uniform1f(U.night, l.night); g.uniform1f(U.side, (.35 + .95 * l.night) * z * d);   // 白天像光沿著線走；晚上看得出來回兩邊的車燈
    g.bufferData(g.ARRAY_BUFFER, D.subarray(0, n * 7), g.DYNAMIC_DRAW); const put = () => g.drawArraysInstanced(g.TRIANGLE_STRIP, 0, 4, n);
    g.uniform1f(U.halo, 0); g.uniform1f(U.w, (1.35 - .4 * l.night) * z * d); g.uniform1f(U.alpha, (this.route ? .45 : 1) * this.seen); put();
    if (l.night > .05) { g.blendFunc(g.SRC_ALPHA, g.ONE); g.uniform1f(U.halo, 1); g.uniform1f(U.w, 5.5 * z * d); g.uniform1f(U.alpha, (this.route ? .16 : .34) * l.night * this.seen); put(); g.blendFunc(g.SRC_ALPHA, g.ONE_MINUS_SRC_ALPHA); }
  }
}
