(() => {
  "use strict";

  const POP_DEFAULT_T = 0.58;
  const MAGNET_RADIUS = 0.075;
  const WHEEL_DETENT_RADIUS = 0.048;
  const WHEEL_DETENT_MS = 220;

  const state = {
    packs: [],
    activePack: null,
    preset: "popout",
    spread: 1.0,
    targetT: POP_DEFAULT_T,
    currentT: POP_DEFAULT_T,
    velT: 0,
    pointerX: 0,
    pointerY: 0,
    velPtrX: 0,
    velPtrY: 0,
    targetPtrX: 0,
    targetPtrY: 0,
    autoSweep: false,
    sweepPhase: 0.55,
    lastFrameTime: 0,
    frameW: 800,
    frameH: 450,
    wheelDetentUntil: 0,
    wasLocked: false,
    showGuides: false,
    snowEnabled: true,
    titleVisible: true,
    titleAfterLayer: 1,
    titleHeadline: "",
    titleCredit: "",
    titleYear: "",
    noirEnabled: false,
    goboEnabled: true,
    rawNormals: false,
    lightWarmth: 0.35,
    showChecker: false,
    showOriginalAB: false,
    layerVisibility: [],
    soloIndex: null,
    isScrubbing: false,
    isDragging: false,
    dragMoved: false,
    dragStartX: 0,
    dragStartY: 0,
    dragStartT: 0,
    interacted: false,
    gyroEnabled: false,
    gyroBaseBeta: null,
    gyroBaseGamma: null,
    gyroBound: false,
    activePointers: new Map(),
    isPinching: false,
    pinchStartDist: 0,
    pinchStartSpread: 1.0,
    sheetDragStartY: null,
  };

  const els = {
    stageViewport: document.getElementById("stageViewport"),
    stageBackdropLabel: document.getElementById("stageBackdropLabel"),
    mobileHintPill: document.getElementById("mobileHintPill"),
    stageFrame: document.getElementById("stageFrame"),
    windowBox: document.getElementById("windowBox"),
    popoutStage: document.getElementById("popoutStage"),
    stageLoader: document.getElementById("stageLoader"),
    shareToast: document.getElementById("shareToast"),
    checkerBg: document.getElementById("checkerBg"),
    snowCanvasBg: document.getElementById("snowCanvasBg"),
    snowCanvasFg: document.getElementById("snowCanvasFg"),
    originalOverlay: document.getElementById("originalOverlay"),
    noirCanvas: document.getElementById("noirCanvas"),
    filmstrip: document.getElementById("filmstrip"),
    packModeBadge: document.getElementById("packModeBadge"),
    lockPill: document.getElementById("lockPill"),
    lockText: document.getElementById("lockText"),
    btnStepBack: document.getElementById("btnStepBack"),
    btnZeroAlign: document.getElementById("btnZeroAlign"),
    btnStepFwd: document.getElementById("btnStepFwd"),
    tScrubber: document.getElementById("tScrubber"),
    captionText: document.getElementById("captionText"),
    btnTiltGyro: document.getElementById("btnTiltGyro"),
    btnSpotlightQuick: document.getElementById("btnSpotlightQuick"),
    btnAutoSweep: document.getElementById("btnAutoSweep"),
    btnOriginalAB: document.getElementById("btnOriginalAB"),
    btnSnapLock: document.getElementById("btnSnapLock"),
    btnShare: document.getElementById("btnShare"),
    btnToggleHud: document.getElementById("btnToggleHud"),
    btnCloseHud: document.getElementById("btnCloseHud"),
    hudBackdrop: document.getElementById("hudBackdrop"),
    sheetGrabber: document.getElementById("sheetGrabber"),
    hudPanel: document.getElementById("hudPanel"),
    btnSheetAutoSweep: document.getElementById("btnSheetAutoSweep"),
    btnSheetOriginalAB: document.getElementById("btnSheetOriginalAB"),
    btnSheetSnapLock: document.getElementById("btnSheetSnapLock"),
    btnSheetShare: document.getElementById("btnSheetShare"),
    packSelect: document.getElementById("packSelect"),
    packNote: document.getElementById("packNote"),
    spreadRange: document.getElementById("spreadRange"),
    spreadVal: document.getElementById("spreadVal"),
    chkGuides: document.getElementById("chkGuides"),
    snowToggleRow: document.getElementById("snowToggleRow"),
    weatherToggleLabel: document.getElementById("weatherToggleLabel"),
    chkSnow: document.getElementById("chkSnow"),
    chkTitleVisible: document.getElementById("chkTitleVisible"),
    titleHeadlineInput: document.getElementById("titleHeadlineInput"),
    titleCreditInput: document.getElementById("titleCreditInput"),
    titleSlotRange: document.getElementById("titleSlotRange"),
    titleSlotVal: document.getElementById("titleSlotVal"),
    chkNoirLight: document.getElementById("chkNoirLight"),
    chkGobo: document.getElementById("chkGobo"),
    chkRawNormals: document.getElementById("chkRawNormals"),
    lightWarmthRange: document.getElementById("lightWarmthRange"),
    lightWarmthVal: document.getElementById("lightWarmthVal"),
    normalStatus: document.getElementById("normalStatus"),
    chkChecker: document.getElementById("chkChecker"),
    layerList: document.getElementById("layerList"),
  };

  let planeWraps = [];
  let layerImgs = [];
  let titleNode = null;
  let titleMainEl = null;
  let titleSubEl = null;
  let noirRenderer = null;
  let atmosphereEngine = null;

  const WEATHER_META = {
    snow: { label: "Multi-depth falling snow", tag: "SNOW" },
    rain: { label: "Window rain streaks", tag: "RAIN" },
    dust: { label: "Light-beam dust motes", tag: "DUST" },
  };

  function getPackWeather(pack) {
    const w = pack && pack.weather;
    return w && WEATHER_META[w] ? w : "";
  }

  function createAtmosphereEngine(bgCanvas, fgCanvas) {
    if (!bgCanvas || !fgCanvas) return null;
    const bgCtx = bgCanvas.getContext("2d");
    const fgCtx = fgCanvas.getContext("2d");
    if (!bgCtx || !fgCtx) return null;

    function makeSnowPool(count, minR, maxR, minV, maxV, minA, maxA) {
      const arr = [];
      for (let i = 0; i < count; i++) {
        arr.push({
          x: Math.random(),
          y: Math.random(),
          r: minR + Math.random() * (maxR - minR),
          vy: minV + Math.random() * (maxV - minV),
          swayAmp: 0.008 + Math.random() * 0.018,
          swayFreq: 0.45 + Math.random() * 0.9,
          phase: Math.random() * Math.PI * 2,
          alpha: minA + Math.random() * (maxA - minA),
        });
      }
      return arr;
    }

    function makeRainPool(count) {
      const arr = [];
      for (let i = 0; i < count; i++) {
        arr.push({
          x: Math.random(),
          y: Math.random(),
          len: 14 + Math.random() * 12,
          vy: 420 + Math.random() * 260,
          vx: -18 - Math.random() * 14,
          lw: 0.85 + Math.random() * 0.5,
          alpha: 0.1 + Math.random() * 0.14,
        });
      }
      return arr;
    }

    function makeDustPool(count, minR, maxR, minV, maxV, minA, maxA) {
      const arr = [];
      for (let i = 0; i < count; i++) {
        arr.push({
          x: Math.random(),
          y: Math.random(),
          r: minR + Math.random() * (maxR - minR),
          vx: (Math.random() < 0.5 ? -1 : 1) * (minV + Math.random() * (maxV - minV)),
          vy: -(minV * 0.45 + Math.random() * (maxV * 0.55)),
          swayAmp: 0.01 + Math.random() * 0.024,
          swayFreq: 0.25 + Math.random() * 0.5,
          phase: Math.random() * Math.PI * 2,
          twinkleFreq: 0.6 + Math.random() * 1.1,
          alpha: minA + Math.random() * (maxA - minA),
        });
      }
      return arr;
    }

    const bgFlakes = makeSnowPool(95, 0.9, 2.1, 18, 42, 0.28, 0.62);
    const fgFlakes = makeSnowPool(48, 2.2, 4.6, 48, 98, 0.45, 0.85);
    const rainStreaks = makeRainPool(75);
    const bgDust = makeDustPool(55, 0.65, 1.45, 4, 10, 0.12, 0.26);
    const fgDust = makeDustPool(26, 1.8, 3.8, 6, 14, 0.14, 0.34);
    let clock = 0;

    function syncCanvas(canvas, ctx) {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const cw = Math.max(1, canvas.clientWidth || 640);
      const ch = Math.max(1, canvas.clientHeight || 360);
      const rw = Math.round(cw * dpr);
      const rh = Math.round(ch * dpr);
      if (canvas.width !== rw || canvas.height !== rh) {
        canvas.width = rw;
        canvas.height = rh;
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, cw, ch);
      return { cw, ch };
    }

    function drawSnowLayer(canvas, ctx, flakes, dt, pxShift, pyShift, warm, isFg) {
      const { cw, ch } = syncCanvas(canvas, ctx);
      const rgb = warm ? "255, 244, 224" : "240, 244, 250";
      for (let i = 0; i < flakes.length; i++) {
        const f = flakes[i];
        f.y += (f.vy * dt) / ch;
        if (f.y > 1.06) {
          f.y = -0.05;
          f.x = Math.random();
        }
        const sway = Math.sin(clock * f.swayFreq + f.phase) * f.swayAmp;
        const sx = (((f.x + sway) * cw + pxShift) % cw + cw) % cw;
        const sy = ((f.y * ch + pyShift) % ch + ch) % ch;

        if (isFg) {
          const grad = ctx.createRadialGradient(sx, sy, f.r * 0.12, sx, sy, f.r);
          grad.addColorStop(0, `rgba(${rgb}, ${f.alpha.toFixed(2)})`);
          grad.addColorStop(1, `rgba(${rgb}, 0)`);
          ctx.fillStyle = grad;
        } else {
          ctx.fillStyle = `rgba(${rgb}, ${f.alpha.toFixed(2)})`;
        }
        ctx.beginPath();
        ctx.arc(sx, sy, f.r, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    function drawRainBg(canvas, ctx, dt, ptrX, ptrY, tVal, warm) {
      const { cw, ch } = syncCanvas(canvas, ctx);
      const rgb = warm ? "236, 228, 212" : "216, 224, 236";
      const windX = ptrX * -24;
      const pxShift = -ptrX * 16 - tVal * 10;
      const pyShift = ptrY * 10;
      ctx.lineCap = "round";
      for (let i = 0; i < rainStreaks.length; i++) {
        const r = rainStreaks[i];
        r.y += (r.vy * dt) / ch;
        r.x += ((r.vx + windX * 0.35) * dt) / cw;
        if (r.y > 1.12) {
          r.y = -0.08 - Math.random() * 0.08;
          r.x = Math.random();
        }
        const sx = ((r.x * cw + pxShift) % cw + cw) % cw;
        const sy = ((r.y * ch + pyShift) % ch + ch) % ch;
        const slopeX = ((r.vx + windX * 0.28) / r.vy) * r.len;
        ctx.strokeStyle = `rgba(${rgb}, ${r.alpha.toFixed(2)})`;
        ctx.lineWidth = r.lw;
        ctx.beginPath();
        ctx.moveTo(sx, sy);
        ctx.lineTo(sx + slopeX, sy + r.len);
        ctx.stroke();
      }
    }

    function drawDustLayer(canvas, ctx, motes, dt, pxShift, pyShift, warm, isFg) {
      const { cw, ch } = syncCanvas(canvas, ctx);
      const rgb = warm ? "255, 228, 178" : "234, 228, 214";
      for (let i = 0; i < motes.length; i++) {
        const m = motes[i];
        m.x += (m.vx * dt) / cw;
        m.y += (m.vy * dt) / ch;
        if (m.x > 1.06) m.x = -0.04;
        if (m.x < -0.06) m.x = 1.04;
        if (m.y < -0.06) m.y = 1.04;
        const swayX = Math.sin(clock * m.swayFreq + m.phase) * m.swayAmp;
        const swayY = Math.cos(clock * m.swayFreq * 0.7 + m.phase) * (m.swayAmp * 0.45);
        const sx = (((m.x + swayX) * cw + pxShift) % cw + cw) % cw;
        const sy = (((m.y + swayY) * ch + pyShift) % ch + ch) % ch;
        const twinkle = 0.65 + 0.35 * Math.sin(clock * m.twinkleFreq + m.phase);
        const a = m.alpha * twinkle * (warm ? 1.15 : 1);

        if (isFg) {
          const grad = ctx.createRadialGradient(sx, sy, m.r * 0.1, sx, sy, m.r);
          grad.addColorStop(0, `rgba(${rgb}, ${Math.min(0.45, a).toFixed(2)})`);
          grad.addColorStop(1, `rgba(${rgb}, 0)`);
          ctx.fillStyle = grad;
        } else {
          ctx.fillStyle = `rgba(${rgb}, ${Math.min(0.35, a).toFixed(2)})`;
        }
        ctx.beginPath();
        ctx.arc(sx, sy, m.r, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    return {
      clearFg() {
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const cw = Math.max(1, fgCanvas.clientWidth || 640);
        const ch = Math.max(1, fgCanvas.clientHeight || 360);
        fgCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
        fgCtx.clearRect(0, 0, cw, ch);
      },
      stepAndRender(mode, dt, ptrX, ptrY, tVal, warm) {
        clock += dt;
        if (mode === "snow") {
          drawSnowLayer(bgCanvas, bgCtx, bgFlakes, dt, -ptrX * 14 - tVal * 8, ptrY * 10, warm, false);
          drawSnowLayer(fgCanvas, fgCtx, fgFlakes, dt, ptrX * 42 + tVal * 28, -ptrY * 22, warm, true);
        } else if (mode === "rain") {
          drawRainBg(bgCanvas, bgCtx, dt, ptrX, ptrY, tVal, warm);
        } else if (mode === "dust") {
          drawDustLayer(bgCanvas, bgCtx, bgDust, dt, -ptrX * 10 - tVal * 6, ptrY * 7, warm, false);
          drawDustLayer(fgCanvas, fgCtx, fgDust, dt, ptrX * 28 + tVal * 18, -ptrY * 14, warm, true);
        }
      },
    };
  }

  function updateWeatherVisibility() {
    const mode = getPackWeather(state.activePack);
    const hasWeather = Boolean(mode);
    const showBg = hasWeather && state.snowEnabled && !state.showOriginalAB;
    const showFg = showBg && mode !== "rain";
    if (els.snowToggleRow) els.snowToggleRow.classList.toggle("hidden", !hasWeather);
    if (els.weatherToggleLabel && hasWeather) els.weatherToggleLabel.textContent = WEATHER_META[mode].label;
    if (els.snowCanvasBg) els.snowCanvasBg.classList.toggle("hidden", !showBg);
    if (els.snowCanvasFg) els.snowCanvasFg.classList.toggle("hidden", !showFg);
    if (!showFg && atmosphereEngine) atmosphereEngine.clearFg();
    if (els.chkSnow) els.chkSnow.checked = state.snowEnabled;
  }

  function clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v));
  }

  function smoothDeadzone(t, dz = 0.022) {
    const a = Math.abs(t);
    if (a <= dz) return 0;
    return Math.sign(t) * ((a - dz) / (1 - dz));
  }

  function smoothstep(edge0, edge1, x) {
    const t = clamp((x - edge0) / Math.max(1e-6, edge1 - edge0), 0, 1);
    return t * t * (3 - 2 * t);
  }

  function layerIsPopOut(layer, idx) {
    if (typeof layer.popOut === "boolean") return layer.popOut;
    if (typeof layer.clipToFrame === "boolean") return !layer.clipToFrame;
    return idx >= 2;
  }

  function triggerHaptic(ms = 8) {
    try {
      if (navigator && typeof navigator.vibrate === "function") navigator.vibrate(ms);
    } catch {}
  }

  function markInteracted() {
    if (!state.interacted) {
      state.interacted = true;
      if (els.stageBackdropLabel) els.stageBackdropLabel.classList.add("faded");
      if (els.mobileHintPill) els.mobileHintPill.classList.add("faded");
    }
  }

  function createNoirRenderer(canvas) {
    const gl = canvas.getContext("webgl", { alpha: true, premultipliedAlpha: false });
    if (!gl) {
      const ctx2d = canvas.getContext("2d");
      return {
        mode: "2d",
        normalImg: null,
        ready: false,
        load(url) {
          this.ready = false;
          if (!url) return Promise.resolve(false);
          return new Promise((resolve) => {
            const img = new Image();
            img.onload = () => { this.normalImg = img; this.ready = true; resolve(true); };
            img.onerror = () => resolve(false);
            img.src = url;
          });
        },
        render(lightX, lightY, opts) {
          if (!this.ready || !ctx2d || !this.normalImg) return;
          const w = (canvas.width = canvas.clientWidth || 640);
          const h = (canvas.height = canvas.clientHeight || 480);
          if (opts.raw) { ctx2d.globalCompositeOperation = "source-over"; ctx2d.drawImage(this.normalImg, 0, 0, w, h); return; }
          ctx2d.clearRect(0, 0, w, h);
          const gx = (lightX * 0.5 + 0.5) * w;
          const gy = (0.5 - lightY * 0.5) * h;
          const grad = ctx2d.createRadialGradient(gx, gy, w * 0.04, gx, gy, w * 0.65);
          grad.addColorStop(0, `rgba(255, ${Math.round(240 - opts.warmth * 35)}, ${Math.round(220 - opts.warmth * 70)}, 0.88)`);
          grad.addColorStop(0.55, "rgba(120, 120, 126, 0.25)");
          grad.addColorStop(1, "rgba(0, 0, 0, 0.94)");
          ctx2d.fillStyle = grad;
          ctx2d.fillRect(0, 0, w, h);
        },
      };
    }

    const vsSrc = `
      attribute vec2 aPos;
      varying vec2 vUv;
      void main() {
        vUv = vec2(aPos.x * 0.5 + 0.5, 0.5 - aPos.y * 0.5);
        gl_Position = vec4(aPos, 0.0, 1.0);
      }
    `;
    const fsSrc = `
      precision mediump float;
      varying vec2 vUv;
      uniform sampler2D uNormal;
      uniform vec2 uLight;
      uniform float uWarmth;
      uniform float uGobo;
      uniform float uRaw;
      uniform float uAspect;
      void main() {
        vec4 nTex = texture2D(uNormal, vUv);
        if (uRaw > 0.5) { gl_FragColor = vec4(nTex.rgb, 1.0); return; }
        vec3 N = normalize(nTex.rgb * 2.0 - 1.0);
        vec3 L = normalize(vec3((uLight.x - (vUv.x * 2.0 - 1.0)) * uAspect, (uLight.y - (1.0 - vUv.y * 2.0)), 0.72));
        vec3 V = vec3(0.0, 0.0, 1.0);
        vec3 H = normalize(L + V);
        float ndl = max(dot(N, L), 0.0);
        float spec = pow(max(dot(N, H), 0.0), 28.0) * 0.62;
        float dist = length(vec2((vUv.x * 2.0 - 1.0 - uLight.x) * uAspect, (1.0 - vUv.y * 2.0 - uLight.y)));
        float atten = 1.0 / (1.0 + dist * dist * 1.1);
        float goboMask = 1.0;
        if (uGobo > 0.5) {
          float slat = sin((vUv.y * 26.0 + vUv.x * 4.5 - uLight.y * 2.0) * 3.14159);
          goboMask = mix(0.28, 1.0, smoothstep(-0.35, 0.45, slat));
        }
        float lightVal = clamp(0.16 + (ndl * 1.32 + spec) * atten * goboMask, 0.0, 1.0);
        vec3 tint = mix(vec3(0.95, 0.96, 1.0), vec3(1.0, 0.86, 0.65), uWarmth);
        gl_FragColor = vec4(mix(vec3(0.02), tint, lightVal), 0.96);
      }
    `;

    function compile(type, src) { const sh = gl.createShader(type); gl.shaderSource(sh, src); gl.compileShader(sh); return sh; }
    const prog = gl.createProgram();
    gl.attachShader(prog, compile(gl.VERTEX_SHADER, vsSrc));
    gl.attachShader(prog, compile(gl.FRAGMENT_SHADER, fsSrc));
    gl.linkProgram(prog);
    gl.useProgram(prog);

    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const aPos = gl.getAttribLocation(prog, "aPos");
    gl.enableVertexAttribArray(aPos);
    gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0);

    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);

    const locs = {
      uLight: gl.getUniformLocation(prog, "uLight"),
      uWarmth: gl.getUniformLocation(prog, "uWarmth"),
      uGobo: gl.getUniformLocation(prog, "uGobo"),
      uRaw: gl.getUniformLocation(prog, "uRaw"),
      uAspect: gl.getUniformLocation(prog, "uAspect"),
    };

    return {
      mode: "webgl",
      ready: false,
      load(url) {
        this.ready = false;
        if (!url) return Promise.resolve(false);
        return new Promise((resolve) => {
          const img = new Image();
          img.onload = () => {
            gl.bindTexture(gl.TEXTURE_2D, tex);
            gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
            gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
            this.ready = true;
            resolve(true);
          };
          img.onerror = () => resolve(false);
          img.src = url;
        });
      },
      render(lightX, lightY, opts) {
        if (!this.ready) return;
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const w = Math.max(1, Math.round(canvas.clientWidth * dpr));
        const h = Math.max(1, Math.round(canvas.clientHeight * dpr));
        if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
        gl.viewport(0, 0, w, h);
        gl.useProgram(prog);
        gl.uniform2f(locs.uLight, lightX, lightY);
        gl.uniform1f(locs.uWarmth, opts.warmth);
        gl.uniform1f(locs.uGobo, opts.gobo ? 1.0 : 0.0);
        gl.uniform1f(locs.uRaw, opts.raw ? 1.0 : 0.0);
        gl.uniform1f(locs.uAspect, w / h);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      },
    };
  }

  function buildTitleNode(cfg) {
    const el = document.createElement("div");
    el.className = "title-sandwich";
    const tag = document.createElement("span");
    tag.className = "plane-tag";
    tag.textContent = "TITLE | EDITABLE";
    const eyebrow = document.createElement("div");
    eyebrow.className = "title-eyebrow";
    eyebrow.textContent = cfg.eyebrow || "NANO BANANA 3 LAYER STUDY";
    const h1 = document.createElement("h1");
    h1.className = "title-main";
    const rule = document.createElement("div");
    rule.className = "title-rule";
    const sub = document.createElement("div");
    sub.className = "title-sub";
    el.append(tag, eyebrow, h1, rule, sub);
    titleMainEl = h1;
    titleSubEl = sub;
    syncTitleText();
    return el;
  }

  function syncTitleText() {
    if (titleMainEl) titleMainEl.textContent = state.titleHeadline || "SILVER GELATIN";
    if (titleSubEl) {
      const yr = state.titleYear ? ` (${state.titleYear})` : "";
      titleSubEl.textContent = `${state.titleCredit || ""}${yr}`;
    }
  }

  function mountLayerStack(pack) {
    els.windowBox.querySelectorAll(".plane-wrap, .title-sandwich").forEach((n) => n.remove());
    els.popoutStage.innerHTML = "";
    planeWraps = [];
    layerImgs = [];

    const ov = Number(pack.overscan) || 0;
    const layers = pack.layers || [];
    const maxSlot = Math.max(0, layers.length - 1);
    state.titleAfterLayer = clamp(state.titleAfterLayer, 0, maxSlot);
    els.titleSlotRange.max = String(maxSlot);
    els.titleSlotRange.value = String(state.titleAfterLayer);
    els.titleSlotVal.textContent = `After L${state.titleAfterLayer}`;

    titleNode = buildTitleNode(pack.titleSandwich || {});
    const vignette = els.windowBox.querySelector(".window-vignette");

    layers.forEach((layer, idx) => {
      const isPop = layerIsPopOut(layer, idx);
      const wrap = document.createElement("div");
      wrap.className = "plane-wrap" + (isPop ? " is-popout-layer" : " is-window-layer");
      if (ov > 0) {
        wrap.classList.add("has-overscan");
        wrap.style.setProperty("--ov", `${(ov * 100).toFixed(2)}%`);
      }
      const tag = document.createElement("span");
      tag.className = "plane-tag";
      const shortLbl = (layer.label || `Layer ${idx}`).split("(")[0].trim().slice(0, 24);
      tag.textContent = isPop ? `L${idx} POP | ${shortLbl}` : `L${idx} | ${shortLbl}`;

      const img = document.createElement("img");
      img.className = "parallax-layer";
      img.alt = layer.label || `Layer ${idx}`;
      img.src = `${pack.baseUrl}/${layer.file}`;

      wrap.append(img, tag);
      if (isPop) {
        els.popoutStage.appendChild(wrap);
      } else {
        els.windowBox.insertBefore(wrap, vignette);
      }
      planeWraps.push(wrap);
      layerImgs.push(img);

      if (idx === state.titleAfterLayer) {
        if (isPop) els.popoutStage.appendChild(titleNode);
        else els.windowBox.insertBefore(titleNode, vignette);
      }
    });

    applyLayerVisibility();
  }

  function applyLayerVisibility() {
    planeWraps.forEach((wrap, idx) => {
      const visible = state.soloIndex !== null ? idx === state.soloIndex : Boolean(state.layerVisibility[idx]);
      wrap.classList.toggle("layer-hidden", !visible);
    });
    if (titleNode) titleNode.style.display = state.titleVisible && state.soloIndex === null ? "flex" : "none";
  }

  function renderFilmstrip() {
    els.filmstrip.innerHTML = "";
    state.packs.forEach((p) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "film-chip" + (state.activePack && state.activePack.packId === p.packId ? " active" : "");
      if (p.thumbUrl) {
        const img = document.createElement("img");
        img.src = p.thumbUrl;
        img.alt = p.displayName || p.packId;
        btn.appendChild(img);
      }
      const meta = document.createElement("div");
      meta.className = "film-chip-meta";
      const t = document.createElement("span");
      t.className = "film-chip-title";
      t.textContent = (p.titleSandwich && p.titleSandwich.title) || p.displayName || p.packId;
      const popCount = (p.layers || []).filter((l, i) => layerIsPopOut(l, i)).length;
      const tags = [];
      const wMode = getPackWeather(p);
      if (wMode) tags.push(WEATHER_META[wMode].tag);
      if ((Number(p.overscan) || 0) > 0) tags.push("SET-PEEK");
      const sub = document.createElement("span");
      sub.className = "film-chip-sub";
      sub.textContent = tags.length
        ? `${p.aspectRatio || ""} | ${tags.join(" + ")}`
        : `${p.aspectRatio || ""} | ${popCount} POP-OUT`;
      meta.append(t, sub);
      btn.appendChild(meta);
      btn.addEventListener("click", () => {
        els.packSelect.value = p.packId;
        selectPack(p.packId);
      });
      els.filmstrip.appendChild(btn);
    });
    if (state.interacted || state.activePack) {
      const activeChip = els.filmstrip.querySelector(".film-chip.active");
      if (activeChip && typeof activeChip.scrollIntoView === "function") {
        activeChip.scrollIntoView({ behavior: state.interacted ? "smooth" : "auto", inline: "center", block: "nearest" });
      }
    }
  }

  function renderLayerInspector(pack) {
    els.layerList.innerHTML = "";
    (pack.layers || []).forEach((layer, idx) => {
      const isPop = layerIsPopOut(layer, idx);
      const row = document.createElement("div");
      row.className = "layer-row" + (state.soloIndex === idx ? " soloed" : "");
      const chk = document.createElement("input");
      chk.type = "checkbox";
      chk.checked = Boolean(state.layerVisibility[idx]);
      chk.addEventListener("change", () => {
        state.soloIndex = null;
        state.layerVisibility[idx] = chk.checked;
        applyLayerVisibility();
        renderLayerInspector(pack);
      });
      const thumb = document.createElement("img");
      thumb.className = "layer-thumb";
      thumb.src = `${pack.baseUrl}/${layer.file}`;
      thumb.alt = `Layer ${idx} thumbnail`;
      const meta = document.createElement("div");
      meta.className = "layer-meta";
      const name = document.createElement("div");
      name.className = "layer-name";
      name.textContent = `L${idx}: ${layer.label}`;
      const sub = document.createElement("div");
      sub.className = "layer-sub";
      const z = typeof layer.zDepth === "number" ? layer.zDepth : -180 + idx * 125;
      sub.textContent = `${isPop ? "BREAKS FRAME" : "IN FRAME"} | z=${z}`;
      meta.append(name, sub);
      const soloBtn = document.createElement("button");
      soloBtn.type = "button";
      soloBtn.className = "solo-btn" + (state.soloIndex === idx ? " active" : "");
      soloBtn.textContent = state.soloIndex === idx ? "UNSOLO" : "SOLO";
      soloBtn.addEventListener("click", () => {
        state.soloIndex = state.soloIndex === idx ? null : idx;
        applyLayerVisibility();
        renderLayerInspector(pack);
      });
      row.append(chk, thumb, meta, soloBtn);
      els.layerList.appendChild(row);
    });
  }

  let toastTimer = null;
  let loadSeq = 0;

  function showToast(msg) {
    if (!els.shareToast) return;
    els.shareToast.textContent = msg;
    els.shareToast.classList.add("show");
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => els.shareToast.classList.remove("show"), 2100);
  }

  function syncUrlState() {
    if (!window.history || !window.history.replaceState) return;
    const params = new URLSearchParams(window.location.search);
    if (state.activePack && state.activePack.packId) params.set("scene", state.activePack.packId);
    if (state.preset) params.set("mode", state.preset);
    if (state.noirEnabled) params.set("spotlight", "1");
    else params.delete("spotlight");
    const qs = params.toString();
    const nextUrl = qs ? `${window.location.pathname}?${qs}` : window.location.pathname;
    window.history.replaceState(null, "", nextUrl);
  }

  function normalizeRelUrl(url) {
    if (!url) return "";
    if (/^(https?:)?\/\//.test(url) || url.startsWith("./") || url.startsWith("data:")) return url;
    if (url.startsWith("/")) return `.${url}`;
    return `./${url}`;
  }

  function waitForLayerDecode(imgs, timeoutMs = 4500) {
    const promises = imgs.map((img) => {
      if (img.complete && img.naturalWidth > 0) {
        return typeof img.decode === "function" ? img.decode().catch(() => {}) : Promise.resolve();
      }
      return new Promise((resolve) => {
        const done = () => {
          img.removeEventListener("load", done);
          img.removeEventListener("error", done);
          resolve();
        };
        img.addEventListener("load", done);
        img.addEventListener("error", done);
      });
    });
    const timer = new Promise((resolve) => setTimeout(resolve, timeoutMs));
    return Promise.race([Promise.all(promises), timer]);
  }

  function updateNoirVisibility() {
    const hasNormal = Boolean(state.activePack && state.activePack.normalMap && noirRenderer && noirRenderer.ready);
    const show = hasNormal && (state.noirEnabled || state.rawNormals) && !state.showOriginalAB;
    els.noirCanvas.classList.toggle("hidden", !show);
    els.noirCanvas.classList.toggle("blend-raw", state.rawNormals);
    els.noirCanvas.classList.toggle("blend-screen", !state.rawNormals);
    els.btnSpotlightQuick.classList.toggle("active", state.noirEnabled);
    els.chkNoirLight.checked = state.noirEnabled;
  }

  async function selectPack(packId, skipUrlSync = false) {
    const pack = state.packs.find((p) => p.packId === packId) || state.packs[0];
    if (!pack) return;
    const seq = ++loadSeq;
    state.activePack = pack;
    state.layerVisibility = (pack.layers || []).map(() => true);
    state.soloIndex = null;

    els.stageFrame.classList.add("is-loading");
    if (els.stageLoader) els.stageLoader.classList.remove("hidden");

    const ts = pack.titleSandwich || {};
    state.titleAfterLayer = typeof ts.afterLayerIndex === "number" ? ts.afterLayerIndex : 1;
    state.titleHeadline = ts.title || pack.displayName || "";
    state.titleCredit = ts.subtitle || "";
    state.titleYear = ts.year || "";
    els.titleHeadlineInput.value = state.titleHeadline;
    els.titleCreditInput.value = state.titleCredit;

    const w = Number(pack.width) || 1280;
    const h = Number(pack.height) || 720;
    els.stageFrame.classList.toggle("is-portrait", h > w);
    fitStageFrame();

    const isLive = pack.mode === "nb3_live";
    const popCount = (pack.layers || []).filter((l, i) => layerIsPopOut(l, i)).length;
    const hasOv = (Number(pack.overscan) || 0) > 0;
    const wMode = getPackWeather(pack);
    const badgeTags = [];
    if (wMode) badgeTags.push(WEATHER_META[wMode].tag);
    if (hasOv) badgeTags.push("SET-PEEK");
    els.packModeBadge.textContent = isLive
      ? badgeTags.length
        ? `${pack.aspectRatio || "HD"} | ${badgeTags.join(" + ")}`
        : `${pack.aspectRatio || "HD"} | ${popCount} POP-OUT`
      : "DEMO";
    els.packModeBadge.classList.toggle("live", isLive);
    els.packNote.textContent = isLive
      ? `${pack.imageSize || ""} native RGBA layers (${popCount} frame-breaking${hasOv ? ", 128% set-peek overscan" : ""}) + 3D normals.`
      : "Offline Art Deco diorama for testing frame-breaking locks.";
    const src = pack.source || {};
    els.captionText.textContent = `${pack.displayName || src.title || ""} | ${src.license || ""}`;
    els.originalOverlay.src = `${pack.baseUrl}/${pack.originalFile}`;

    mountLayerStack(pack);
    renderLayerInspector(pack);
    renderFilmstrip();
    if (!atmosphereEngine) atmosphereEngine = createAtmosphereEngine(els.snowCanvasBg, els.snowCanvasFg);
    updateWeatherVisibility();

    if (!noirRenderer) noirRenderer = createNoirRenderer(els.noirCanvas);
    const decodePromise = waitForLayerDecode(layerImgs);
    const normalPromise = pack.normalMap
      ? noirRenderer.load(`${pack.baseUrl}/${pack.normalMap}`)
      : Promise.resolve(false);

    const [, ok] = await Promise.all([decodePromise, normalPromise]);
    if (seq !== loadSeq) return;

    els.stageFrame.classList.remove("is-loading");
    if (els.stageLoader) els.stageLoader.classList.add("hidden");

    if (pack.normalMap) {
      els.normalStatus.textContent = ok
        ? `Normal map ready (${noirRenderer.mode.toUpperCase()}). Move pointer to sweep light & shadows.`
        : "Failed to load normal map.";
      els.chkNoirLight.disabled = !ok;
      els.chkRawNormals.disabled = !ok;
      els.btnSpotlightQuick.disabled = !ok;
    } else {
      noirRenderer.ready = false;
      els.normalStatus.textContent = "No normal map in this pack.";
      els.chkNoirLight.disabled = true;
      els.chkRawNormals.disabled = true;
      els.btnSpotlightQuick.disabled = true;
    }
    updateNoirVisibility();
    if (!skipUrlSync) syncUrlState();
  }

  function fitStageFrame() {
    if (!els.stageViewport || !els.stageFrame) return;
    const hudOpen = !document.body.classList.contains("hud-collapsed") && window.innerWidth > 980;
    const availW = Math.max(240, els.stageViewport.clientWidth - (hudOpen ? 312 : 0));
    const availH = Math.max(160, els.stageViewport.clientHeight);
    const isNarrow = window.innerWidth <= 680;
    const isShortLandscape = window.innerHeight <= 500;
    const padX = isNarrow ? Math.max(14, availW * 0.065) : Math.max(24, availW * 0.095);
    const padY = isShortLandscape
      ? Math.max(10, availH * 0.06)
      : isNarrow
        ? Math.max(14, availH * 0.075)
        : Math.max(20, availH * 0.095);
    const safeW = Math.max(180, availW - padX * 2);
    const safeH = Math.max(120, availH - padY * 2);

    const pack = state.activePack;
    const ar = pack ? (Number(pack.width) || 1280) / (Number(pack.height) || 720) : 16 / 9;

    let frameW = safeW;
    let frameH = frameW / ar;
    if (frameH > safeH) {
      frameH = safeH;
      frameW = frameH * ar;
    }

    state.frameW = Math.max(160, Math.round(frameW));
    state.frameH = Math.max(120, Math.round(frameH));
    els.stageFrame.style.width = `${state.frameW}px`;
    els.stageFrame.style.height = `${state.frameH}px`;
    applyTransforms();
  }

  function stepTargetT(delta) {
    markInteracted();
    toggleAutoSweep(false);
    const next = clamp(state.targetT + delta, -1, 1);
    const crossedZero =
      Math.abs(state.targetT) > 0.015 &&
      Math.sign(next) !== 0 &&
      Math.sign(next) !== Math.sign(state.targetT);
    state.targetT = crossedZero || Math.abs(next) < 0.04 ? 0 : next;
  }

  function toggleLockState() {
    markInteracted();
    toggleAutoSweep(false);
    state.targetT = Math.abs(state.targetT) < 0.08 ? POP_DEFAULT_T : 0;
  }

  function setPreset(presetName, skipUrlSync = false) {
    state.preset = presetName;
    if (presetName === "deck" && !state.showGuides) {
      state.showGuides = true;
      els.chkGuides.checked = true;
    } else if (presetName === "popout" && state.showGuides) {
      state.showGuides = false;
      els.chkGuides.checked = false;
    }
    document.querySelectorAll(".mini-mode").forEach((b) => {
      b.classList.toggle("active", b.dataset.preset === presetName);
    });
    if (!skipUrlSync) syncUrlState();
  }

  function stepPack(delta) {
    if (!state.packs.length) return;
    const curIdx = state.activePack
      ? state.packs.findIndex((p) => p.packId === state.activePack.packId)
      : 0;
    const nextIdx = (Math.max(0, curIdx) + delta + state.packs.length) % state.packs.length;
    const nextPack = state.packs[nextIdx];
    if (!nextPack) return;
    markInteracted();
    els.packSelect.value = nextPack.packId;
    selectPack(nextPack.packId);
  }

  function toggleAutoSweep(force) {
    state.autoSweep = typeof force === "boolean" ? force : !state.autoSweep;
    const label = state.autoSweep ? "Stop" : "Auto-Sweep";
    els.btnAutoSweep.classList.toggle("active", state.autoSweep);
    els.btnAutoSweep.textContent = label;
    if (els.btnSheetAutoSweep) {
      els.btnSheetAutoSweep.classList.toggle("active", state.autoSweep);
      els.btnSheetAutoSweep.textContent = label;
    }
  }

  function toggleOriginalAB() {
    state.showOriginalAB = !state.showOriginalAB;
    els.btnOriginalAB.classList.toggle("active", state.showOriginalAB);
    if (els.btnSheetOriginalAB) els.btnSheetOriginalAB.classList.toggle("active", state.showOriginalAB);
    els.originalOverlay.classList.toggle("hidden", !state.showOriginalAB);
    updateNoirVisibility();
    updateWeatherVisibility();
  }

  async function handleShare() {
    syncUrlState();
    const url = window.location.href;
    const isCoarse = window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
    if (isCoarse && navigator && typeof navigator.share === "function") {
      try {
        const sceneTitle = (state.activePack && state.activePack.displayName) || "TCM Multiplane Showcase";
        await navigator.share({ title: document.title, text: sceneTitle, url });
        return;
      } catch (err) {
        if (err && err.name === "AbortError") return;
      }
    }
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(url);
        showToast("Share link copied to clipboard");
      } else {
        window.prompt("Copy this showcase link:", url);
      }
    } catch {
      window.prompt("Copy this showcase link:", url);
    }
  }

  function handleDeviceOrientation(e) {
    if (!state.gyroEnabled || state.isDragging || state.isPinching) return;
    if (typeof e.beta !== "number" || typeof e.gamma !== "number") return;
    if (state.gyroBaseBeta === null || state.gyroBaseGamma === null) {
      state.gyroBaseBeta = e.beta;
      state.gyroBaseGamma = e.gamma;
    }
    const relX = clamp((e.gamma - state.gyroBaseGamma) / 26, -1.1, 1.1);
    const relY = clamp(-(e.beta - state.gyroBaseBeta) / 24, -1.1, 1.1);
    state.targetPtrX = relX;
    state.targetPtrY = relY;
  }

  async function toggleGyro() {
    if (!els.btnTiltGyro) return;
    if (state.gyroEnabled) {
      state.gyroEnabled = false;
      state.gyroBaseBeta = null;
      state.gyroBaseGamma = null;
      state.targetPtrX = 0;
      state.targetPtrY = 0;
      els.btnTiltGyro.classList.remove("active");
      showToast("Tilt 3D off");
      return;
    }
    if (typeof window.DeviceOrientationEvent !== "undefined" && typeof window.DeviceOrientationEvent.requestPermission === "function") {
      try {
        const res = await window.DeviceOrientationEvent.requestPermission();
        if (res !== "granted") {
          showToast("Motion permission denied");
          return;
        }
      } catch {
        showToast("Motion permission denied");
        return;
      }
    }
    state.gyroBaseBeta = null;
    state.gyroBaseGamma = null;
    if (!state.gyroBound) {
      window.addEventListener("deviceorientation", handleDeviceOrientation, { passive: true });
      window.addEventListener("orientationchange", () => {
        state.gyroBaseBeta = null;
        state.gyroBaseGamma = null;
      });
      state.gyroBound = true;
    }
    markInteracted();
    state.gyroEnabled = true;
    els.btnTiltGyro.classList.add("active");
    showToast("Tilt phone to explore 3D depth");
  }

  function toggleSpotlight() {
    if (!state.activePack || !state.activePack.normalMap) return;
    state.noirEnabled = !state.noirEnabled;
    updateNoirVisibility();
    syncUrlState();
  }

  function toggleHud(forceCollapse) {
    const collapsed = typeof forceCollapse === "boolean"
      ? els.hudPanel.classList.toggle("collapsed", forceCollapse)
      : els.hudPanel.classList.toggle("collapsed");
    document.body.classList.toggle("hud-collapsed", collapsed);
    if (els.hudBackdrop) els.hudBackdrop.classList.toggle("hidden", collapsed);
    els.btnToggleHud.setAttribute("aria-expanded", String(!collapsed));
    els.btnToggleHud.classList.toggle("active", !collapsed);
    fitStageFrame();
  }

  function applyTransforms() {
    const pack = state.activePack;
    if (!pack) return;
    const layers = pack.layers || [];
    const isPopMode = state.preset === "popout";
    const isDeck = state.preset === "deck";
    const t = smoothDeadzone(state.currentT, 0.022);
    const absT = Math.abs(t);
    const locked = absT === 0;
    const prevLocked = state.wasLocked;
    const lockFactor = smoothstep(0.0, 0.22, absT);
    const ov = Number(pack.overscan) || 0;
    const scaleK = clamp(state.frameW / 920, 0.42, 1.05);
    const maxNonDeckX = state.frameW * (ov > 0 ? 0.24 : 0.20);
    const maxNonDeckY = state.frameH * (ov > 0 ? 0.18 : 0.14);
    state.wasLocked = locked;

    if (locked && !prevLocked && state.interacted && !state.autoSweep) {
      triggerHaptic(8);
    }

    if (ov > 0) {
      if (locked) {
        els.popoutStage.style.clipPath = "inset(0px)";
      } else if (absT > 0.34) {
        els.popoutStage.style.clipPath = "none";
      } else {
        const pad = Math.round(ov * Math.max(state.frameW, state.frameH) * smoothstep(0.0, 0.34, absT) * 1.45);
        els.popoutStage.style.clipPath = `inset(${-pad}px)`;
      }
    } else {
      els.popoutStage.style.clipPath = "";
    }

    els.stageFrame.classList.toggle("locked", locked);
    els.stageFrame.classList.toggle("mode-popout", isPopMode);
    els.stageFrame.classList.toggle("deck-exploded", isDeck && !locked);
    els.windowBox.classList.toggle("allow-overflow", isDeck && !locked);
    els.lockPill.classList.toggle("locked", locked);
    const lockLabel = locked ? "Pop-Out" : "Lock 1:1";
    els.btnSnapLock.classList.toggle("active", locked);
    els.btnSnapLock.textContent = lockLabel;
    if (els.btnSheetSnapLock) {
      els.btnSheetSnapLock.classList.toggle("active", locked);
      els.btnSheetSnapLock.textContent = lockLabel;
    }

    const compact = window.innerWidth <= 680;
    if (locked) {
      els.lockText.textContent = compact ? "0.00 | LOCK" : "0.00 | LOCKED 1:1";
    } else if (isPopMode) {
      els.lockText.textContent = `${t >= 0 ? "+" : ""}${t.toFixed(2)} | ${compact ? "POP" : "POP-OUT 3D"}`;
    } else if (isDeck) {
      els.lockText.textContent = `${t >= 0 ? "+" : ""}${t.toFixed(2)} | ${compact ? "DECK" : "3D DECK"}`;
    } else {
      els.lockText.textContent = `${t >= 0 ? "+" : ""}${t.toFixed(2)} | ${compact ? "SPLIT" : "SEPARATED"}`;
    }

    if (!state.isScrubbing) {
      els.tScrubber.value = String(clamp(locked ? 0 : state.currentT, -1, 1).toFixed(3));
    }

    if (locked) {
      els.stageFrame.style.transform = "none";
    } else if (isDeck) {
      const rotY = (-22 * t + state.pointerX * 5.5 * lockFactor) * Math.min(1.15, state.spread);
      const rotX = (9 * absT - state.pointerY * 3.8 * lockFactor) * Math.min(1.15, state.spread);
      els.stageFrame.style.transform = `scale(${(1 - 0.12 * absT).toFixed(4)}) rotateX(${rotX.toFixed(2)}deg) rotateY(${rotY.toFixed(2)}deg)`;
    } else if (isPopMode) {
      const rotY = (state.pointerX * (4.6 + 6.8 * absT) - t * 5.5) * lockFactor;
      const rotX = (-state.pointerY * (3.6 + 4.2 * absT) + absT * 3.2) * lockFactor;
      els.stageFrame.style.transform = `scale(${(1 - 0.04 * absT).toFixed(4)}) rotateX(${rotX.toFixed(2)}deg) rotateY(${rotY.toFixed(2)}deg)`;
    } else {
      els.stageFrame.style.transform = `rotateX(${(-state.pointerY * 2.2 * lockFactor).toFixed(2)}deg) rotateY(${(state.pointerX * 2.8 * lockFactor).toFixed(2)}deg)`;
    }

    const shX = state.noirEnabled ? -state.pointerX * 24 : -state.pointerX * 11;
    const shY = state.noirEnabled ? state.pointerY * 18 + 10 : 16;

    layers.forEach((layer, idx) => {
      const wrap = planeWraps[idx];
      const img = layerImgs[idx];
      if (!wrap || !img) return;
      const vec = layer.vector || { vx: 0, vy: 0, scale: 0, rot: 0 };
      const isPop = layerIsPopOut(layer, idx);
      const zBase = typeof layer.zDepth === "number" ? layer.zDepth : -180 + idx * 125;
      const popScale = typeof layer.popScale === "number" ? layer.popScale : isPop ? 0.1 : 0;
      const popShift = layer.popShift || { x: 0, y: 0 };
      const ptrDepth = typeof layer.pointerDepth === "number" ? layer.pointerDepth : idx * 12;

      wrap.classList.toggle("deck-card", state.showGuides && !locked && (isDeck || isPopMode || state.preset === "opposing"));

      if (locked) {
        wrap.style.transform = "translate3d(0px, 0px, 0px) scale(1) rotate(0deg)";
        img.style.filter = state.noirEnabled && idx > 0
          ? `drop-shadow(${shX.toFixed(1)}px ${shY.toFixed(1)}px 20px rgba(0,0,0,0.68))`
          : "";
        return;
      }

      let tx = 0, ty = 0, tz = 0, sc = 1, rot = 0;
      if (isPopMode) {
        tx = (popShift.x * t * state.spread + state.pointerX * ptrDepth * 0.42 * lockFactor) * scaleK;
        ty = (popShift.y * t * state.spread - state.pointerY * ptrDepth * 0.34 * lockFactor) * scaleK;
        tz = zBase * absT * state.spread * 0.78 * scaleK;
        sc = 1 + popScale * absT * state.spread * 0.92;
        rot = isPop ? (vec.rot || 0) * 0.38 * t * state.spread : 0;
      } else if (isDeck) {
        tz = zBase * absT * state.spread * scaleK;
        tx = (vec.vx || 0) * 0.42 * t * state.spread * scaleK;
        ty = (vec.vy || 0) * 0.32 * t * state.spread * scaleK;
        sc = 1 + (isPop ? popScale * 0.35 * absT : 0);
      } else if (state.preset === "opposing") {
        tx = (vec.vx || 0) * t * state.spread * scaleK;
        ty = (vec.vy || 0) * t * state.spread * scaleK;
        sc = 1 + (isPop ? popScale * 0.48 : Math.max(0, vec.scale || 0)) * absT * state.spread;
        rot = (vec.rot || 0) * t * state.spread;
      } else {
        ty = (layer.vertical || 0) * t * state.spread * scaleK;
        sc = 1 + Math.max(0, vec.scale || 0) * 0.5 * absT * state.spread;
      }

      if (!isDeck) {
        tx = clamp(tx, -maxNonDeckX, maxNonDeckX);
        ty = clamp(ty, -maxNonDeckY, maxNonDeckY);
      }

      // Edge-gap guard: real overscan scenes counter-glide naturally at sc=1; non-overscan overscales safely
      if (idx === 0 && !isDeck) {
        if (ov > 0) {
          const maxBgX = state.frameW * ov * 0.82;
          const maxBgY = state.frameH * ov * 0.82;
          tx = clamp(tx - state.pointerX * state.frameW * ov * 0.48 * lockFactor, -maxBgX, maxBgX);
          ty = clamp(ty + state.pointerY * state.frameH * ov * 0.42 * lockFactor, -maxBgY, maxBgY);
          sc = 1;
          rot = 0;
        } else {
          tx = clamp(tx, -state.frameW * 0.032, state.frameW * 0.032);
          ty = clamp(ty, -state.frameH * 0.028, state.frameH * 0.028);
          const minBgScale =
            1 +
            (Math.abs(tx) * 2.25) / Math.max(1, state.frameW) +
            (Math.abs(ty) * 2.25) / Math.max(1, state.frameH);
          sc = Math.max(minBgScale, 1 + Math.max(0, popScale) * absT);
          rot = 0;
        }
      }

      wrap.style.transform = `translate3d(${tx.toFixed(2)}px, ${ty.toFixed(2)}px, ${tz.toFixed(2)}px) scale(${sc.toFixed(4)}) rotate(${rot.toFixed(2)}deg)`;
      const blur = isPop ? 32 : 20;
      const baseAlpha = isPop ? 0.72 : state.noirEnabled ? 0.68 : 0.38;
      const alpha = (baseAlpha * (state.noirEnabled ? 1 : lockFactor)).toFixed(3);
      img.style.filter = idx > 0
        ? `drop-shadow(${shX.toFixed(1)}px ${shY.toFixed(1)}px ${blur}px rgba(0,0,0,${alpha}))`
        : "";
    });

    if (titleNode) {
      titleNode.classList.toggle("deck-card", state.showGuides && !locked);
      if (locked) {
        titleNode.style.transform = "translate3d(0px, 0px, 0px) scale(1)";
      } else if (isPopMode) {
        const tx = clamp((-18 * t * state.spread - state.pointerX * 11 * lockFactor) * scaleK, -maxNonDeckX, maxNonDeckX);
        const ty = clamp((-10 * absT + state.pointerY * 8 * lockFactor) * scaleK, -maxNonDeckY, maxNonDeckY);
        const tz = (44 * absT + 10) * state.spread * scaleK;
        titleNode.style.transform = `translate3d(${tx.toFixed(2)}px, ${ty.toFixed(2)}px, ${tz.toFixed(2)}px) scale(${(1 + 0.035 * absT).toFixed(4)})`;
      } else if (isDeck) {
        const afterL = layers[state.titleAfterLayer];
        const nextL = layers[Math.min(layers.length - 1, state.titleAfterLayer + 1)];
        const zA = afterL && typeof afterL.zDepth === "number" ? afterL.zDepth : -60;
        const zB = nextL && typeof nextL.zDepth === "number" ? nextL.zDepth : 80;
        titleNode.style.transform = `translate3d(${(-16 * t * state.spread * scaleK).toFixed(2)}px, ${(-10 * scaleK).toFixed(2)}px, ${(((zA + zB) * 0.5 + 14) * absT * state.spread * scaleK).toFixed(2)}px)`;
      } else if (state.preset === "opposing") {
        titleNode.style.transform = `translate3d(${((state.titleAfterLayer % 2 === 0 ? 18 : -18) * t * state.spread * scaleK).toFixed(2)}px, ${(-22 * t * state.spread * scaleK).toFixed(2)}px, 0px)`;
      } else {
        titleNode.style.transform = `translate3d(0px, ${(-34 * t * state.spread * scaleK).toFixed(2)}px, 0px)`;
      }
    }

    if (noirRenderer && noirRenderer.ready && (state.noirEnabled || state.rawNormals) && !state.showOriginalAB) {
      noirRenderer.render(state.pointerX, state.pointerY, { warmth: state.lightWarmth, gobo: state.goboEnabled, raw: state.rawNormals });
    }
  }

  function tick(now) {
    const dt = state.lastFrameTime ? Math.min(0.045, (now - state.lastFrameTime) / 1000) : 0.016;
    state.lastFrameTime = now;
    if (state.autoSweep) {
      state.sweepPhase += dt * 0.65;
      const s = Math.sin(state.sweepPhase);
      state.targetT = Math.sign(s) * Math.pow(Math.abs(s), 1.32) * 0.88;
    }

    const k = 115, c = 19.5;
    state.velT += ((state.targetT - state.currentT) * k - state.velT * c) * dt;
    state.currentT += state.velT * dt;
    if (Math.abs(state.targetT - state.currentT) < 0.0008 && Math.abs(state.velT) < 0.004) {
      state.currentT = state.targetT;
      state.velT = 0;
    }

    const pk = 92, pc = 17;
    state.velPtrX += ((state.targetPtrX - state.pointerX) * pk - state.velPtrX * pc) * dt;
    state.velPtrY += ((state.targetPtrY - state.pointerY) * pk - state.velPtrY * pc) * dt;
    state.pointerX += state.velPtrX * dt;
    state.pointerY += state.velPtrY * dt;

    applyTransforms();
    const activeWeather = getPackWeather(state.activePack);
    if (atmosphereEngine && activeWeather && state.snowEnabled && !state.showOriginalAB) {
      atmosphereEngine.stepAndRender(activeWeather, dt, state.pointerX, state.pointerY, state.currentT, state.noirEnabled);
    }
    requestAnimationFrame(tick);
  }

  function handleWheel(e) {
    if (e.target && e.target.closest && e.target.closest(".hud-panel, .filmstrip")) return;
    e.preventDefault();
    markInteracted();
    toggleAutoSweep(false);

    let dy = e.deltaY;
    let dx = e.deltaX;
    if (e.deltaMode === 1) {
      dy *= 28;
      dx *= 28;
    } else if (e.deltaMode === 2) {
      dy *= 320;
      dx *= 320;
    }
    const rawDelta = Math.abs(dy) >= Math.abs(dx) ? dy : dx;
    const clampedDelta = clamp(rawDelta, -120, 120);
    const step = clampedDelta / 560;
    if (Math.abs(step) < 0.0005) return;

    const now = performance.now();
    if (now < state.wheelDetentUntil && Math.abs(step) < 0.09) {
      state.targetT = 0;
      return;
    }

    const next = clamp(state.targetT + step, -1, 1);
    const crossedZero =
      Math.abs(state.targetT) > 0.015 &&
      Math.sign(next) !== 0 &&
      Math.sign(next) !== Math.sign(state.targetT);
    if (crossedZero || Math.abs(next) < WHEEL_DETENT_RADIUS) {
      state.targetT = 0;
      state.wheelDetentUntil = now + WHEEL_DETENT_MS;
    } else {
      state.targetT = next;
    }
  }

  function bindEvents() {
    window.addEventListener("resize", fitStageFrame);
    window.addEventListener("wheel", handleWheel, { passive: false });

    if (typeof ResizeObserver === "function" && els.stageViewport) {
      const ro = new ResizeObserver(() => fitStageFrame());
      ro.observe(els.stageViewport);
    }

    if (els.btnTiltGyro && typeof window.DeviceOrientationEvent !== "undefined") {
      const isTouchOrMobile = (window.matchMedia && window.matchMedia("(pointer: coarse)").matches) || window.innerWidth <= 768;
      if (isTouchOrMobile) {
        els.btnTiltGyro.classList.remove("hidden");
        els.btnTiltGyro.addEventListener("click", toggleGyro);
      }
    }

    function getPinchDistance() {
      const pts = Array.from(state.activePointers.values());
      if (pts.length < 2) return 0;
      return Math.hypot(pts[1].x - pts[0].x, pts[1].y - pts[0].y);
    }

    els.stageViewport.addEventListener("pointermove", (e) => {
      if (state.activePointers.has(e.pointerId)) {
        state.activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      }
      if (state.isPinching && state.activePointers.size >= 2) {
        const dist = getPinchDistance();
        if (state.pinchStartDist > 12 && dist > 0) {
          state.spread = clamp(state.pinchStartSpread * (dist / state.pinchStartDist), 0.3, 1.8);
          els.spreadRange.value = String(state.spread.toFixed(2));
          els.spreadVal.textContent = `${state.spread.toFixed(2)}x`;
        }
        return;
      }
      const rect = els.stageFrame.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      if (!state.gyroEnabled || e.pointerType !== "touch" || state.isDragging) {
        state.targetPtrX = clamp(((e.clientX - rect.left) / rect.width) * 2 - 1, -1.2, 1.2);
        state.targetPtrY = clamp(1 - ((e.clientY - rect.top) / rect.height) * 2, -1.2, 1.2);
      }
      if (state.isDragging) {
        const dx = e.clientX - state.dragStartX;
        const dy = e.clientY - state.dragStartY;
        if (Math.hypot(dx, dy) > 6) {
          state.dragMoved = true;
          markInteracted();
          toggleAutoSweep(false);
          const denom = e.pointerType === "touch"
            ? Math.max(145, state.frameW * 0.56)
            : Math.max(170, state.frameW * 0.44);
          const raw = clamp(
            state.dragStartT + (dx - dy * 0.35) / denom,
            -1,
            1
          );
          state.targetT = Math.abs(raw) < 0.055 ? 0 : raw;
        }
      }
    });

    els.stageViewport.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 && e.pointerType === "mouse") return;
      if (e.target.closest(".filmstrip, .bottom-strip, .hud-panel, .topbar")) return;
      state.activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (typeof els.stageViewport.setPointerCapture === "function") {
        try { els.stageViewport.setPointerCapture(e.pointerId); } catch {}
      }
      if (state.activePointers.size === 2) {
        state.isPinching = true;
        state.isDragging = false;
        state.dragMoved = true;
        state.pinchStartDist = getPinchDistance();
        state.pinchStartSpread = state.spread;
        markInteracted();
        return;
      }
      if (state.activePointers.size === 1) {
        state.isDragging = true;
        state.dragMoved = false;
        state.dragStartX = e.clientX;
        state.dragStartY = e.clientY;
        state.dragStartT = state.targetT;
      }
    });

    const finishDrag = (e) => {
      if (state.isScrubbing) state.isScrubbing = false;
      if (e && typeof e.pointerId === "number") {
        state.activePointers.delete(e.pointerId);
        if (typeof els.stageViewport.releasePointerCapture === "function") {
          try { els.stageViewport.releasePointerCapture(e.pointerId); } catch {}
        }
      }
      if (state.isPinching) {
        if (state.activePointers.size < 2) state.isPinching = false;
        if (state.activePointers.size === 0 && e && e.pointerType === "touch" && !state.gyroEnabled && !state.noirEnabled) {
          state.targetPtrX = 0;
          state.targetPtrY = 0;
        }
        return;
      }
      if (!state.isDragging) return;
      state.isDragging = false;
      if (!state.dragMoved) {
        toggleLockState();
      } else if (Math.abs(state.targetT) < MAGNET_RADIUS) {
        state.targetT = 0;
      }
      if (e && e.pointerType === "touch" && state.activePointers.size === 0 && !state.gyroEnabled && !state.noirEnabled) {
        state.targetPtrX = 0;
        state.targetPtrY = 0;
      }
    };

    window.addEventListener("pointerup", finishDrag);
    window.addEventListener("pointercancel", finishDrag);

    if (els.hudBackdrop) {
      els.hudBackdrop.addEventListener("click", () => toggleHud(true));
    }

    const hudHeader = els.hudPanel.querySelector(".hud-header");
    const sheetHandles = [els.sheetGrabber, hudHeader].filter(Boolean);
    sheetHandles.forEach((handle) => {
      handle.addEventListener("touchstart", (e) => {
        if (window.innerWidth > 768 || !e.touches || !e.touches[0]) return;
        state.sheetDragStartY = e.touches[0].clientY;
      }, { passive: true });
      handle.addEventListener("touchmove", (e) => {
        if (state.sheetDragStartY === null || !e.touches || !e.touches[0]) return;
        const dy = e.touches[0].clientY - state.sheetDragStartY;
        if (dy > 56) {
          state.sheetDragStartY = null;
          toggleHud(true);
        }
      }, { passive: true });
      handle.addEventListener("touchend", () => {
        state.sheetDragStartY = null;
      }, { passive: true });
    });

    els.tScrubber.addEventListener("pointerdown", () => { state.isScrubbing = true; });
    els.tScrubber.addEventListener("input", () => {
      markInteracted();
      toggleAutoSweep(false);
      const val = parseFloat(els.tScrubber.value);
      state.targetT = Math.abs(val) < 0.055 ? 0 : val;
    });

    els.lockPill.addEventListener("click", toggleLockState);
    if (els.btnStepBack) els.btnStepBack.addEventListener("click", () => stepTargetT(-0.08));
    if (els.btnStepFwd) els.btnStepFwd.addEventListener("click", () => stepTargetT(0.08));
    if (els.btnZeroAlign) {
      els.btnZeroAlign.addEventListener("click", () => {
        markInteracted();
        toggleAutoSweep(false);
        state.targetT = 0;
      });
    }

    els.btnSpotlightQuick.addEventListener("click", toggleSpotlight);
    els.btnAutoSweep.addEventListener("click", () => { markInteracted(); toggleAutoSweep(); });
    els.btnSnapLock.addEventListener("click", toggleLockState);
    els.btnOriginalAB.addEventListener("click", toggleOriginalAB);
    if (els.btnShare) els.btnShare.addEventListener("click", handleShare);

    if (els.btnSheetAutoSweep) els.btnSheetAutoSweep.addEventListener("click", () => { markInteracted(); toggleAutoSweep(); });
    if (els.btnSheetOriginalAB) els.btnSheetOriginalAB.addEventListener("click", toggleOriginalAB);
    if (els.btnSheetSnapLock) els.btnSheetSnapLock.addEventListener("click", toggleLockState);
    if (els.btnSheetShare) els.btnSheetShare.addEventListener("click", handleShare);

    window.addEventListener("keydown", (e) => {
      if (e.target && ["INPUT", "SELECT", "TEXTAREA"].includes(e.target.tagName)) return;
      const k = e.key.toLowerCase();
      if (e.code === "Space") {
        e.preventDefault();
        toggleLockState();
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        stepTargetT(e.shiftKey ? -0.015 : -0.06);
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        stepTargetT(e.shiftKey ? 0.015 : 0.06);
      } else if (e.key === "0") {
        markInteracted();
        toggleAutoSweep(false);
        state.targetT = 0;
      } else if (k === "a") {
        toggleOriginalAB();
      } else if (k === "l") {
        toggleSpotlight();
      } else if (k === "h" || k === "c") {
        toggleHud();
      } else if (k === "1") {
        setPreset("popout");
      } else if (k === "2") {
        setPreset("deck");
      } else if (k === "3") {
        setPreset("opposing");
      } else if (k === "4") {
        setPreset("vertical");
      } else if (e.key === "[" || e.key === ",") {
        e.preventDefault();
        stepPack(-1);
      } else if (e.key === "]" || e.key === ".") {
        e.preventDefault();
        stepPack(1);
      } else if (k === "w") {
        const wMode = getPackWeather(state.activePack);
        if (wMode) {
          state.snowEnabled = !state.snowEnabled;
          updateWeatherVisibility();
          showToast(`${WEATHER_META[wMode].tag} ${state.snowEnabled ? "on" : "off"}`);
        }
      } else if (k === "g") {
        state.showGuides = !state.showGuides;
        els.chkGuides.checked = state.showGuides;
      } else if (k === "s") {
        markInteracted();
        toggleAutoSweep();
      }
    });

    els.btnToggleHud.addEventListener("click", () => toggleHud());
    els.btnCloseHud.addEventListener("click", () => toggleHud(true));
    els.packSelect.addEventListener("change", () => selectPack(els.packSelect.value));
    document.querySelectorAll(".mini-mode").forEach((btn) => {
      btn.addEventListener("click", () => { markInteracted(); setPreset(btn.dataset.preset || "popout"); });
    });

    els.spreadRange.addEventListener("input", () => {
      state.spread = parseFloat(els.spreadRange.value);
      els.spreadVal.textContent = `${state.spread.toFixed(2)}x`;
    });
    els.chkGuides.addEventListener("change", () => { state.showGuides = els.chkGuides.checked; });
    if (els.chkSnow) {
      els.chkSnow.addEventListener("change", () => {
        state.snowEnabled = els.chkSnow.checked;
        updateWeatherVisibility();
      });
    }
    els.chkTitleVisible.addEventListener("change", () => { state.titleVisible = els.chkTitleVisible.checked; applyLayerVisibility(); });
    els.titleHeadlineInput.addEventListener("input", () => { state.titleHeadline = els.titleHeadlineInput.value; syncTitleText(); });
    els.titleCreditInput.addEventListener("input", () => { state.titleCredit = els.titleCreditInput.value; syncTitleText(); });
    els.titleSlotRange.addEventListener("input", () => {
      state.titleAfterLayer = parseInt(els.titleSlotRange.value, 10) || 0;
      els.titleSlotVal.textContent = `After L${state.titleAfterLayer}`;
      if (state.activePack) mountLayerStack(state.activePack);
    });
    els.chkNoirLight.addEventListener("change", () => { state.noirEnabled = els.chkNoirLight.checked; updateNoirVisibility(); });
    els.chkGobo.addEventListener("change", () => { state.goboEnabled = els.chkGobo.checked; });
    els.chkRawNormals.addEventListener("change", () => { state.rawNormals = els.chkRawNormals.checked; updateNoirVisibility(); });
    els.lightWarmthRange.addEventListener("input", () => {
      state.lightWarmth = parseFloat(els.lightWarmthRange.value);
      els.lightWarmthVal.textContent = `${Math.round(state.lightWarmth * 100)}%`;
    });
    els.chkChecker.addEventListener("change", () => {
      state.showChecker = els.chkChecker.checked;
      els.checkerBg.classList.toggle("hidden", !state.showChecker);
    });
  }

  async function loadPackIndex() {
    // 1. Static-first (Cloudflare Workers Static Assets & GitHub Pages)
    try {
      const r = await fetch("./assets/packs.json", { cache: "no-store" });
      if (r.ok) {
        const d = await r.json();
        if (Array.isArray(d.packs) && d.packs.length) return d;
      }
    } catch {
      // Fall through to local Python server API
    }
    // 2. Local server.py fallback
    const resp = await fetch("/api/packs", { cache: "no-store" });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    return resp.json();
  }

  async function init() {
    bindEvents();
    const params = new URLSearchParams(window.location.search);
    const reqScene = params.get("scene");
    const reqMode = params.get("mode");
    const reqSpot = params.get("spotlight") === "1";

    if (reqMode && ["popout", "deck", "opposing", "vertical"].includes(reqMode)) {
      setPreset(reqMode, true);
    }
    if (reqSpot) state.noirEnabled = true;

    try {
      const data = await loadPackIndex();
      state.packs = (data.packs || []).map((p) => ({
        ...p,
        baseUrl: normalizeRelUrl(p.baseUrl),
        thumbUrl: normalizeRelUrl(p.thumbUrl),
      }));
      els.packSelect.innerHTML = "";
      state.packs.forEach((p) => {
        const opt = document.createElement("option");
        opt.value = p.packId;
        opt.textContent = p.displayName || p.packId;
        els.packSelect.appendChild(opt);
      });

      const matchedScene = reqScene && state.packs.find((p) => p.packId === reqScene);
      const defaultId = matchedScene
        ? matchedScene.packId
        : (data.activeDefault || (state.packs[0] && state.packs[0].packId));
      if (defaultId) {
        els.packSelect.value = defaultId;
        await selectPack(defaultId, true);
      }
      fitStageFrame();
      state.targetT = POP_DEFAULT_T;
      state.currentT = POP_DEFAULT_T;
      applyTransforms();
    } catch (err) {
      els.captionText.textContent = `Failed to load packs: ${err.message}.`;
    }
    requestAnimationFrame(tick);
  }

  init();
})();
