/**
 * The suspended crystal: a layered picture, lit and swung in WebGL. No dependencies.
 *
 * Every few seconds a packet of light runs along the amber stream and hits the crystal. The impact flashes, sends a
 * shock ring through the air, throws sparks, pushes the crystal, crosses it, and leaves as a surge along the blue rays.
 * A click or tap sends a packet at once. Moving the pointer past the crystal swings it. Drawing stops off screen.
 *
 * All coordinates are pixels of the source picture, 1914 x 822 (see scripts/build_hero.py).
 */

const PLATE = [1914, 822] as const;
const BOX = [1212, 238, 1423, 593] as const;
const PIVOT = [1318, -1100] as const;
const IMPACT = [1243, 457] as const;
/** x, and the height at which each cable meets the crystal. */
const CABLES = [[1273, 338], [1276, 335], [1294, 300], [1318, 248], [1349, 298], [1386, 346], [1389, 350]] as const;
/** Seconds between impacts, and how long a packet travels before it lands. */
const CYCLE = 5.6;
const TRAVEL = 1.5;
/** Where the picture is anchored when it is wider than the screen. Matches object-position in SuspendedCrystal. */
const anchor = (w: number, h: number) => (w > h ? 0.74 : 0.773);

const QUAD_VS = `attribute vec2 a; void main(){ gl_Position = vec4(a, 0., 1.); }`;

/** Height of the amber stream at x, fitted to the picture. */
const STREAM = `float stream(float x){ float u = (x - 1000.) / 300.; return (((18.03 * u + 40.92) * u - 15.39) * u - 97.91) * u + 516.98; }`;

const SCENE_FS = `
precision highp float;
uniform sampler2D uPlate, uCrystal;
uniform vec2 uRes, uOrigin, uPivot, uImpact, uExit;
uniform vec4 uBox;
uniform vec3 uCable[7];
uniform float uScale, uTime, uTheta, uTwist, uAge, uPacket;
${STREAM}
float hash(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float noise(vec2 p){
  vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float g(float x, float w){ x /= w; return exp(-x * x); }
float segment(vec2 p, vec2 a, vec2 b){
  vec2 d = b - a; return length(p - a - d * clamp(dot(p - a, d) / dot(d, d), 0., 1.));
}

void main(){
  vec2 frag = vec2(gl_FragCoord.x, uRes.y - gl_FragCoord.y);
  vec2 p = uOrigin + frag / uScale;

  // Impact: a flash that dies quickly, and a shock ring that bends what is behind it
  float after = max(uAge, 0.), hit = step(0., uAge);
  float flash = hit * exp(-after * 3.6);
  float later = max(uAge - .22, 0.), out_ = step(.22, uAge);
  float surge = out_ * exp(-later * 1.5);
  vec2 fromHit = p - uImpact; float dHit = length(fromHit);
  float ring = hit * g(dHit - after * 620., 14. + after * 46.) * exp(-after * 2.2);
  vec2 bend = fromHit / max(dHit, 1.) * ring * 24.;
  vec2 pr = p - bend;

  // q: where this pixel sits on the crystal at rest
  float c = cos(uTheta), s = sin(uTheta);
  vec2 r = pr - uPivot;
  vec2 q = uPivot + vec2(c * r.x + s * r.y, -s * r.x + c * r.y);
  vec2 shift = q - pr;

  // Light stays attached to the crystal; the building does not move.
  float sy = stream(p.x);
  float left = step(p.x, uImpact.x + 60.);
  float hold = left * g(p.y - sy, 26.) * exp(-max(0., uImpact.x - p.x) / 150.);
  vec2 fromExit = p - uExit; float dExit = length(fromExit);
  float cone = smoothstep(-10., 40., fromExit.x) * smoothstep(.12, -.08, atan(fromExit.y, max(fromExit.x, 1.)));
  hold += cone * exp(-dExit / 170.);
  vec2 pp = pr + shift * min(hold, 1.);

  // Floor: slow ripples, livelier under the crystal and after a hit
  float floor_ = smoothstep(605., 650., p.y);
  float under = g(p.x - 1310., 260.);
  pp.x += floor_ * (sin(p.y * .16 + uTime * 1.3) * (.7 + under * 1.6 + flash * 2.) + shift.x * .8 * under);
  // Embers drift
  float ember = smoothstep(430., 500., p.y) * (1. - smoothstep(585., 612., p.y)) * (1. - smoothstep(700., 1000., p.x));
  pp += ember * 4. * (vec2(noise(p * .02 + uTime * .3), noise(p * .02 + 40. - uTime * .24)) - .5);

  vec3 col = texture2D(uPlate, pp / vec2(${PLATE[0]}., ${PLATE[1]}.)).rgb;
  float luma = dot(col, vec3(.3, .59, .11));
  float amber = clamp((col.r - col.b) * 2.2, 0., 1.), blue = clamp((col.b - col.r) * 2.2, 0., 1.);

  // Daylight through the oculus moves with slow haze
  vec2 sun = p - vec2(1165., 190.);
  float shaft = smoothstep(0., 60., sun.y) * (1. - smoothstep(180., 420., sun.y)) * g(sun.x - sun.y * .42, 70. + sun.y * .5);
  float ang = sun.x / max(sun.y + 120., 1.);
  col += vec3(.95, .93, .88) * shaft * (noise(vec2(ang * 22. + uTime * .16, uTime * .1)) - .35) * .13;

  // Lamps in the galleries breathe, each on its own
  col *= 1. + amber * smoothstep(.12, .4, luma) * (noise(floor(p / 46.) * 3.7 + uTime * .8) - .5) * .28;

  // The packet on the stream, with a wake behind it
  float inPicture = left * smoothstep(-40., 0., uImpact.x - p.x);
  float off = p.y - sy;
  float lead = uPacket - p.x;
  float wake = step(0., lead) * exp(-lead / 150.);
  float line = g(off, 5.) + .35 * g(off, 17.);
  float flowing = noise(vec2(p.x * .03 - uTime * 3.4, 2.)) * smoothstep(620., 900., p.x);
  col += inPicture * vec3(1., .56, .2) * line * (wake * 1.15 + flowing * .22);
  col += vec3(1., .82, .56) * g(length(p - vec2(uPacket, stream(uPacket))), 13.) * step(uPacket, uImpact.x) * step(500., uPacket) * 1.3;

  // Blue rays: a steady current, and the surge that runs out along them
  float current = noise(vec2(atan(fromExit.y, fromExit.x) * 26., dExit * .016 - uTime * 2.6));
  float front = g(dExit - later * 760., 85.) * out_ * exp(-later * .9);
  col *= 1. + cone * blue * smoothstep(.08, .4, luma) * (current * .6 - .16 + front * 1.9 + surge * .35);

  // The hall is lit by both events: walls and floor pick up colour that falls off with distance
  float near = 1. / (1. + dHit * dHit / 52000.), nearX = 1. / (1. + dExit * dExit / 70000.);
  float room = 1. - smoothstep(.18, .6, luma); // daylight and lamps are not outshone
  col += col * room * (vec3(1., .58, .26) * flash * near * 3.6 + vec3(.26, .58, 1.) * surge * nearX * 2.4);
  float mirrored = floor_ * g(p.x - uImpact.x, 80.) * flash * .22;
  col += mirrored * vec3(1., .62, .3) * (.4 + .6 * noise(vec2(p.x * .05, p.y * .3)));
  col += floor_ * vec3(.3, .7, 1.) * g(p.x - uExit.x - 60., 130.) * surge * .13 * (.4 + .6 * noise(vec2(p.x * .05, p.y * .3 + 9.)));

  float px = 1. / uScale;
  for (int i = 0; i < 7; i++){
    vec2 top = vec2(uCable[i].z, -40.);
    float d = segment(pr, top, uCable[i].xy);
    float thin = 1. - smoothstep(.3, .3 + max(px, .8), d);
    // Impacts ring up the cables
    float up = uCable[i].y - p.y;
    float ringing = hit * g(up - after * 900., 60.) * exp(-after * 2.);
    col = mix(col, vec3(.60, .64, .68) + ringing * vec3(.6, .4, .2), thin * (.30 + .42 * smoothstep(0., 200., p.y) + ringing * .5));
  }

  vec2 uv = (q - uBox.xy) / (uBox.zw - uBox.xy);
  if (uv.x > 0. && uv.x < 1. && uv.y > 0. && uv.y < 1.){
    float a = texture2D(uCrystal, uv).a;
    // Facets slide against the outline as it turns; the outline itself stays put.
    float inner = sin(uv.x * 3.14159) * sin(uv.y * 3.14159);
    vec2 slide = vec2(uTwist * .055 * inner, 0.);
    vec3 k = vec3(texture2D(uCrystal, uv + slide * 1.12).r, texture2D(uCrystal, uv + slide).g, texture2D(uCrystal, uv + slide * .88).b);
    float kl = dot(k, vec3(.3, .59, .11));
    // Light crossing from the impact to the exit, spilling into nearby facets
    vec2 inA = vec2(1243., 457.), inB = vec2(1376., 379.);
    vec2 axis = normalize(inB - inA);
    float along = dot(q - inA, axis), across = dot(q - inA, vec2(-axis.y, axis.x));
    float run = hit * g(along - after * 640., 38.) * exp(-after * 1.2);
    float glow = flash * exp(-max(along, 0.) / 90.) + surge * exp(-abs(along - 150.) / 70.);
    vec3 tint = mix(vec3(1., .66, .34), vec3(.55, .84, 1.), smoothstep(20., 140., along));
    k += tint * run * g(across, 15.) * 1.2;
    k *= 1. + glow * .5 + run * .7;
    k += tint * glow * smoothstep(.25, .8, kl) * .16;
    float sweep = dot(q - vec2(1318., 415.), normalize(vec2(1., .5)));
    k += g(sweep - uTwist * 230., 13.) * inner * vec3(.17, .20, .24);
    k *= 1. + smoothstep(.5, .9, kl) * (noise(q * .09 + uTime * .7) - .4) * .5;
    col = mix(col, k, a);
  }

  // Flares sit in front of everything
  float star = g(fromHit.y, 1.6 + flash * 2.) * exp(-abs(fromHit.x) / 60.) + g(fromHit.x, 1.4 + flash * 1.5) * exp(-abs(fromHit.y) / 34.);
  col += vec3(1., .74, .44) * (flash * (1.5 * g(dHit, 12. + after * 26.) + .34 * exp(-dHit / 60.) + star * .85) + ring * .17);
  float dE = length(p - uExit);
  float starE = g(fromExit.y, 2.) * exp(-abs(fromExit.x) / 85.);
  col += vec3(.52, .82, 1.) * (surge * (.6 * g(dE, 12.) + .18 * exp(-dE / 70.) + starE * .5) + .10 * g(dE, 12.) * (1. + .4 * sin(uTime * 3.)));

  // Roll highlights off instead of clipping them, so colour survives the flash
  vec3 hot = max(col - .8, 0.);
  col = min(col, .8) + .2 * (1. - exp(-hot * 3.));

  col += (hash(frag + fract(uTime) * 61.) - .5) * .024;
  gl_FragColor = vec4(col, 1.);
}`;

/** kind: 0 stream, 1 dust in the daylight, 2 impact sparks, 3 sparks along the blue rays */
const DUST_VS = `
precision highp float;
attribute vec4 seed;
attribute float kind;
uniform vec2 uRes, uOrigin, uImpact, uExit;
uniform float uScale, uTime, uAge;
varying vec3 vCol; varying float vA;
${STREAM}
vec2 ray(float i, float t){
  vec2 e, m;
  if (i < 1.) { e = vec2(1914., 32.); m = vec2(1640., 172.); }
  else if (i < 2.) { e = vec2(1914., 97.); m = vec2(1640., 206.); }
  else if (i < 3.) { e = vec2(1914., 167.); m = vec2(1640., 232.); }
  else if (i < 4.) { e = vec2(1914., 236.); m = vec2(1640., 264.); }
  else if (i < 5.) { e = vec2(1885., 308.); m = vec2(1640., 300.); }
  else { e = vec2(1780., 346.); m = vec2(1590., 330.); }
  vec2 k = 2. * m - (uExit + e) * .5;
  return mix(mix(uExit, k, t), mix(k, e, t), t);
}
void main(){
  vec2 p; float size; vA = 0.;
  float w = fract(seed.w * 7.13), v = fract(seed.y * 5.71) - .5;
  if (kind < .5){
    float t = fract(seed.x + uTime * mix(.05, .12, seed.w));
    float x = mix(150., uImpact.x, t * t * .35 + t * .65);
    float loose = pow(1. - t, 1.4);
    p = vec2(x, stream(max(x, 620.)) + v * mix(8., 150., loose) - loose * 25.);
    p += vec2(sin(uTime * .9 + seed.x * 40.), cos(uTime * .7 + seed.y * 40.)) * 9. * loose;
    vCol = mix(vec3(1., .55, .18), vec3(1., .85, .58), seed.w);
    vA = smoothstep(0., .1, t) * (1. - smoothstep(.96, 1., t)) * mix(.25, .95, w);
    size = mix(1.1, 3.4, w * w);
  } else if (kind < 1.5){
    float t = fract(seed.x + uTime * .018 * (1. + seed.w));
    p = vec2(1120. + t * 170. + (seed.y - .5) * (90. + t * 150.), 215. + t * 330.);
    p.x += sin(uTime * .3 + seed.w * 30.) * 14.;
    vCol = vec3(1., .97, .9);
    vA = sin(t * 3.14159) * .38 * (.5 + .5 * sin(uTime * 1.3 + seed.w * 50.));
    size = mix(1., 2.1, w);
  } else if (kind < 2.9){
    // kind carries the position in the trail: 2.0 is the spark, 2.7 the end of its tail
    float tail = kind - 2., age = uAge - tail * .07;
    // Thrown back and outwards from the impact, slowed by air, pulled down
    float life = mix(.55, 2.1, w), t = age / life;
    float ang = 3.14159 + (seed.x - .5) * 4.3, speed = mix(90., 1050., pow(seed.y, 1.3));
    float drag = (1. - exp(-age * 2.4)) / 2.4;
    p = uImpact + vec2(cos(ang), sin(ang) * .85) * speed * drag + vec2(0., 95. * age * age * mix(.4, 1., seed.w));
    float y = 625. + seed.w * 120.;
    if (p.y > y) p.y = y - (p.y - y) * .25;
    vCol = mix(vec3(1., .93, .78), vec3(1., .42, .1), clamp(t * 1.3, 0., 1.));
    vA = age < 0. || t > 1. ? 0. : (1. - tail * 1.25) * (1. - t * t) * (.6 + .4 * sin(uTime * 40. + seed.x * 90.));
    size = mix(1.7, 5.4, seed.w * seed.w) * (1. - t * .5) * (1. - tail * .8);
  } else {
    float age = uAge - .22, i = floor(seed.x * 6.);
    bool burst = seed.w > .35;
    float t = burst ? (1. - exp(-age * mix(.7, 2.3, w))) * mix(.35, 1.05, seed.y) : fract(seed.y + uTime * mix(.12, .24, w));
    p = ray(i, clamp(t, 0., 1.)) + v * vec2(8., 14.) * (burst ? 1. + t * 2.6 : 1.);
    vCol = mix(vec3(.35, .75, 1.), vec3(.92, .98, 1.), w);
    vA = burst ? (age < 0. || age > 2.6 ? 0. : exp(-age * 1.35)) : smoothstep(0., .1, t) * (1. - t) * .75;
    size = burst ? mix(1.2, 3.8, w * w) : mix(1., 2.4, w);
  }
  vec2 s = (p - uOrigin) * uScale / uRes;
  gl_Position = vec4(s.x * 2. - 1., 1. - s.y * 2., 0., vA > .004 ? 1. : 0.);
  if (vA <= .004) gl_Position = vec4(3., 3., 0., 1.);
  gl_PointSize = max(1.5, size * uScale * 1.7);
}`;

const DUST_FS = `
precision mediump float; varying vec3 vCol; varying float vA;
void main(){
  float d = length(gl_PointCoord - .5) * 2.;
  float a = vA * (smoothstep(1., 0., d) * .55 + smoothstep(.45, 0., d));
  gl_FragColor = vec4(vCol * a, a);
}`;

function program(gl: WebGLRenderingContext, vs: string, fs: string, attributes: string[]) {
  const prog = gl.createProgram()!;
  for (const [type, source] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]] as const) {
    const shader = gl.createShader(type)!;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader) ?? 'shader');
    gl.attachShader(prog, shader);
  }
  attributes.forEach((name, n) => gl.bindAttribLocation(prog, n, name));
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog) ?? 'link');
  const found = new Map<string, WebGLUniformLocation | null>();
  const at = (name: string) => {
    if (!found.has(name)) found.set(name, gl.getUniformLocation(prog, name));
    return found.get(name)!;
  };
  return { prog, at };
}

async function texture(gl: WebGLRenderingContext, url: string) {
  const image = new Image();
  image.src = url;
  await image.decode();
  const tex = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  return tex;
}

export type Crystal = {
  destroy(): void;
  /** Send a packet of light at the crystal now. */
  strike(): void;
  /** Stop the clock and show one moment, in seconds since an impact. For stills and tests. */
  freeze(age: number): void;
};

export async function mountCrystal(
  canvas: HTMLCanvasElement,
  images: { plate: string; crystal: string },
  onReady?: () => void,
): Promise<Crystal> {
  const gl = canvas.getContext('webgl', { antialias: false, alpha: false, powerPreference: 'low-power' });
  if (!gl) throw new Error('WebGL is not available');
  const scene = program(gl, QUAD_VS, SCENE_FS, ['a']);
  const dust = program(gl, DUST_VS, DUST_FS, ['seed', 'kind']);
  const plate = await texture(gl, images.plate);
  const crystal = await texture(gl, images.crystal);

  const quad = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, quad);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const counts = [260, 90, 380, 360];
  const seeds = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, seeds);
  const TRAIL = 16;
  const points = counts.flatMap((n, kind) => Array.from({ length: n }, () => {
    const seed = [Math.random(), Math.random(), Math.random(), Math.random()];
    return kind === 2 ? Array.from({ length: TRAIL }, (_, k) => [...seed, 2 + (k / TRAIL) * 0.8]).flat() : [...seed, kind];
  }).flat());
  const total = points.length / 5;
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(points), gl.STATIC_DRAW);

  let theta = 0.006, omega = 0, twist = 0, spin = 0, time = 0, last = 0, frame = 0, visible = true, dead = false, frozen = false;
  let clock = -TRAVEL, landed = false; // seconds relative to the next or latest impact
  let scale = 1, ox = 0, oy = 0;

  const resize = () => {
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    const w = Math.max(1, Math.round(canvas.clientWidth * dpr)), h = Math.max(1, Math.round(canvas.clientHeight * dpr));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    scale = Math.max(w / PLATE[0], h / PLATE[1]);
    ox = (PLATE[0] - w / scale) * anchor(w, h);
    oy = (PLATE[1] - h / scale) * 0.5;
  };

  /** Turn a point on the resting crystal to where it hangs now. */
  const hang = (x: number, y: number): [number, number] => {
    const c = Math.cos(theta), s = Math.sin(theta), dx = x - PIVOT[0], dy = y - PIVOT[1];
    return [PIVOT[0] + c * dx - s * dy, PIVOT[1] + s * dx + c * dy];
  };

  const draw = () => {
    resize();
    const impact = hang(...IMPACT), exit = hang(1384, 374);
    // The packet speeds up as it is pulled in.
    const k = Math.min(1, Math.max(0, 1 + clock / TRAVEL));
    const packet = clock < 0 && k > 0 ? 480 + (IMPACT[0] - 480) * (0.35 * k + 0.65 * k * k) : 5000;
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.disable(gl.BLEND);
    gl.useProgram(scene.prog);
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, plate); gl.uniform1i(scene.at('uPlate'), 0);
    gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, crystal); gl.uniform1i(scene.at('uCrystal'), 1);
    gl.uniform2f(scene.at('uPivot'), PIVOT[0], PIVOT[1]);
    gl.uniform4f(scene.at('uBox'), BOX[0], BOX[1], BOX[2], BOX[3]);
    gl.uniform1f(scene.at('uTheta'), theta);
    gl.uniform1f(scene.at('uTwist'), twist);
    gl.uniform1f(scene.at('uPacket'), packet);
    gl.uniform3fv(scene.at('uCable[0]'), CABLES.flatMap(([x, y]) => [...hang(x, y), x]));
    const shared = (p: typeof scene) => {
      gl.uniform2f(p.at('uRes'), canvas.width, canvas.height);
      gl.uniform2f(p.at('uOrigin'), ox, oy);
      gl.uniform2f(p.at('uImpact'), impact[0], impact[1]);
      gl.uniform2f(p.at('uExit'), exit[0], exit[1]);
      gl.uniform1f(p.at('uScale'), scale);
      gl.uniform1f(p.at('uTime'), time);
      gl.uniform1f(p.at('uAge'), clock);
    };
    shared(scene);
    gl.bindBuffer(gl.ARRAY_BUFFER, quad);
    gl.enableVertexAttribArray(0);
    gl.disableVertexAttribArray(1);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    gl.useProgram(dust.prog);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE);
    shared(dust);
    gl.bindBuffer(gl.ARRAY_BUFFER, seeds);
    gl.enableVertexAttribArray(1);
    gl.vertexAttribPointer(0, 4, gl.FLOAT, false, 20, 0);
    gl.vertexAttribPointer(1, 1, gl.FLOAT, false, 20, 16);
    gl.drawArrays(gl.POINTS, 0, total);
  };

  const push = (amount: number) => { omega += Math.max(-0.008, Math.min(0.008, amount)); };
  const advance = (dt: number) => {
    time += dt;
    clock += dt;
    if (clock >= 0 && !landed) { landed = true; push(-0.0062); spin += 0.55; } // the hit pushes it to the right
    if (clock > CYCLE - TRAVEL) { clock = -TRAVEL; landed = false; }
    omega += (-1.5 * theta - 0.16 * omega + 0.003 * Math.sin(time * 0.93) * Math.sin(time * 0.31 + 1)) * dt;
    omega = Math.max(-0.018, Math.min(0.018, omega));
    theta += omega * dt;
    spin += (-0.8 * twist - 0.22 * spin + omega * 9) * dt;
    twist = Math.max(-1, Math.min(1, twist + spin * dt));
  };
  const step = (now: number) => {
    if (dead || !visible || frozen) return;
    advance(Math.min(0.04, (now - last) / 1000 || 0.016));
    last = now;
    draw();
    frame = requestAnimationFrame(step);
  };
  const play = () => { cancelAnimationFrame(frame); last = performance.now(); frame = requestAnimationFrame(step); };
  // Ignored while a packet is already on its way, so clicking fast cannot strobe the screen.
  const strike = () => { if (clock > 0.9) { clock = -0.7; landed = false; } };

  let px = 0, pt = 0;
  const onMove = (e: PointerEvent) => {
    const box = canvas.getBoundingClientRect();
    const dpr = canvas.width / box.width;
    const x = ox + ((e.clientX - box.left) * dpr) / scale, y = oy + ((e.clientY - box.top) * dpr) / scale;
    const dt = e.timeStamp - pt;
    if (dt > 0 && dt < 80) push(((px - x) / dt) * 0.0008 * Math.exp(-(((x - PIVOT[0]) / 150) ** 2) - ((y - 415) / 230) ** 2));
    px = x; pt = e.timeStamp;
  };
  const onDown = (e: PointerEvent) => {
    const box = canvas.getBoundingClientRect();
    const inside = e.clientX > box.left && e.clientX < box.right && e.clientY > box.top && e.clientY < box.bottom;
    if (inside && !(e.target as Element).closest('a, button, input, select, textarea, dialog')) strike();
  };
  window.addEventListener('pointermove', onMove, { passive: true });
  window.addEventListener('pointerdown', onDown, { passive: true });

  const watch = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting && !document.hidden;
    if (visible) play();
  });
  watch.observe(canvas);
  const onHide = () => { visible = !document.hidden; if (visible) play(); };
  document.addEventListener('visibilitychange', onHide);
  canvas.addEventListener('webglcontextlost', () => { dead = true; canvas.style.opacity = '0'; });

  draw();
  onReady?.();
  play();
  return {
    strike,
    freeze(age) { frozen = true; time = 20 + age; clock = age; draw(); },
    destroy() {
      dead = true;
      cancelAnimationFrame(frame);
      watch.disconnect();
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerdown', onDown);
      document.removeEventListener('visibilitychange', onHide);
      gl.getExtension('WEBGL_lose_context')?.loseContext();
    },
  };
}
