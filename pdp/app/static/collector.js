(function (global) {
  "use strict";

  if (global.__mwCollectorInitialized) {
    return;
  }
  global.__mwCollectorInitialized = true;

  var MAX_PTR_SAMPLES = 256;
  var MAX_TS_SAMPLES = 256;
  var PAUSE_THRESHOLD_MS = 200;
  var ANGLE_BINS = 8;
  var FLUSH_INTERVAL_MS = 5000;
  var MIN_PERIODIC_DWELL_MS = 1000;
  var TELEMETRY_URL = "/_mw/api/v1/telemetry";
  var SESSION_INIT_URL = "/_mw/api/v1/session/init";

  var startTs = (global.performance && typeof global.performance.now === "function")
    ? global.performance.now()
    : Date.now();
  var windowStartTs = startTs;

  var ptrSamples = [];
  var allTimestamps = [];
  var keyTimestamps = [];
  var scrollCount = 0;
  var evtCount = 0;
  var initAttempted = false;
  var flushing = false;

  function nowMs() {
    return (global.performance && typeof global.performance.now === "function")
      ? global.performance.now()
      : Date.now();
  }

  function clamp(val, minVal, maxVal) {
    if (typeof val !== "number" || !isFinite(val)) {
      return minVal;
    }
    return Math.min(maxVal, Math.max(minVal, val));
  }

  function variance(arr) {
    if (arr.length < 2) {
      return 0.0;
    }
    var sum = 0.0;
    for (var i = 0; i < arr.length; i++) {
      sum += arr[i];
    }
    var mean = sum / arr.length;
    var sq = 0.0;
    for (var j = 0; j < arr.length; j++) {
      var d = arr[j] - mean;
      sq += d * d;
    }
    return sq / arr.length;
  }

  function pushBounded(arr, item, maxLen) {
    if (arr.length >= maxLen) {
      arr.shift();
    }
    arr.push(item);
  }

  function recordEventTs(ts) {
    evtCount += 1;
    pushBounded(allTimestamps, ts, MAX_TS_SAMPLES);
  }

  function onPointerMove(ev) {
    if (!ev || typeof ev.clientX !== "number" || typeof ev.clientY !== "number") {
      return;
    }
    var ts = nowMs();
    recordEventTs(ts);
    pushBounded(ptrSamples, { x: ev.clientX, y: ev.clientY, t: ts }, MAX_PTR_SAMPLES);
  }

  function onKeyDown() {
    // Capture timing only; never read key names, key codes, or input values.
    var ts = nowMs();
    recordEventTs(ts);
    pushBounded(keyTimestamps, ts, MAX_TS_SAMPLES);
  }

  function onScroll() {
    var ts = nowMs();
    scrollCount += 1;
    recordEventTs(ts);
  }

  function computeSummary() {
    var cur = nowMs();
    var windowMs = Math.max(1, Math.min(3600000, Math.round(cur - windowStartTs)));
    var dwellMs = Math.max(0, Math.min(3600000, Math.round(cur - startTs)));

    var speeds = [];
    for (var i = 1; i < ptrSamples.length; i++) {
      var dt = ptrSamples[i].t - ptrSamples[i - 1].t;
      if (dt > 0) {
        var dx = ptrSamples[i].x - ptrSamples[i - 1].x;
        var dy = ptrSamples[i].y - ptrSamples[i - 1].y;
        speeds.push(Math.sqrt(dx * dx + dy * dy) / dt);
      }
    }
    var velVar = clamp(variance(speeds), 0.0, 100.0);

    var binCounts = new Array(ANGLE_BINS);
    for (var b = 0; b < ANGLE_BINS; b++) {
      binCounts[b] = 0;
    }
    var angleTotal = 0;
    for (var k = 2; k < ptrSamples.length; k++) {
      var dx1 = ptrSamples[k - 1].x - ptrSamples[k - 2].x;
      var dy1 = ptrSamples[k - 1].y - ptrSamples[k - 2].y;
      var dx2 = ptrSamples[k].x - ptrSamples[k - 1].x;
      var dy2 = ptrSamples[k].y - ptrSamples[k - 1].y;
      if ((dx1 !== 0 || dy1 !== 0) && (dx2 !== 0 || dy2 !== 0)) {
        var dTheta = Math.atan2(dy2, dx2) - Math.atan2(dy1, dx1);
        while (dTheta < 0) {
          dTheta += 2 * Math.PI;
        }
        while (dTheta >= 2 * Math.PI) {
          dTheta -= 2 * Math.PI;
        }
        var bin = Math.min(ANGLE_BINS - 1, Math.floor((dTheta / (2 * Math.PI)) * ANGLE_BINS));
        binCounts[bin] += 1;
        angleTotal += 1;
      }
    }
    var curvEnt = 0.0;
    if (angleTotal > 0) {
      for (var c = 0; c < ANGLE_BINS; c++) {
        if (binCounts[c] > 0) {
          var p = binCounts[c] / angleTotal;
          curvEnt -= p * (Math.log(p) / Math.LN2);
        }
      }
    }
    curvEnt = clamp(curvEnt, 0.0, 3.0);

    var pauses = 0;
    var gapCount = Math.max(0, allTimestamps.length - 1);
    for (var g = 1; g < allTimestamps.length; g++) {
      if ((allTimestamps[g] - allTimestamps[g - 1]) > PAUSE_THRESHOLD_MS) {
        pauses += 1;
      }
    }
    var pauseRatio = gapCount > 0 ? clamp(pauses / gapCount, 0.0, 1.0) : 0.0;

    var scrollCadence = clamp(scrollCount / Math.max(windowMs / 1000.0, 0.1), 0.0, 200.0);

    var keyIntervals = [];
    for (var m = 1; m < keyTimestamps.length; m++) {
      var kdt = keyTimestamps[m] - keyTimestamps[m - 1];
      if (kdt >= 0) {
        keyIntervals.push(kdt);
      }
    }
    var keyIntVar = clamp(variance(keyIntervals), 0.0, 10000000.0);

    return {
      window_ms: windowMs,
      summary: {
        vel_var: Number(velVar.toFixed(6)),
        curv_ent: Number(curvEnt.toFixed(6)),
        pause_ratio: Number(pauseRatio.toFixed(6)),
        scroll_cadence: Number(scrollCadence.toFixed(6)),
        key_int_var: Number(keyIntVar.toFixed(6)),
        evt_count: Math.max(0, Math.min(10000, Math.round(evtCount))),
        dwell_ms: dwellMs
      }
    };
  }

  function resetWindow() {
    // Discard raw in-memory buffers immediately after summary computation.
    ptrSamples = [];
    allTimestamps = [];
    keyTimestamps = [];
    scrollCount = 0;
    evtCount = 0;
    windowStartTs = nowMs();
  }

  function postTelemetry(useBeacon) {
    if (evtCount < 1 || flushing) {
      return;
    }
    var payload = computeSummary();
    resetWindow();
    var bodyStr = JSON.stringify(payload);

    if (useBeacon && global.navigator && typeof global.navigator.sendBeacon === "function") {
      try {
        var blob = new Blob([bodyStr], { type: "application/json" });
        if (global.navigator.sendBeacon(TELEMETRY_URL, blob)) {
          return;
        }
      } catch (_e) {
        // Fall through to keepalive fetch
      }
    }

    if (typeof global.fetch !== "function") {
      return;
    }

    flushing = true;
    try {
      global.fetch(TELEMETRY_URL, {
        method: "POST",
        credentials: "same-origin",
        keepalive: Boolean(useBeacon),
        headers: { "Content-Type": "application/json" },
        body: bodyStr
      }).then(function (res) {
        if (res && res.status === 401 && !initAttempted) {
          initAttempted = true;
          return global.fetch(SESSION_INIT_URL, {
            method: "POST",
            credentials: "same-origin"
          }).then(function (initRes) {
            if (initRes && initRes.ok) {
              return global.fetch(TELEMETRY_URL, {
                method: "POST",
                credentials: "same-origin",
                headers: { "Content-Type": "application/json" },
                body: bodyStr
              });
            }
          });
        }
      }).catch(function () {
        // Never disrupt page behaviour on telemetry failure.
      }).finally(function () {
        flushing = false;
      });
    } catch (_err) {
      flushing = false;
    }
  }

  var doc = global.document;
  if (doc && typeof doc.addEventListener === "function") {
    doc.addEventListener("pointermove", onPointerMove, { passive: true });
    doc.addEventListener("keydown", onKeyDown, { passive: true });
    doc.addEventListener("scroll", onScroll, { passive: true });
    doc.addEventListener("submit", function (ev) {
      postTelemetry(true);
      try {
        var form = ev && ev.target;
        if (form && typeof form.querySelector === "function") {
          var hp = form.querySelector("input[name='_mw_hp_field']");
          if (hp && typeof hp.value === "string" && hp.value.length > 0) {
            var trapUrl = "/_mw/api/v1/trap/hp_field_shadow";
            if (global.navigator && typeof global.navigator.sendBeacon === "function") {
              global.navigator.sendBeacon(trapUrl, "");
            } else if (typeof global.fetch === "function") {
              global.fetch(trapUrl, { method: "POST", credentials: "same-origin", keepalive: true }).catch(function () {});
            }
          }
        }
      } catch (_hpErr) {
        // Never disrupt form submission.
      }
    }, { passive: true });
    doc.addEventListener("visibilitychange", function () {
      if (doc.visibilityState === "hidden") {
        postTelemetry(true);
      }
    }, { passive: true });
  }

  if (typeof global.setInterval === "function") {
    global.setInterval(function () {
      if (evtCount >= 1 && (nowMs() - startTs) >= MIN_PERIODIC_DWELL_MS) {
        postTelemetry(false);
      }
    }, FLUSH_INTERVAL_MS);
  }
})(typeof window !== "undefined" ? window : globalThis);
