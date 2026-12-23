/* Visão do Olimpo: a cena em WebGL2. Céu com nebulosas, montanha holográfica, disco do mundo, ligações com energia a
   correr, partículas e brilho de cinema. Só desenha: o que mostra, as cores e a câmara vêm de olimpo.js. Sem WebGL2
   devolve null e olimpo.js desenha tudo em 2D. */
(function () {
  'use strict';
  const FITA = 18, // números por fita: A(3) B(3) cor(3) alfa | sobe largura modo fase | x0 x1 velocidade reserva
    ORBE = 15, // números por orbe: lugar(3) tamanho | cor(3) tipo | cor do acontecimento(3) calor | vida fase tempo jogado
    PASSOS = 22, // troços de cada fita
    ANEIS = 6,
    ONDAS = 8,
    BANDAS = 4;

  // ---------------------------------------------------------------- shaders
  const COMUM = `#version 300 es
precision highp float;
precision highp sampler2D;
uniform vec4 uRot;   // cos e sen do rumo, cos e sen da inclinação
uniform vec4 uLen;   // distância focal, distância da câmara, centro do palco
uniform vec4 uTela;  // largura, altura, píxeis por ponto, relógio em segundos
uniform vec3 uCam;
uniform float uPl;   // 0 em 3D, 1 em plano
uniform vec3 uPal[8];
const float TAU = 6.2831853;
const float VARRE = .55; // rotação do radar, em radianos por segundo
// Escritas por extenso para darem o mesmo em todas as placas: pow() com base negativa e smoothstep() com os limites
// trocados não têm resultado definido, e no Windows (Direct3D) podem sair manchas
float quad(float x) { return x * x; }
float passa(float a, float b, float x) { float t = clamp((x - a) / (b - a), 0., 1.); return t * t * (3. - 2. * t); }
float angulo(float y, float x) { return atan(y, abs(x) + abs(y) < 1e-6 ? 1e-6 : x); }
vec3 mundo(float a) { // a cor de cada direção do mundo, de oeste para leste
  float t = fract((a + 2.2) / TAU) * 8.;
  int i = int(t);
  return mix(uPal[i & 7], uPal[(i + 1) & 7], passa(0., 1., fract(t)));
}
vec3 altura(float h) { // a cor da encosta, do sopé ao cume
  vec3 c = mix(vec3(.10, .28, 1.), vec3(.04, .82, 1.), passa(0., .22, h));
  c = mix(c, vec3(.52, .30, 1.), passa(.22, .46, h));
  c = mix(c, vec3(1., .22, .62), passa(.46, .68, h));
  c = mix(c, vec3(1., .52, .18), passa(.68, .86, h));
  return mix(c, vec3(1., .90, .62), passa(.86, 1., h));
}
float sorte(uint n, uint k) {
  n = (n ^ 61u) ^ (n >> 16); n += k * 374761393u; n = (n ^ (n >> 13)) * 1274126177u; n ^= n >> 16;
  return float(n & 0xffffffu) / 16777215.;
}
`;
  const LENTE = `
vec4 lente(vec3 p, out float s) { // a mesma projeção de olimpo.js
  p -= uCam;
  float X = p.x * uRot.x - p.z * uRot.y, Z = p.x * uRot.y + p.z * uRot.x;
  float w = max(60., uLen.y - (p.y * uRot.w + Z * uRot.z));
  s = uLen.x / w;
  vec2 t = vec2(uLen.z + X * s, uLen.w - (p.y * uRot.z - Z * uRot.w) * s);
  return vec4((t.x / uTela.x * 2. - 1.) * w, (1. - t.y / uTela.y * 2.) * w, clamp((w - uLen.y) / 900., -1., 1.) * w, w);
}
`;
  const RUIDO = `
uniform sampler2D uRuido;
float n2(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return textureLod(uRuido, (i + f + .5) / 256., 0.).r; }
float n3(vec3 p) {
  vec3 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
  vec2 r = textureLod(uRuido, (i.xy + vec2(37., 239.) * i.z + f.xy + .5) / 256., 0.).yx;
  return mix(r.x, r.y, f.z);
}
`;
  const TELA_CHEIA = `out vec2 vP;
void main() { vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); vP = p; gl_Position = vec4(p * 2. - 1., 0., 1.); }`;

  const CEU = `${RUIDO}
in vec2 vP; out vec4 o;
float nuvem(vec3 p) { float a = .5, s = 0.; for (int i = 0; i < 5; i++) { s += a * n3(p); p = p * 2.03 + vec3(11.7, 3.1, 7.9); a *= .5; } return s; }
void main() {
  vec2 v = vec2(vP.x * uTela.x - uLen.z, uLen.w - (1. - vP.y) * uTela.y) / 640.;
  vec3 d = normalize(vec3(uRot.x, 0., -uRot.y) * v.x + vec3(-uRot.y * uRot.w, uRot.z, -uRot.x * uRot.w) * v.y - vec3(uRot.y * uRot.z, uRot.w, uRot.x * uRot.z));
  float t = uTela.w * .014;
  vec3 q = d * 1.9 + vec3(0., t, 0.);
  float w = nuvem(q + nuvem(q * 1.4 - t) * 1.7);
  float a = passa(.36, .80, w), b = passa(.40, .82, nuvem(q * 1.15 + vec3(5.2, 1.3 - t, 8.1) + w)), c = passa(.50, .88, nuvem(q * .95 + vec3(-3.7, 9.2, 2.4) + w * 1.5));
  vec3 cor = vec3(.010, .010, .030) + a * a * vec3(.01, .20, .34) + b * b * vec3(.32, .04, .46) + c * c * vec3(.50, .10, .14);
  cor *= 1.15 + .95 * passa(-.55, .5, d.y);
  o = vec4(cor, 1.);
}`;

  const FUNDO = `uniform sampler2D uTex; in vec2 vP; out vec4 o; void main() { o = vec4(textureLod(uTex, vP, 0.).rgb, 1.); }`;

  const ESTRELAS_V = `
out vec3 vC;
void main() {
  uint i = uint(gl_VertexID);
  float u = sorte(i, 1u) * 2. - 1., a = sorte(i, 2u) * TAU, r = sqrt(max(0., 1. - u * u));
  vec3 d = vec3(cos(a) * r, u, sin(a) * r);
  float X = d.x * uRot.x - d.z * uRot.y, Z = d.x * uRot.y + d.z * uRot.x, f = -(d.y * uRot.w + Z * uRot.z);
  vec2 t = vec2(uLen.z + 640. * X / f, uLen.w - 640. * (d.y * uRot.z - Z * uRot.w) / f);
  gl_Position = f < .12 ? vec4(2., 2., 2., 1.) : vec4(t.x / uTela.x * 2. - 1., 1. - t.y / uTela.y * 2., 0., 1.);
  float b = sorte(i, 3u);
  gl_PointSize = (1.1 + 2.4 * b * b * b) * uTela.z;
  float k = sorte(i, 4u);
  vec3 c = k < .3 ? vec3(.62, .80, 1.) : k < .5 ? vec3(1., .74, .62) : k < .62 ? vec3(1., .62, .95) : vec3(1.);
  vC = c * (.22 + .9 * b * b) * (.72 + .28 * sin(uTela.w * (.6 + 2.6 * sorte(i, 5u)) + a * 9.));
}`;
  const ESTRELAS_F = `in vec3 vC; out vec4 o; void main() { float d = length(gl_PointCoord - .5) * 2.; o = vec4(vC * exp(-d * d * 3.), 0.); }`;

  const CHAO = `${RUIDO}
uniform float uAneis[${ANEIS}];
uniform vec4 uOndas[${ONDAS}];  // x, z, início, força
uniform vec3 uOndaCor[${ONDAS}];
uniform float uSimples;
in vec2 vP; out vec4 o;
float traco(float d, float w) { return exp(-d * d / (w * w)); }
float nevoa(vec2 p) { return n2(p) * .55 + n2(p * 2.1 + 7.3) * .28 + n2(p * 4.3 + 1.9) * .17; }
vec2 gira(vec2 p, float a) { float c = cos(a), s = sin(a); return vec2(p.x * c - p.y * s, p.x * s + p.y * c); }
void main() {
  // raio da câmara por este píxel até ao plano y = 0
  vec2 v0 = vec2(vP.x * uTela.x - uLen.z, uLen.w - (1. - vP.y) * uTela.y) / uLen.x;
  vec3 para = vec3(uRot.y * uRot.z, uRot.w, uRot.x * uRot.z), dir = vec3(uRot.x, 0., -uRot.y) * v0.x + vec3(-uRot.y * uRot.w, uRot.z, -uRot.x * uRot.w) * v0.y - para;
  vec3 olho = uCam + para * uLen.y;
  float dist = -olho.y / dir.y;
  vec2 q0 = olho.xz + dir.xz * dist;
  float r = length(q0), a = angulo(q0.y, q0.x), T = uTela.w, fw = clamp(length(vec2(dFdx(r), dFdy(r))), .4, 14.);
  o = vec4(0.);
  if (dist < 0. || r > 758.) return;
  vec3 m = mundo(a), cor = vec3(0.);
  // poeira de galáxia: roda mais depressa junto ao centro (duas fases cruzadas, para nunca se enrolar)
  float faixa = passa(170., 260., r) * passa(690., 470., r), n;
  if (uSimples < .5) {
    float f1 = fract(T / 18.), f2 = fract(T / 18. + .5), w = abs(f1 * 2. - 1.), v = 1.5 * pow(220. / max(r, 140.), 1.3);
    n = .5 + (mix(nevoa(gira(q0, -v * f1) / 74.), nevoa(gira(q0, -v * f2) / 74. + 31.), w) - .5) * 1.35;
  } else n = n2(gira(q0, -T * .04) / 58.) * .7 + n2(gira(q0, -T * .05) / 21.) * .3;
  cor += m * quad(passa(.40, .90, n)) * faixa * .34;
  cor += m * faixa * .012;
  // anéis do tempo: quentes junto ao centro, frios ao longe
  for (int i = 0; i < ${ANEIS}; i++) {
    float R = uAneis[i], d = r - R, k = float(i) / ${(ANEIS - 1).toFixed(1)};
    vec3 c = i == 0 ? vec3(1., .74, .30) : mix(vec3(1., .42, .55), vec3(.30, .58, 1.), k);
    c *= min(1., 1.6 / fw); // um traço mais largo não brilha mais
    cor += c * (traco(d, fw * .9) * (i == 0 ? 1.0 : .50) + traco(d, 6.) * .035);
    // marcas a rodar, cada anel com a sua cadência
    float N = 36. + 18. * float(i), sent = (i & 1) == 0 ? 1. : -1., q = fract(a / TAU * N + sent * T * (.9 - .1 * float(i)));
    float marca = passa(.10, .05, abs(q - .5)) * passa(3.5, 5., d) * passa(12., 10.5, d);
    float arco = passa(.0, .02, fract(a / TAU * 3. - sent * T * .045 + k)) * step(fract(a / TAU * 3. - sent * T * .045 + k), .42);
    cor += c * marca * (.25 + .75 * arco) * .8;
  }
  // raios ténues e escala de fora
  float raioK = abs(fract(a / TAU * 24.) - .5) * TAU / 24. * r;
  cor += m * traco(TAU / 48. * r - raioK, fw * 1.1) * .10 * faixa;
  float R = uAneis[${ANEIS - 1}] + 34., e = fract(a / TAU * 144. - T * .5);
  cor += vec3(.62, .45, 1.) * passa(.14, .08, abs(e - .5)) * passa(R - 5., R - 4., r) * passa(R + 5., R + 4., r) * .55;
  // radar
  float at = fract((T * VARRE - a) / TAU);
  float raia = pow(1. - at, 11.) * .20 + traco(min(at, 1. - at) * TAU * r, fw * 1.3 + .6) * .55;
  cor += mix(vec3(.15, .95, 1.), m, .45) * raia * passa(182., 230., r) * passa(uAneis[${ANEIS - 1}] + 6., uAneis[${ANEIS - 1}] - 60., r);
  // ondas de choque
  for (int i = 0; i < ${ONDAS}; i++) {
    float dt = T - uOndas[i].z;
    if (uOndas[i].w <= 0. || dt < 0. || dt > 3.4) continue;
    float d = length(q0 - uOndas[i].xy) - dt * 250.;
    cor += uOndaCor[i] * uOndas[i].w * (traco(d, 5.) * 1.1 + traco(d + 26., 26.) * .30) * exp(-dt * 1.5);
  }
  o = vec4(cor * passa(758., 700., r), 0.);
}`;

  const SERRA_V = `${LENTE}
layout(location = 0) in vec4 aP; // lugar e ângulo (0 a 1)
out vec3 vW; out float vH, vA;
void main() { vH = aP.y; vA = aP.w; vW = vec3(aP.x, aP.y * (1. - uPl * .999), aP.z); float s; gl_Position = lente(vW, s); }`;
  const SERRA = `${RUIDO}
uniform vec4 uBandas[${BANDAS}]; // início, cor
uniform float uAlt, uFoco;
in vec3 vW; in float vH, vA; out vec4 o;
float risco(float x, float g) { return 1. - passa(g * .35, g * 1.45, abs(fract(x - .5) - .5) / max(fwidth(x), 1e-4)); }
void main() {
  float h = clamp(vH / uAlt, 0., 1.), T = uTela.w;
  vec3 c = altura(h), N = cross(dFdx(vW), dFdy(vW)), V = vec3(uRot.y * uRot.z, uRot.w, uRot.x * uRot.z);
  float rim = pow(clamp(1. - abs(dot(N, V)) / max(length(N), 1e-6), 0., 1.), 2.4);
  float fino = risco(vH / 9.6, 1.), forte = risco(vH / 38.4, 1.7), mer = risco(vA * 48., .9);
  // energia a subir pelas veias
  float id = floor(vA * 32.), k = sorte(uint(id), 7u), p = fract(h * 1.15 - T * (.09 + .13 * k) + k * 9.);
  float lv = fract(vA * 32.) - .5, veia = (exp(-quad(lv * 26.)) + exp(-quad(lv * 7.)) * .14) * exp(-(1. - p) * 8.) * step(.35, sorte(uint(id), 3u));
  // plano de leitura que sobe sem parar, e as bandas que cada fotografia das odds acende
  float y0 = mod(T * 44., uAlt * 1.5) - 20., banda = exp(-quad((vH - y0) / 5.)) + .30 * exp(-max(y0 - vH, 0.) / 26.) * step(vH, y0);
  float malha = n2(vec2(vA * 256., vH * .22 - T * 1.3));
  vec3 cor = c * (fino * .34 + forte * .62 + mer * .07 + rim * .26 + .018 + banda * (.16 + malha * .30) + malha * rim * .16);
  cor += mix(c, vec3(1.), .45) * veia * 1.0;
  for (int i = 0; i < ${BANDAS}; i++) {
    float dt = T - uBandas[i].x;
    if (dt < 0. || dt > 2.4) continue;
    float y = dt / 1.9 * (uAlt + 50.) - 20.;
    cor += uBandas[i].yzw * (exp(-quad((vH - y) / 5.)) * .8 + (fino * .9 + malha * .22) * exp(-quad((vH - y + 24.) / 30.)));
  }
  float sopro = .93 + .07 * sin(T * 7. + vH * .5), corpo = passa(0., 30., vH);
  o = vec4(cor * sopro * uFoco * mix(corpo, 1., uPl), .90 * corpo * (1. - uPl));
}`;

  const FITA_V = `${LENTE}
layout(location = 0) in vec3 aA; layout(location = 1) in vec3 aB; layout(location = 2) in vec4 aC; layout(location = 3) in vec4 aF; layout(location = 4) in vec4 aG;
out vec4 vC; out vec4 vU; flat out vec4 vF, vG;
vec3 curva(float u) {
  float v = 1. - u; vec3 m = (aA + aB) * .5;
  if (aF.x >= 0.) { m.xz *= 1.12; m.y += aF.x * (1. - uPl); }
  return v * v * aA + 2. * u * v * m + u * u * aB;
}
void main() {
  float q = float(gl_VertexID >> 1) / ${PASSOS.toFixed(1)}, lado = float(gl_VertexID & 1) * 2. - 1., s, s2;
  bool cometa = aF.z > .5 && aF.z < 1.5;
  float u = cometa ? mix(max(0., aG.x - aG.y), aG.x, q) : q, e = .012;
  vec4 a = lente(curva(u), s), b = lente(curva(min(1., u + e)), s2), c = lente(curva(max(0., u - e)), s2);
  vec2 d = (b.xy / b.w - c.xy / c.w) * uTela.xy, n = normalize(vec2(-d.y, d.x) + 1e-5);
  float larg = aF.y * clamp(s, .55, 2.6) * (cometa ? mix(.12, 1., q * q) : 1.) + 1.;
  a.xy += n * lado * larg * 2. / uTela.xy * a.w;
  gl_Position = a; vC = aC; vU = vec4(u, lado, q, larg * uTela.z); vF = aF; vG = aG;
}`;
  const FITA_F = `
uniform sampler2D uRuido; uniform float uFraco;
in vec4 vC; in vec4 vU; flat in vec4 vF, vG; out vec4 o;
void main() {
  float T = uTela.w, i, redondo = 1.; vec3 c = vC.rgb;
  if (vF.z < .5) { // ligação: fio ténue com energia a correr
    float p = fract(vU.x * vG.x - T * vG.z + vF.w), en = exp(-(1. - p) * 8.5);
    i = .22 + en * 1.5; c = mix(c, vec3(1.), en * .40);
  } else if (vF.z < 1.5) { // cometa
    float q = vU.z, k = max(0., (q - .84) / .16); i = q * q * 1.7 + passa(.74, .92, q) * 2.6; c = mix(c, vec3(1.), passa(.60, .92, q) * .85);
    redondo = max(1. - k * k, 1e-3); i *= passa(0., .3, redondo); // cabeça redonda
  } else { // coluna de luz de um jogo em curso
    float r = textureLod(uRuido, vec2(vU.x * .30 - T * .16, vF.w), 0.).r; i = pow(max(0., 1. - vU.x), 1.6) * (.45 + 1.1 * r);
  }
  float px = vU.y * vU.w, borda = vF.z < .5 ? exp(-px * px * 1.6) * 1.15 + exp(-vU.y * vU.y * 5.) * .16 : exp(-vU.y * vU.y / redondo * 3.6);
  o = vec4(c * i * borda * vC.a * uFraco, 0.);
}`;

  const ORBE_V = `${LENTE}
layout(location = 0) in vec4 aP; layout(location = 1) in vec4 aC; layout(location = 2) in vec4 aH; layout(location = 3) in vec3 aX;
out vec3 vC, vH; flat out vec4 vX; flat out vec2 vY; // tipo, calor, vida, fase | tempo jogado, um píxel
void main() {
  float s; gl_Position = lente(aP.xyz, s);
  float q = fract((uTela.w * VARRE - angulo(aP.z, aP.x)) / TAU), ping = aC.w < 1.5 ? exp(-q * 15.) : 0.;
  gl_PointSize = clamp(aP.w * clamp(s, .5, 2.6) * (1. + aH.w * (aC.w > 3.5 ? .25 : .5) + ping * .35) * uTela.z, 1., 1000.);
  vC = aC.rgb; vH = aH.rgb; vX = vec4(aC.w, aH.w, aX.x * (1. + ping * 1.1), aX.y); vY = vec2(aX.z, 2. / gl_PointSize);
}`;
  const ORBE_F = `
uniform float uFraco;
in vec3 vC, vH; flat in vec4 vX; flat in vec2 vY; out vec4 o;
float aro(float d, float r, float g) { return 1. - passa(g - .5, g + .5, abs(d - r) / vY.y); } // traço de 2g píxeis
void main() {
  vec2 p = gl_PointCoord * 2. - 1.; float d = length(p), T = uTela.w; if (d > 1.) discard;
  vec3 c = vec3(0.); float fim = 1. - passa(.72, 1., d);
  if (vX.x < 1.5) { // jogo por começar ou em curso: estrela com a cor da sua zona
    float tr = .86 + .14 * sin(T * (1.6 + 2. * vX.w) + vX.w * 40.);
    float cruz = exp(-abs(p.x) * 34.) * exp(-abs(p.y) * 5.) + exp(-abs(p.y) * 34.) * exp(-abs(p.x) * 5.);
    c = vC * (exp(-d * d * 15.) * .70 + exp(-d * 6.0) * .22 + cruz * .55) * tr + mix(vC, vec3(1.), .78) * exp(-d * d * 120.) * 2.4;
    if (vX.x > .5) { // em curso: o arco verde é o tempo jogado
      float t = fract(angulo(p.x, -p.y) / TAU);
      c += vec3(.20, 1., .58) * (aro(d, .42, .9) * (t < vY.x ? 1.5 : .28) + exp(-quad((d - .42) * 9.)) * .16);
    }
  } else if (vX.x < 2.5) { c = vC * (aro(d, .42, .6) * .62 + exp(-d * d * 9.) * .10); } // à espera de resultado
  else if (vX.x < 3.5) { c = vC * (aro(d, .44, .6) * .55 + exp(-d * d * 26.) * 1.1 + exp(-d * d * 8.) * .12); } // com resultado
  else if (vX.x < 4.5) { // país: um planeta com três arcos a rodar
    float g = fract(angulo(p.y, p.x) / TAU * 3. + T * (vX.w > .5 ? .30 : -.30) + vX.w);
    c = vC * (aro(d, .29, .85) * 1.25 + aro(d, .46, .5) * step(g, .56) * .75 + exp(-d * d * 9.) * .16);
  }
  else if (vX.x < 5.5) { c = vC * (exp(-d * d * 9.) * .42 + exp(-d * 6.) * .16) * (.88 + .12 * sin(T * 2.1 + vX.w * 20.)); } // máquina
  else { // cume
    float a = angulo(p.y, p.x), r1 = pow(max(0., .5 + .5 * cos(a * 4. + T * .22)), 26.), r2 = pow(max(0., .5 + .5 * cos(a * 6. - T * .31)), 34.), b = .9 + .1 * sin(T * 1.7);
    float anam = exp(-abs(p.y) * 70.) * exp(-abs(p.x) * 2.2);
    c = vec3(1., .78, .42) * (exp(-d * 7.5) * .75 + r1 * exp(-d * 5.2) * .75) * b + vec3(.45, .72, 1.) * (r2 * exp(-d * 6.) * .45 + anam * .55) + vec3(1., .96, .88) * exp(-d * d * 300.) * 4.;
  }
  c += (vH * (exp(-d * 5.8) * .8 + exp(-quad((d - .66) * 13.)) * .32) + exp(-d * d * 80.) * .6) * vX.y * (vX.x > 5.5 ? .16 : vX.x > 3.5 ? .5 : 1.);
  o = vec4(c * vX.z * fim * uFraco, 0.);
}`;

  // As máquinas: desenhos com contorno calculado a cada píxel, por isso nítidos em qualquer tamanho. Usam os mesmos números
  // dos orbes: lugar(3) – | cor(3) desenho | rotação – – – | vida volta marcas. Desenho: 0 fonte, 1 robô, 2 cérebro,
  // 3 cume, 4 onda de um acontecimento (rotação = idade, volta = força). Marcas: 1 a trabalhar, 2 com falha.
  const ICONE_V = `${LENTE}
layout(location = 0) in vec4 aP; layout(location = 1) in vec4 aC; layout(location = 2) in vec4 aH; layout(location = 3) in vec3 aX;
uniform float uMaior;
flat out vec4 vC, vD, vR[3]; flat out vec2 vS; // cor e vida | desenho, rotação, volta, marcas | eixos dos aros | meio lado, píxeis por unidade
void main() {
  float s, t = aC.w, K = uTela.z, R; gl_Position = lente(aP.xyz, s);
  vC = vec4(aC.rgb, aX.x); vD = vec4(t, aH.x, aX.y, aX.z);
  vR[0] = vR[1] = vR[2] = vec4(0.);
  if (t < 2.5) { s = clamp(s, .74, 1.7); R = t < .5 ? 9. * s + 3. : t < 1.5 ? 9.5 * s + 10. : 16.3 * s + 12.; }
  else if (t < 3.5) {
    R = 54. * s + 4.;
    for (int i = 0; i < 3; i++) { // três aros a rodar à volta do cume, como uma esfera armilar
      float k = float(i), r = i == 0 ? 31. : i == 1 ? 41. : 52., w = uTela.w * (i == 0 ? .55 : i == 1 ? -.42 : .31) + k * 2., g = .5 + .62 * k + .22 * sin(uTela.w * .37 + k * 2.1);
      vec3 a = vec3(cos(w), 0., sin(w)) * r, b = vec3(-sin(w) * cos(g), sin(g) * (1. - uPl), cos(w) * cos(g)) * r;
      float za = a.x * uRot.y + a.z * uRot.x, zb = b.x * uRot.y + b.z * uRot.x;
      vR[i] = vec4(a.x * uRot.x - a.z * uRot.y, za * uRot.w - a.y * uRot.z, b.x * uRot.x - b.z * uRot.y, zb * uRot.w - b.y * uRot.z) * s * K;
    }
  } else { s = clamp(s, .6, 1.8); R = (5. + aH.x * (15. + aX.y * 20.)) * s + 3.; }
  gl_PointSize = min(2. * R * K, uMaior);
  vS = vec2(gl_PointSize * .5, s * K);
}`;
  const ICONE_F = `
flat in vec4 vC, vD, vR[3]; flat in vec2 vS; out vec4 o;
void poe(vec3 c, float a) { o = vec4(c * a + o.rgb * (1. - a), a + o.a * (1. - a)); }
float traco(float d, float w) { return clamp(w * .5 + .5 - abs(d), 0., 1.); } // w píxeis de largura
float cheio(float d) { return clamp(.5 - d, 0., 1.); }
mat2 gira(float a) { float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }
void main() {
  vec2 p = (gl_PointCoord - .5) * 2. * vS.x; // em píxeis do ecrã
  float E = vS.y, K = uTela.z, T = uTela.w, d = length(p), t = vD.x, fora = 0.;
  vec3 c = vC.rgb, claro = mix(c, vec3(1.), .45), noite = vec3(.03, .03, .11);
  bool lida = mod(vD.w, 2.) > .5, falha = vD.w > 1.5;
  o = vec4(0.);
  if (t < .5) { // fonte: hexágono a rodar
    vec2 h = abs(gira(vD.y + .5236) * p); float x = max(h.x * .8660254 + h.y * .5, h.y) - 9. * E * .8660254;
    poe(noite, cheio(x) * .82); poe(c, traco(x, 1.7 * K));
  } else if (t < 1.5) { // robô: o núcleo roda, depressa se estiver a trabalhar
    float r = 9.5 * E; vec2 h = abs(gira(T * (lida ? 3. : .5)) * p);
    poe(noite, cheio(d - r) * .82); poe(c, traco(d - r, 1.5 * K) * .85); poe(claro, cheio((h.x + h.y - r * .46) * .7071)); fora = r;
  } else if (t < 2.5) { // cérebro: um átomo
    float r = 6.5 * E; vec2 ab = vec2(2.15, .82) * r; claro = mix(c, vec3(1.), .25);
    for (int k = 0; k < 3; k++) {
      float w = float(k) * 1.0471976 + vD.y * .6, u = T * (1.6 + float(k) * .45) + float(k) * 2.1; vec2 q = gira(w) * p;
      float k0 = length(q / ab), k1 = length(q / (ab * ab));
      poe(claro, traco(k0 * (k0 - 1.) / max(k1, 1e-5), 1.25 * K) * .82);
      poe(vec3(1.), cheio(length(q - ab * vec2(cos(u), sin(u))) - 1.7 * E));
    }
    poe(mix(c, vec3(1.), .75), cheio(d - r * .44)); fora = r * 2.5;
  } else if (t < 3.5) {
    for (int i = 0; i < 3; i++) {
      vec2 A = vR[i].xy, B = vR[i].zw; float det = A.x * B.y - A.y * B.x, m = .03 * length(A) * length(B);
      if (abs(det) < m) det = det < 0. ? -m : m;
      vec2 gc = vec2(B.y, -B.x) / det, gs = vec2(-A.y, A.x) / det; float x = dot(p, gc), y = dot(p, gs), f = max(length(vec2(x, y)), 1e-4);
      float dist = (f - 1.) * f / max(length(x * gc + y * gs), 1e-6), de = T * (1.1 + .3 * float(i)) * (i == 1 ? -1. : 1.), u = mod(angulo(y, x) - de, TAU), fim = de + 5.35;
      vec3 a = i == 0 ? vec3(.33, .86, 1.) : i == 1 ? vec3(1., .36, .67) : vec3(1., .80, .33);
      poe(a, max(traco(dist, 1.6 * K), .10 * exp(-dist * dist / (14. * K * K))) * step(u, 5.35));
      poe(vec3(1.), cheio(length(p - A * cos(fim) - B * sin(fim)) - 2.2 * K));
    }
  } else { // onda
    float r = (5. + vD.y * (15. + vD.z * 20.)) * E; poe(c, traco(d - r, (1.7 * (1. - vD.y) + .5) * K) * pow(1. - vD.y, 1.6));
  }
  if (fora > 0.) {
    float a = angulo(p.x, -p.y) / TAU, r = fora + 3.5 * K; a = fract(a);
    if (vD.z >= 0.) poe(falha ? vec3(1., .33, .38) : vec3(1., .84, .47), traco(d - r, 2. * K) * clamp((vD.z - a) * TAU * r + .5, 0., 1.)); // até ao próximo ciclo
    if (lida) poe(vec3(.25, .94, .63), traco(d - r - 4. * K, 1.8 * K) * step(fract(angulo(p.y, p.x) / TAU * 3. - T * 1.146), .525));
  }
  o *= vC.a;
  o.rgb = -log(1. - min(o.rgb, .955)) * .8; // o contrário do tom do filme, para a cor sair como foi pedida
}`;

  const POEIRA_V = `${LENTE}
uniform float uAlt;
out vec4 vC;
void main() {
  uint i = uint(gl_VertexID);
  float a1 = sorte(i, 1u), a2 = sorte(i, 2u), a3 = sorte(i, 3u), a4 = sorte(i, 4u), a5 = sorte(i, 5u), a6 = sorte(i, 6u), T = uTela.w, f, g, r, y, al, tam;
  vec3 c;
  if (a1 < .60) { // disco: vem de fora para dentro em espiral, como os jogos
    f = fract(a2 - T * (.005 + .007 * a3)); r = mix(204., 610., f); g = a4 * TAU + T * .045 + 5.2 * pow(1. - f, 1.7);
    y = (a5 - .5) * mix(8., 38., f); c = mundo(g); al = passa(0., .07, f) * passa(1., .84, f) * (.16 + .84 * a6 * a6 * a6); tam = 2.2 + 3.6 * a6 * a6;
  } else if (a1 < .84) { // faíscas que sobem a encosta
    f = fract(a2 + T * (.03 + .05 * a3)); y = f * (uAlt + 4.); r = 180. * pow(1. - min(y, uAlt - 1.) / uAlt, 1.24) * 1.06 + 6. + 14. * a5 * (1. - f); g = a4 * TAU + f * 2.4 + T * .10;
    c = altura(f); al = passa(0., .1, f) * (.25 + .75 * a6); tam = 2.4 + 2.6 * a6;
  } else if (a1 < .90) { // jorro do cume, em hélice
    f = fract(a2 + T * (.05 + .07 * a3)); y = uAlt + 10. + f * 260.; r = 3. + 70. * pow(f, 1.5) * (.35 + .65 * a5); g = floor(a4 * 3.) / 3. * TAU + T * .9 + f * 7. + (a5 - .5) * .7;
    c = mix(vec3(1., .72, .34), mix(vec3(1., .30, .72), vec3(.36, .60, 1.), f), passa(.0, .5, f)); al = pow(1. - f, 1.8) * .75; tam = 2.4 + 2.6 * a6;
  } else { // remoinho por baixo do mundo: os jogos que acabaram
    f = fract(a2 + T * .045); y = -16. - f * 165.; r = mix(196., 20., pow(f, .7)); g = a4 * TAU + f * 8. + T * .28;
    c = vec3(.25, 1., .66); al = sin(f * 3.1416) * .55; tam = 2.6;
  }
  float s; gl_Position = lente(vec3(cos(g) * r, y * (1. - uPl), sin(g) * r), s);
  gl_PointSize = clamp(tam * clamp(s, .5, 3.) * uTela.z, 1., 40.);
  vC = vec4(c, al * (a1 > .84 ? 1. - uPl : 1.));
}`;
  const POEIRA_F = `in vec4 vC; out vec4 o; void main() { float d = length(gl_PointCoord - .5) * 2.; o = vec4(mix(vC.rgb, vec3(1.), exp(-d * d * 14.) * .6) * exp(-d * d * 3.6) * vC.a, 0.); }`;

  const LIMPA = `vec3 limpa(vec3 c) { return any(isnan(c)) || any(isinf(c)) ? vec3(0.) : clamp(c, 0., 40.); }
`; // um píxel sem número espalhava-se pelo brilho todo
  const DESCE = `${LIMPA}uniform sampler2D uTex; uniform vec2 uPx; uniform float uCorte; in vec2 vP; out vec4 o;
void main() {
  vec3 c = limpa(textureLod(uTex, vP, 0.).rgb) * 4.;
  c += limpa(textureLod(uTex, vP + uPx, 0.).rgb) + limpa(textureLod(uTex, vP - uPx, 0.).rgb) + limpa(textureLod(uTex, vP + vec2(uPx.x, -uPx.y), 0.).rgb) + limpa(textureLod(uTex, vP + vec2(-uPx.x, uPx.y), 0.).rgb);
  o = vec4(max(c / 8. - uCorte, 0.), 1.);
}`;
  const SOBE = `uniform sampler2D uTex; uniform vec2 uPx; in vec2 vP; out vec4 o;
void main() {
  vec2 a = vec2(uPx.x, 0.), b = vec2(0., uPx.y);
  vec3 c = textureLod(uTex, vP + a * 2., 0.).rgb + textureLod(uTex, vP - a * 2., 0.).rgb + textureLod(uTex, vP + b * 2., 0.).rgb + textureLod(uTex, vP - b * 2., 0.).rgb;
  c += 2. * (textureLod(uTex, vP + a + b, 0.).rgb + textureLod(uTex, vP + a - b, 0.).rgb + textureLod(uTex, vP - a + b, 0.).rgb + textureLod(uTex, vP - a - b, 0.).rgb);
  o = vec4(c / 12., 1.);
}`;
  const FILME = `${LIMPA}uniform sampler2D uCena, uBrilho; uniform float uForca, uNitidez; in vec2 vP; out vec4 o;
vec3 tom(vec3 c) { return 1. - exp(-c * 1.25); }
void main() {
  vec2 px = 1. / vec2(textureSize(uCena, 0)), c = vP - .5; float r2 = dot(c, c);
  vec3 m = limpa(textureLod(uCena, vP, 0.).rgb), b = textureLod(uBrilho, vP, 0.).rgb * uForca;
  vec3 cor = tom(m + b);
  if (uNitidez > 0.) { // realça as arestas finas
    vec3 v = tom(limpa(textureLod(uCena, vP + vec2(px.x, 0.), 0.).rgb) + b) + tom(limpa(textureLod(uCena, vP - vec2(px.x, 0.), 0.).rgb) + b)
           + tom(limpa(textureLod(uCena, vP + vec2(0., px.y), 0.).rgb) + b) + tom(limpa(textureLod(uCena, vP - vec2(0., px.y), 0.).rgb) + b);
    cor = clamp(cor + (cor - v * .25) * uNitidez, 0., 1.);
  }
  cor = mix(vec3(dot(cor, vec3(.30, .55, .15))), cor, 1.18); // cor mais viva
  cor *= 1. - r2 * .80;
  float g = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
  o = vec4(cor + (g - .5) * .008, 1.); // um grão mínimo, para o céu não fazer degraus
}`;

  // ---------------------------------------------------------------- arranque
  function cria(tela, o) {
    const gl = tela.getContext('webgl2', {alpha: false, antialias: false, depth: false, stencil: false});
    if (!gl) return null;
    let perdida = false;
    tela.addEventListener('webglcontextlost', e => {
      e.preventDefault();
      perdida = true;
    });
    const flutua = gl.getExtension('EXT_color_buffer_float'),
      meio = gl.getExtension('EXT_color_buffer_half_float'),
      paralelo = gl.getExtension('KHR_parallel_shader_compile');

    function junta(vs, fs) {
      const p = gl.createProgram();
      [
        [gl.VERTEX_SHADER, vs],
        [gl.FRAGMENT_SHADER, fs]
      ].forEach(x => {
        const s = gl.createShader(x[0]);
        gl.shaderSource(s, COMUM + x[1]);
        gl.compileShader(s);
        gl.attachShader(p, s);
      });
      gl.linkProgram(p);
      return {p: p, u: {}};
    }
    // Pedem-se todos de uma vez, para o aparelho os poder compilar em paralelo; pronta() vai vendo se já acabaram
    const P = {
      ceu: junta(TELA_CHEIA, CEU),
      fundo: junta(TELA_CHEIA, FUNDO),
      estrelas: junta(ESTRELAS_V, ESTRELAS_F),
      chao: junta(TELA_CHEIA, CHAO),
      serra: junta(SERRA_V, SERRA),
      fitas: junta(FITA_V, FITA_F),
      orbes: junta(ORBE_V, ORBE_F),
      icones: junta(ICONE_V, ICONE_F),
      poeira: junta(POEIRA_V, POEIRA_F),
      desce: junta(TELA_CHEIA, DESCE),
      sobe: junta(TELA_CHEIA, SOBE),
      filme: junta(TELA_CHEIA, FILME)
    };
    const porAcabar = Object.keys(P);
    let feita = false;
    function acaba(k) {
      const p = P[k].p;
      if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
        const erro =
          gl
            .getAttachedShaders(p)
            .map(s => gl.getShaderInfoLog(s))
            .join('') + gl.getProgramInfoLog(p);
        if (!gl.isContextLost()) console.warn('Visão do Olimpo: cena em 2D (' + k + ': ' + erro.slice(0, 300) + ')');
        perdida = true;
        return;
      }
      for (let i = 0, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i < n; i++) {
        const nome = gl.getActiveUniform(p, i).name.replace('[0]', '');
        P[k].u[nome] = gl.getUniformLocation(p, nome);
      }
    }
    function pronta() {
      if (feita || perdida) return feita;
      if (paralelo && porAcabar.some(k => !gl.getProgramParameter(P[k].p, paralelo.COMPLETION_STATUS_KHR))) return false;
      // sem essa extensão, um por imagem: a página não pára à espera de todos
      do acaba(porAcabar.shift());
      while (paralelo && porAcabar.length && !perdida);
      feita = !porAcabar.length && !perdida;
      return feita;
    }

    // ruído: o canal G é o R deslocado, para fazer ruído em 3D com uma só leitura
    const R = new Uint8Array(65536),
      px = new Uint8Array(65536 * 2);
    for (let i = 0, h = 2463534242; i < 65536; i++) {
      h ^= h << 13;
      h ^= h >>> 17;
      h ^= h << 5;
      R[i] = h & 255;
    }
    for (let y = 0; y < 256; y++)
      for (let x = 0; x < 256; x++) {
        px[(y * 256 + x) * 2] = R[y * 256 + x];
        px[(y * 256 + x) * 2 + 1] = R[((y - 239) & 255) * 256 + ((x - 37) & 255)];
      }
    const textura = (w, h, dentro, fora, tipo, dados, filtro, volta) => {
      const t = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texImage2D(gl.TEXTURE_2D, 0, dentro, w, h, 0, fora, tipo, dados);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filtro);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filtro);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, volta);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, volta);
      return t;
    };
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    const ruido = textura(256, 256, gl.RG8, gl.RG, gl.UNSIGNED_BYTE, px, gl.LINEAR, gl.REPEAT);

    // montanha: grelha de alturas e ângulos com o mesmo relevo do desenho 2D
    const NA = 128,
      NY = 56,
      malha = new Float32Array((NA + 1) * (NY + 1) * 4),
      indices = new Uint16Array(NA * NY * 6);
    for (let i = 0, n = 0; i <= NY; i++)
      for (let k = 0; k <= NA; k++) {
        const y = Math.pow(i / NY, 0.92) * (o.alt - 1),
          a = (k / NA) * Math.PI * 2,
          r = o.raio(y, a);
        malha[n++] = Math.cos(a) * r;
        malha[n++] = y;
        malha[n++] = Math.sin(a) * r;
        malha[n++] = k / NA;
      }
    for (let i = 0, n = 0; i < NY; i++)
      for (let k = 0; k < NA; k++) {
        const a = i * (NA + 1) + k,
          b = a + NA + 1;
        indices.set([a, b, a + 1, a + 1, b, b + 1], n);
        n += 6;
      }
    const vazio = gl.createVertexArray(),
      vaSerra = gl.createVertexArray(),
      vaFitas = gl.createVertexArray(),
      vaOrbes = gl.createVertexArray(),
      bFitas = gl.createBuffer(),
      bOrbes = gl.createBuffer();
    gl.bindVertexArray(vaSerra);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, malha, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 4, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);
    const campos = (va, buf, total, l, porFita) => {
      gl.bindVertexArray(va);
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      let de = 0;
      l.forEach((n, i) => {
        gl.enableVertexAttribArray(i);
        gl.vertexAttribPointer(i, n, gl.FLOAT, false, total * 4, de * 4);
        if (porFita) gl.vertexAttribDivisor(i, 1);
        de += n;
      });
    };
    campos(vaFitas, bFitas, FITA, [3, 3, 4, 4, 4], true);
    campos(vaOrbes, bOrbes, ORBE, [4, 4, 4, 3], false);
    gl.bindVertexArray(null);

    // ---------------------------------------------------------------- alvos
    let nQuadro = 0,
      W = 1,
      H = 1,
      escala = 1,
      T = null;
    const apaga = a => {
      if (!a) return;
      gl.deleteTexture(a.t);
      gl.deleteFramebuffer(a.f);
      if (a.d) gl.deleteRenderbuffer(a.d);
    };
    // Luz sem tecto em 32 bits por píxel; se o aparelho não deixar, em 64; em último caso, 8 bits por cor
    const FORMATOS = [];
    if (flutua) FORMATOS.push([gl.R11F_G11F_B10F, gl.RGB, gl.UNSIGNED_INT_10F_11F_11F_REV]);
    if (flutua || meio) FORMATOS.push([gl.RGBA16F, gl.RGBA, gl.HALF_FLOAT]);
    FORMATOS.push([gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE]);
    let formato = 0;
    function alvo(w, h, comFundo) {
      w = Math.max(1, Math.round(w));
      h = Math.max(1, Math.round(h));
      const F = FORMATOS[formato],
        t = textura(w, h, F[0], F[1], F[2], null, gl.LINEAR, gl.CLAMP_TO_EDGE),
        f = gl.createFramebuffer();
      let d = null;
      gl.bindFramebuffer(gl.FRAMEBUFFER, f);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
      if (comFundo) {
        d = gl.createRenderbuffer();
        gl.bindRenderbuffer(gl.RENDERBUFFER, d);
        gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, w, h);
        gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, d);
      }
      const a = {t: t, f: f, d: d, w: w, h: h};
      if (formato < FORMATOS.length - 1 && gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE && !gl.isContextLost()) {
        apaga(a);
        formato++;
        return alvo(w, h, comFundo);
      }
      return a;
    }
    // largura e altura da página em pontos, e da imagem em píxeis
    function mede(w, h, larg, alto) {
      W = w;
      H = h;
      escala = larg / w;
      nQuadro = 0;
      tela.width = Math.max(1, larg);
      tela.height = Math.max(1, alto);
      if (T) [T.cena, T.ceu].concat(T.brilho).forEach(apaga);
      const l = [];
      for (let i = 1; i <= 6; i++) {
        const a = tela.width >> i,
          b = tela.height >> i;
        if (l.length && Math.min(a, b) < 8) break;
        l.push(alvo(a, b));
      }
      T = {cena: alvo(tela.width, tela.height, true), ceu: alvo(tela.width / 5, tela.height / 5), brilho: l};
    }

    // ---------------------------------------------------------------- um quadro
    let q = null;
    function usa(k) {
      const p = P[k],
        u = p.u;
      gl.useProgram(p.p);
      if (u.uRot) gl.uniform4fv(u.uRot, q.rot);
      if (u.uLen) gl.uniform4fv(u.uLen, q.len);
      if (u.uCam) gl.uniform3fv(u.uCam, q.cam);
      if (u.uTela) gl.uniform4f(u.uTela, W, H, escala, q.t);
      if (u.uPl) gl.uniform1f(u.uPl, q.pl);
      if (u.uPal) gl.uniform3fv(u.uPal, o.pal);
      if (u.uAlt) gl.uniform1f(u.uAlt, o.alt);
      if (u.uRuido) {
        gl.activeTexture(gl.TEXTURE3);
        gl.bindTexture(gl.TEXTURE_2D, ruido);
        gl.uniform1i(u.uRuido, 3);
      }
      return u;
    }
    const para = a => {
      gl.bindFramebuffer(gl.FRAMEBUFFER, a ? a.f : null);
      gl.viewport(0, 0, a ? a.w : tela.width, a ? a.h : tela.height);
    };
    const le = (n, t, u) => {
      gl.activeTexture(gl.TEXTURE0 + n);
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.uniform1i(u, n);
    };
    const cheia = () => gl.drawArrays(gl.TRIANGLES, 0, 3),
      maiorPonto = gl.getParameter(gl.ALIASED_POINT_SIZE_RANGE)[1];

    // Marca o fim de cada quadro na fila da placa, para se saber quantos ela ainda tem por fazer
    const cercas = [];
    function ocupada() {
      if (perdida || gl.isContextLost()) return false;
      while (cercas.length && (gl.getSyncParameter(cercas[0].s, gl.SYNC_STATUS) === gl.SIGNALED || performance.now() - cercas[0].t > 1000))
        gl.deleteSync(cercas.shift().s);
      return cercas.length > 3;
    }

    function quadro(dados) {
      q = dados;
      if (perdida || gl.isContextLost()) {
        perdida = true;
        return;
      }
      let u;
      gl.disable(gl.DEPTH_TEST);
      gl.disable(gl.BLEND);
      gl.bindVertexArray(vazio);
      // céu: é difuso, chega em pouca resolução e quadro sim, quadro não; num aparelho lento, de vez em quando
      if (nQuadro++ % (q.simples > 1 ? 60 : 2) === 0) {
        para(T.ceu);
        usa('ceu');
        cheia();
      }
      para(T.cena);
      gl.depthMask(true);
      gl.clearDepth(1);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      u = usa('fundo');
      le(0, T.ceu.t, u.uTex);
      cheia();
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE);
      usa('estrelas');
      gl.drawArrays(gl.POINTS, 0, q.estrelas);
      u = usa('chao');
      gl.uniform1fv(u.uAneis, q.aneis);
      gl.uniform4fv(u.uOndas, q.ondas);
      gl.uniform3fv(u.uOndaCor, q.ondaCor);
      gl.uniform1f(u.uSimples, q.simples);
      cheia();
      // montanha: tapa o que está atrás
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LEQUAL);
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      u = usa('serra');
      gl.uniform4fv(u.uBandas, q.bandas);
      gl.uniform1f(u.uFoco, q.foco);
      gl.bindVertexArray(vaSerra);
      gl.drawElements(gl.TRIANGLES, indices.length, gl.UNSIGNED_SHORT, 0);
      gl.depthMask(false);
      gl.blendFunc(gl.ONE, gl.ONE);
      gl.bindBuffer(gl.ARRAY_BUFFER, bFitas);
      gl.bufferData(gl.ARRAY_BUFFER, q.fitas.subarray(0, q.nFitas * FITA), gl.STREAM_DRAW);
      gl.bindBuffer(gl.ARRAY_BUFFER, bOrbes);
      gl.bufferData(gl.ARRAY_BUFFER, q.orbes.subarray(0, (q.nOrbes + q.nIcones) * ORBE), gl.STREAM_DRAW);
      const luzes = fraco => {
        u = usa('fitas');
        gl.uniform1f(u.uFraco, fraco);
        gl.bindVertexArray(vaFitas);
        gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, (PASSOS + 1) * 2, q.nFitas);
        u = usa('orbes');
        gl.uniform1f(u.uFraco, fraco);
        gl.bindVertexArray(vaOrbes);
        gl.drawArrays(gl.POINTS, 0, q.nOrbes);
      };
      // primeiro o que a montanha esconde, quase apagado; depois o que está à vista
      if (q.simples < 1 || q.pl > 0.3) {
        gl.depthFunc(gl.GREATER);
        luzes(Math.min(1, 0.14 + q.pl * 1.4));
        gl.depthFunc(gl.LEQUAL);
      }
      luzes(1);
      if (q.poeira) {
        gl.bindVertexArray(vazio);
        usa('poeira');
        gl.drawArrays(gl.POINTS, 0, q.poeira);
      }
      gl.disable(gl.DEPTH_TEST);
      // as máquinas por cima de tudo, mais apagadas quando a montanha as tapa
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      u = usa('icones');
      gl.uniform1f(u.uMaior, maiorPonto);
      gl.bindVertexArray(vaOrbes);
      gl.drawArrays(gl.POINTS, q.nOrbes, q.nIcones);
      gl.disable(gl.BLEND);
      gl.bindVertexArray(vazio);
      // brilho: descer e voltar a subir, somando
      const B = T.brilho,
        nB = Math.min(B.length, q.brilho);
      u = usa('desce');
      for (let i = 0; i < nB; i++) {
        const de = i ? B[i - 1] : T.cena;
        para(B[i]);
        le(0, de.t, u.uTex);
        gl.uniform2f(u.uPx, 1 / de.w, 1 / de.h);
        gl.uniform1f(u.uCorte, i ? 0 : 0.1); // o céu não entra no brilho
        cheia();
      }
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE);
      u = usa('sobe');
      for (let i = nB - 1; i > 0; i--) {
        para(B[i - 1]);
        le(0, B[i].t, u.uTex);
        gl.uniform2f(u.uPx, 0.5 / B[i].w, 0.5 / B[i].h);
        cheia();
      }
      gl.disable(gl.BLEND);
      para(null);
      u = usa('filme');
      le(0, T.cena.t, u.uCena);
      le(1, B[0].t, u.uBrilho);
      gl.uniform1f(u.uForca, 0.36 / Math.sqrt(nB));
      gl.uniform1f(u.uNitidez, q.simples ? 0 : 0.35);
      cheia();
      gl.bindVertexArray(null);
      cercas.push({s: gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0), t: performance.now()});
      gl.flush();
    }
    return {quadro: quadro, mede: mede, pronta: pronta, ocupada: ocupada, perdida: () => perdida};
  }

  window.OlimpoCena = {cria: cria, FITA: FITA, ORBE: ORBE, ANEIS: ANEIS, ONDAS: ONDAS, BANDAS: BANDAS};
})();
