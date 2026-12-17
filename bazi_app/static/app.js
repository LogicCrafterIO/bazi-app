/* BaZi app frontend logic */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);

  const modeToggle = $("mode-toggle");
  const panelSingle = $("panel-single");
  const panelCompat = $("panel-compat");

  // single-chart elements
  const form = $("bazi-form");
  const statusEl = $("status");
  const resultCard = $("result-card");
  const chatCard = $("chat-card");
  const chartEl = $("chart");
  const qGrid = $("q-grid");
  const chatLog = $("chat-log");
  const chatForm = $("chat-form");
  const chatInput = $("chat-input");

  // compatibility elements
  const compatStatus = $("compat-status");
  const compatResult = $("compat-result");
  const compatCharts = $("compat-charts");
  const compatScore = $("compat-score");
  const compatBox = $("compat-analysis-box");
  const compatChatForm = $("compat-chat-form");
  const compatChatInput = $("compat-chat-input");
  const compatChatLog = $("compat-chat-log");

  // mobile-friendly date field for the single-chart form
  const singleDate = buildDateField($("dob-field"), "dob");

  let currentChart = null;
  let currentCompat = null; // { a, b, compatibility } for the compatibility chat

  // ---------- common questions ----------
  const COMMON_QUESTIONS = [
    { title: "Personality & Talents", desc: "Core character, strengths, and natural gifts", prompt: "Analyze my personality and natural talents in detail." },
    { title: "Career & Wealth", desc: "Career path, income, and financial prospects", prompt: "Analyze my career path and wealth prospects in detail." },
    { title: "Love & Marriage", desc: "Relationships, romance, and marriage timing", prompt: "Analyze my love life and marriage prospects in detail." },
    { title: "Health & Wellness", desc: "Health tendencies and how to stay well", prompt: "Analyze my health tendencies and how to maintain wellness." },
    { title: "Education & Learning", desc: "Learning ability and academic potential", prompt: "Analyze my education and learning abilities." },
    { title: "Current Luck & Yearly Fortune", desc: "This decade's luck period and this year", prompt: "Analyze my current luck period (Da Yun) and this year's fortune." },
    { title: "Suitable Industries & Directions", desc: "Best fields, careers, and lucky directions", prompt: "What industries, careers, and directions suit me best?" },
    { title: "Overall Life Fortune", desc: "A complete overview of your life path", prompt: "Give an overall overview of my life fortune." },
  ];

  const COMPAT_QUESTIONS = [
    { title: "How A Should Chase B", desc: "How Person A can win over Person B", prompt: "How should Person A pursue and win over Person B? Give specific, effective strategies based on both charts." },
    { title: "How B Should Chase A", desc: "How Person B can win over Person A", prompt: "How should Person B pursue and win over Person A? Give specific, effective strategies based on both charts." },
    { title: "Effective Strategies", desc: "Best ways to build attraction & a lasting bond", prompt: "What are the most effective strategies for this couple to build attraction and a lasting, healthy bond? Give concrete, actionable advice." },
    { title: "Marriage Timing", desc: "Best time for this couple to marry", prompt: "When is the best time for this couple to get married, and what should they consider?" },
    { title: "Communication Style", desc: "How to avoid misunderstandings", prompt: "How should this couple communicate to avoid misunderstandings and stay close?" },
    { title: "Long-Term Potential", desc: "Where this relationship is headed", prompt: "What is the long-term potential of this relationship, and what could threaten it?" },
    { title: "Conflict Resolution", desc: "How to handle disagreements", prompt: "How should this couple resolve conflicts constructively?" },
    { title: "Family & In-Laws", desc: "How family affects the pairing", prompt: "How will family and in-laws affect this relationship, and how should they handle it?" },
    { title: "Career & Wealth Together", desc: "How they support each other", prompt: "How do these two support each other's career and wealth, and what should they build together?" },
  ];

  const ELEMENT_COLOR = {
    "木": "#2e7d32", "火": "#c62828", "土": "#8d6e63", "金": "#b8860b", "水": "#1565c0",
    Wood: "#2e7d32", Fire: "#c62828", Earth: "#8d6e63", Metal: "#b8860b", Water: "#1565c0",
  };
  const ELEMENT_EN = { "木": "Wood", "火": "Fire", "土": "Earth", "金": "Metal", "水": "Water" };

  // ---------- helpers ----------
  function setStatus(el, msg, isError) {
    el.textContent = msg || "";
    el.className = "status" + (isError ? " error" : "");
  }

  function esc(s) {
    const d = document.createElement("div");
    d.textContent = s;
    return d.innerHTML;
  }

  // ---------- markdown rendering (safe: escape HTML first) ----------
  function escapeHtml(s) {
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function inlineMd(s) {
    let h = escapeHtml(s);
    h = h.replace(/`([^`]+)`/g, "<code>$1</code>");
    h = h.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    h = h.replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, "$1<em>$2</em>");
    return h;
  }

  function renderMarkdown(text) {
    // Normalize: put headers on their own lines even if the model wrote them
    // inline (e.g. "##ChartOverview**丙**...").
    let t = String(text || "").replace(/(#{1,4})\s*/g, "\n$1 ");
    const lines = t.split("\n");
    let html = "";
    let inUl = false, inOl = false;
    let para = [];

    function flushPara() {
      if (!para.length) return;
      const joined = para.join(" ");
      para = [];
      // Break long single-line runs into short paragraphs at sentence boundaries.
      const sentences = joined.split(/(?<=[.!?])\s+/).filter(Boolean);
      if (sentences.length > 1 && joined.length > 200) {
        for (let i = 0; i < sentences.length; i += 3) {
          html += `<p>${inlineMd(sentences.slice(i, i + 3).join(" "))}</p>`;
        }
      } else {
        html += `<p>${inlineMd(joined)}</p>`;
      }
    }
    function closeLists() {
      if (inUl) { html += "</ul>"; inUl = false; }
      if (inOl) { html += "</ol>"; inOl = false; }
    }

    for (const raw of lines) {
      const line = raw.trim();
      if (!line) { flushPara(); closeLists(); continue; }
      const h = line.match(/^(#{1,4})\s*(.+)$/);
      if (h) {
        flushPara(); closeLists();
        const level = Math.min(h[1].length + 1, 4);
        // Header title = up to the first bold marker or sentence end; the rest
        // of the line (if the model glued body text to the header) becomes a paragraph.
        const m = h[2].match(/^(.+?)(?=\*\*|[.!?。]|$)/);
        const title = (m && m[1].trim()) || h[2];
        html += `<h${level}>${inlineMd(title)}</h${level}>`;
        const rest = h[2].slice(title.length).trim();
        if (rest) para.push(rest);
        continue;
      }
      const ul = line.match(/^[-*]\s+(.*)$/);
      if (ul) {
        flushPara();
        if (inOl) { html += "</ol>"; inOl = false; }
        if (!inUl) { html += "<ul>"; inUl = true; }
        html += `<li>${inlineMd(ul[1])}</li>`;
        continue;
      }
      const ol = line.match(/^\d+[.)]\s+(.*)$/);
      if (ol) {
        flushPara();
        if (inUl) { html += "</ul>"; inUl = false; }
        if (!inOl) { html += "<ol>"; inOl = true; }
        html += `<li>${inlineMd(ol[1])}</li>`;
        continue;
      }
      para.push(line);
    }
    flushPara();
    closeLists();
    return html;
  }

  // ---------- mobile-friendly date field (year/month/day dropdowns) ----------
  function buildDateField(container, prefix) {
    const now = new Date().getFullYear();
    const startYear = 1900;
    let html = `<div class="date-row">`;
    html += `<select id="${prefix}-year" class="date-sel" aria-label="Year">`;
    for (let y = now; y >= startYear; y--) html += `<option value="${y}">${y}</option>`;
    html += `</select>`;
    html += `<select id="${prefix}-month" class="date-sel" aria-label="Month">`;
    for (let m = 1; m <= 12; m++) html += `<option value="${m}">${m}</option>`;
    html += `</select>`;
    html += `<select id="${prefix}-day" class="date-sel" aria-label="Day">`;
    for (let d = 1; d <= 31; d++) html += `<option value="${d}">${d}</option>`;
    html += `</select>`;
    html += `</div>`;
    container.innerHTML = html;
    return {
      read() {
        return {
          year: parseInt($(prefix + "-year").value, 10),
          month: parseInt($(prefix + "-month").value, 10),
          day: parseInt($(prefix + "-day").value, 10),
        };
      },
    };
  }

  function addMsg(role, text, log) {
    const target = log || chatLog;
    const div = document.createElement("div");
    div.className = "msg " + role;
    div.textContent = text;
    if (role === "ai") {
      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "btn-copy-msg";
      copyBtn.textContent = "Copy";
      copyBtn.addEventListener("click", () => copyText(div.textContent, copyBtn));
      div.appendChild(copyBtn);
    }
    target.appendChild(div);
    target.scrollTop = target.scrollHeight;
    return div;
  }

  async function copyText(text, btn) {
    if (!text) return;
    const done = () => {
      const original = btn.textContent;
      btn.textContent = "Copied ✓";
      setTimeout(() => { btn.textContent = original; }, 1500);
    };
    try {
      await navigator.clipboard.writeText(text);
      done();
    } catch (_) {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand("copy"); done(); }
      catch (__) { btn.textContent = "Copy failed"; }
      setTimeout(() => { btn.textContent = "Copy"; }, 1500);
      document.body.removeChild(ta);
    }
  }

  // Stream an answer for a question into onDelta callback. Returns full text.
  async function streamAnswer(url, body, onDelta) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || "Analysis failed");
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buf = "";
    let full = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      let idx;
      while ((idx = buf.indexOf("\n\n")) !== -1) {
        const block = buf.slice(0, idx);
        buf = buf.slice(idx + 2);
        const line = block.split("\n").find((l) => l.startsWith("data: "));
        if (!line) continue;
        const payload = line.slice(6);
        if (payload === "[DONE]") continue;
        if (payload.startsWith("[ERROR]")) throw new Error(payload.slice(7));
        // Deltas are JSON-encoded by the backend so newlines survive SSE framing.
        let text;
        try { text = JSON.parse(payload); } catch (_) { text = payload; }
        full += text;
        onDelta(full);
      }
    }
    return full;
  }

  // =======================================================================
  // MODE TOGGLE
  // =======================================================================
  modeToggle.addEventListener("click", (e) => {
    const btn = e.target.closest(".mode-btn");
    if (!btn) return;
    modeToggle.querySelectorAll(".mode-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const mode = btn.dataset.mode;
    panelSingle.classList.toggle("hidden", mode !== "single");
    panelCompat.classList.toggle("hidden", mode !== "compat");
  });

  // =======================================================================
  // SINGLE CHART
  // =======================================================================
  function readSingleInput() {
    const { year, month, day } = singleDate.read();
    const time = $("time").value;
    const longitude = parseFloat($("longitude").value);
    const utc_offset = parseFloat($("utc_offset").value);
    if (isNaN(longitude) || isNaN(utc_offset)) {
      return { error: "Please fill in longitude and time zone (or locate a city first)" };
    }
    const out = {
      year, month, day,
      longitude, utc_offset,
      gender: $("gender").value,
    };
    if ($("utc_offset").dataset.timezone) out.timezone = $("utc_offset").dataset.timezone;
    if (time) {
      const [hour, minute] = time.split(":").map(Number);
      out.hour = hour;
      out.minute = minute;
    }
    return out;
  }

  bindLocation({
    city: $("city"), longitude: $("longitude"), offset: $("utc_offset"),
    button: $("geocode-btn"), time: $("time"), dateField: singleDate,
    onStatus: (message, error) => setStatus(statusEl, message, error),
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = readSingleInput();
    if (input.error) return setStatus(statusEl, input.error, true);
    const btn = $("compute-btn");
    btn.disabled = true;
    setStatus(statusEl, "Computing chart…");
    try {
      const res = await fetch("/api/bazi", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(input),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Chart computation failed");
      currentChart = data;
      renderChartInto(chartEl, data);
      resultCard.classList.remove("hidden");
      chatCard.classList.remove("hidden");
      chatLog.innerHTML = "";
      renderCommonQuestions();
      setStatus(statusEl, "Chart computed ✓");
      resultCard.scrollIntoView({ behavior: "smooth" });
    } catch (err) {
      setStatus(statusEl, err.message, true);
    } finally {
      btn.disabled = false;
    }
  });

  // =======================================================================
  // PERSON FORMS (compatibility)
  // =======================================================================
  function buildPersonForm(containerId, label) {
    const container = $(containerId);
    container.innerHTML =
      `<div class="grid">
         <div class="field"><label for="${containerId}-dob">Date of Birth</label>
           <div id="${containerId}-dob-field" class="date-field"></div></div>
         <div class="field"><label for="${containerId}-time">Time of Birth <span class="opt">(optional)</span></label>
           <input type="time" id="${containerId}-time" />
           <p class="hint">Leave blank if unknown.</p></div>
         <div class="field"><label for="${containerId}-gender">Gender</label>
           <select id="${containerId}-gender">
             <option value="male">Male</option><option value="female">Female</option>
           </select></div>
       </div>
       <div class="field"><label for="${containerId}-city">Place of Birth</label>
         <div class="city-row">
           <input type="text" id="${containerId}-city" placeholder="e.g. Sydney, Australia" />
           <button type="button" class="btn btn-secondary loc-btn">Locate</button>
         </div></div>
       <div class="grid">
         <div class="field"><label for="${containerId}-longitude">Longitude</label>
           <input type="number" id="${containerId}-longitude" step="any" /></div>
         <div class="field"><label for="${containerId}-utc">Time Zone (UTC h)</label>
           <input type="number" id="${containerId}-utc" step="any" /></div>
       </div>`;

    const dateField = buildDateField($(containerId + "-dob-field"), containerId + "-dob");

    const offset = $(containerId + "-utc");
    bindLocation({
      city: $(containerId + "-city"), longitude: $(containerId + "-longitude"), offset,
      button: container.querySelector(".loc-btn"), time: $(containerId + "-time"), dateField,
      onStatus: (message, error) => setStatus(compatStatus, `${label}: ${message}`, error),
    });

    return {
      read() {
        const { year, month, day } = dateField.read();
        const time = $(containerId + "-time").value;
        const longitude = parseFloat($(containerId + "-longitude").value);
        const utc_offset = parseFloat($(containerId + "-utc").value);
        if (isNaN(longitude) || isNaN(utc_offset)) {
          return { error: `${label}: fill in longitude and time zone (or locate a city)` };
        }
        const out = { year, month, day, longitude, utc_offset, gender: $(containerId + "-gender").value };
        if (offset.dataset.timezone) out.timezone = offset.dataset.timezone;
        if (time) {
          const [hour, minute] = time.split(":").map(Number);
          out.hour = hour; out.minute = minute;
        }
        return out;
      },
    };
  }

  const personA = buildPersonForm("person-a", "Person A");
  const personB = buildPersonForm("person-b", "Person B");

  function bindLocation({ city, longitude, offset, button, time, dateField, onStatus }) {
    let revision = 0;
    for (const field of [longitude, offset]) {
      field.addEventListener("input", () => {
        revision++;
        delete offset.dataset.timezone;
      });
    }
    city.addEventListener("input", () => {
      revision++;
      if (offset.dataset.timezone) {
        longitude.value = "";
        offset.value = "";
        delete offset.dataset.timezone;
        onStatus("City changed. Click Locate to update the location.");
      }
    });
    button.addEventListener("click", async () => {
      const query = city.value.trim();
      if (!query) return onStatus("Please enter a city name", true);
      const current = ++revision;
      const { year, month, day } = dateField.read();
      const pad = (value) => String(value).padStart(2, "0");
      const local_datetime = `${year}-${pad(month)}-${pad(day)}T${time.value || "12:00"}`;
      button.disabled = true;
      try {
        const res = await fetch("/api/geocode", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ city: query, local_datetime }),
        });
        const data = await res.json().catch(() => null);
        if (!res.ok || !data || !Number.isFinite(data.lon) || !Number.isFinite(data.utc_offset)) {
          throw new Error(data?.error || "City lookup is unavailable. Enter longitude and UTC offset manually.");
        }
        if (current !== revision) return;
        longitude.value = data.lon;
        offset.value = data.utc_offset;
        offset.dataset.timezone = data.timezone;
        onStatus(`Located: ${data.name}`);
      } catch (err) {
        if (current === revision) onStatus(err.message, true);
      } finally {
        button.disabled = false;
      }
    });
  }

  // =======================================================================
  // COMPATIBILITY
  // =======================================================================
  $("compat-btn").addEventListener("click", async () => {
    const a = personA.read();
    const b = personB.read();
    if (a.error) return setStatus(compatStatus, a.error, true);
    if (b.error) return setStatus(compatStatus, b.error, true);

    const btn = $("compat-btn");
    btn.disabled = true;
    setStatus(compatStatus, "Computing both charts…");
    try {
      const res = await fetch("/api/compatibility", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ a, b }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Compatibility check failed");

      compatResult.classList.remove("hidden");
      renderCompatCharts(data);
      renderCompatScore(data.compatibility);
      currentCompat = { a: data.a, b: data.b, compatibility: data.compatibility };
      renderCompatQuestions();
      setStatus(compatStatus, "Charts computed ✓ — generating AI reading…");
      compatResult.scrollIntoView({ behavior: "smooth" });

      // Stream the LLM compatibility analysis
      compatBox.textContent = "Thinking…";
      try {
        const full = await streamAnswer(
          "/api/analyze_compatibility",
          { a: data.a, b: data.b, compatibility: data.compatibility },
          (text) => { compatBox.innerHTML = renderMarkdown(text); }
        );
        if (!full) compatBox.textContent = "(no answer returned)";
      } catch (err) {
        compatBox.textContent = "Error: " + err.message;
      }
      setStatus(compatStatus, "Compatibility analysis complete ✓");
    } catch (err) {
      setStatus(compatStatus, err.message, true);
    } finally {
      btn.disabled = false;
    }
  });

  function renderCompatCharts(data) {
    compatCharts.innerHTML = "";
    const wrap = document.createElement("div");
    wrap.className = "compat-chart-row";
    const aWrap = document.createElement("div");
    aWrap.className = "compat-chart-col";
    aWrap.innerHTML = `<h3>Person A</h3>`;
    renderChartInto(aWrap, data.a);
    const bWrap = document.createElement("div");
    bWrap.className = "compat-chart-col";
    bWrap.innerHTML = `<h3>Person B</h3>`;
    renderChartInto(bWrap, data.b);
    wrap.appendChild(aWrap);
    wrap.appendChild(bWrap);
    compatCharts.appendChild(wrap);
  }

  function renderCompatScore(compat) {
    compatScore.innerHTML = "";
    const box = document.createElement("div");
    box.className = "compat-score-box";
    const score = compat.score;
    const color = score >= 75 ? "#2e7d32" : score >= 60 ? "#b8860b" : score >= 45 ? "#c62828" : "#8b0000";
    box.innerHTML =
      `<div class="cs-top">
         <div class="cs-score" style="--score-color:${color}"><span>${score}</span>/100</div>
         <div class="cs-verdict">${esc(compat.verdict)}</div>
       </div>
       <div class="cs-dm"><strong>Day Masters:</strong> ${esc(compat.day_master.a)} &amp; ${esc(compat.day_master.b)} — ${esc(compat.day_master.relation)}</div>`;

    const list = document.createElement("div");
    list.className = "cs-lists";
    if (compat.harmonies && compat.harmonies.length) {
      list.innerHTML += `<div class="cs-good"><strong>Six Harmonies (六合):</strong> ${compat.harmonies.map(h => `${esc(h.a_en)} (${esc(h.a)}) + ${esc(h.b_en)} (${esc(h.b)})`).join(" · ")}</div>`;
    }
    if (compat.three_harmonies && compat.three_harmonies.length) {
      list.innerHTML += `<div class="cs-good"><strong>Three Harmonies (三合):</strong> ${compat.three_harmonies.map(t => `${esc(t.a_en)} (${esc(t.a)}) + ${esc(t.b_en)} (${esc(t.b)})`).join(" · ")}</div>`;
    }
    if (compat.clashes && compat.clashes.length) {
      list.innerHTML += `<div class="cs-bad"><strong>Clashes (相冲):</strong> ${compat.clashes.map(c => `${esc(c.a_en)} (${esc(c.a)}) × ${esc(c.b_en)} (${esc(c.b)})`).join(" · ")}</div>`;
    }
    if (!list.innerHTML) list.innerHTML = `<div class="cs-neutral">No strong branch harmonies or clashes detected.</div>`;
    box.appendChild(list);
    compatScore.appendChild(box);
  }

  // =======================================================================
  // CHART RENDERING (shared)
  // =======================================================================
  function renderChartInto(container, chart) {
    const dm = chart.day_master;
    const meta = document.createElement("div");
    meta.className = "chart-meta";
    meta.innerHTML =
      `<span class="chip">Day Master: <strong>${esc(dm.stem)}</strong> (${esc(dm.element_en)}, ${esc(dm.yin_yang_en)})</span>` +
      `<span class="chip">True Solar Time: ${esc(chart.true_solar_time.slice(11, 16))}</span>` +
      `<span class="chip">Shi Chen: ${esc(chart.shichen.name)} (${esc(chart.shichen.range)})</span>`;

    const pillars = document.createElement("div");
    pillars.className = "pillars";
    chart.pillars.forEach((p) => {
      const cell = document.createElement("div");
      cell.className = "pillar";
      if (!p.known) {
        cell.innerHTML =
          `<div class="p-name">${esc(p.name_en)} Pillar</div>` +
          `<div class="char" style="color:#999">?</div>` +
          `<div class="p-sub">Unknown</div>`;
        pillars.appendChild(cell);
        return;
      }
      cell.innerHTML =
        `<div class="p-name">${esc(p.name_en)} Pillar</div>` +
        `<div class="char" style="color:${p.stem_color}">${esc(p.stem)}</div>` +
        `<div class="char" style="color:${p.branch_color}">${esc(p.branch)}</div>` +
        `<div class="p-sub">${esc(p.stem_element_en)} · ${esc(p.branch_element_en)}</div>` +
        `<div class="p-sub">Na Yin: ${esc(p.nayin)}</div>` +
        `<div class="p-ten">${esc(p.ten_god_en)}</div>`;
      pillars.appendChild(cell);
    });

    const tally = document.createElement("div");
    tally.className = "tally";
    Object.entries(chart.element_tally).forEach(([el, n]) => {
      const item = document.createElement("span");
      item.className = "t-item";
      item.style.background = ELEMENT_COLOR[el];
      item.textContent = `${ELEMENT_EN[el] || el} ${n}`;
      tally.appendChild(item);
    });

    const holder = document.createElement("div");
    holder.appendChild(meta);
    holder.appendChild(pillars);
    holder.appendChild(tally);

    if (chart.luck_periods) {
      const luck = chart.luck_periods;
      const box = document.createElement("div");
      box.className = "luck";
      box.innerHTML =
        `<h3>Luck Periods (Da Yun) · ${esc(luck.direction_en)} · start at ` +
        `age ${luck.start_age.years}y ${luck.start_age.months}m ${luck.start_age.days}d</h3>`;
      const table = document.createElement("div");
      table.className = "luck-table";
      luck.periods.forEach((p) => {
        const cell = document.createElement("div");
        cell.className = "luck-cell";
        cell.innerHTML =
          `<div class="l-age">ages ${p.start_age}-${p.end_age}</div>` +
          `<div class="l-char" style="color:${p.stem_color}">${esc(p.stem)}${esc(p.branch)}</div>` +
          `<div class="l-ten">${esc(p.ten_god_en)}</div>` +
          `<div class="l-age">${esc(p.nayin)}</div>`;
        table.appendChild(cell);
      });
      box.appendChild(table);
      holder.appendChild(box);
    }

    container.appendChild(holder);
  }

  // =======================================================================
  // COMMON QUESTIONS + CHAT
  // =======================================================================
  function renderCommonQuestions() {
    qGrid.innerHTML = "";
    COMMON_QUESTIONS.forEach((q) => {
      const card = document.createElement("div");
      card.className = "q-card";
      card.innerHTML =
        `<div class="q-title">${esc(q.title)}</div>` +
        `<div class="q-desc">${esc(q.desc)}</div>` +
        `<div class="q-answer hidden"></div>` +
        `<div class="q-actions">` +
        `<button type="button" class="btn btn-small btn-analyze">Analyze</button>` +
        `<button type="button" class="btn btn-small btn-copy hidden">Copy</button>` +
        `</div>`;
      const answerEl = card.querySelector(".q-answer");
      const analyzeBtn = card.querySelector(".btn-analyze");
      const copyBtn = card.querySelector(".btn-copy");

      async function analyze() {
        if (analyzeBtn.disabled) return;
        analyzeBtn.disabled = true;
        analyzeBtn.textContent = "Analyzing…";
        copyBtn.classList.add("hidden");
        answerEl.classList.remove("hidden");
        answerEl.textContent = "";
        try {
          const full = await streamAnswer("/api/analyze",
            { chart: currentChart, question: q.prompt },
            (text) => { answerEl.innerHTML = renderMarkdown(text); });
          if (!full) answerEl.textContent = "(no answer returned)";
          analyzeBtn.textContent = "Regenerate";
          copyBtn.classList.remove("hidden");
        } catch (err) {
          answerEl.textContent = "Error: " + err.message;
          analyzeBtn.textContent = "Retry";
        } finally {
          analyzeBtn.disabled = false;
        }
      }

      analyzeBtn.addEventListener("click", (e) => { e.preventDefault(); analyze(); });
      copyBtn.addEventListener("click", (e) => {
        e.preventDefault();
        copyText(answerEl.textContent || "", copyBtn);
      });
      qGrid.appendChild(card);
    });
  }

  chatForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const question = chatInput.value.trim();
    if (!question || !currentChart) return;
    chatInput.value = "";
    addMsg("user", question);
    const aiMsg = addMsg("ai", "Thinking…");
    let started = false;
    try {
      const full = await streamAnswer("/api/analyze",
        { chart: currentChart, question },
        (text) => {
          if (!started) { aiMsg.innerHTML = ""; started = true; }
          aiMsg.innerHTML = renderMarkdown(text);
          chatLog.scrollTop = chatLog.scrollHeight;
        });
      if (!full) aiMsg.textContent = "(no answer returned)";
    } catch (err) {
      aiMsg.textContent = "Error: " + err.message;
    }
    chatLog.scrollTop = chatLog.scrollHeight;
  });

  // Compatibility follow-up chat
  async function askCompat(question) {
    if (!question || !currentCompat) return;
    addMsg("user", question, compatChatLog);
    const aiMsg = addMsg("ai", "Thinking…", compatChatLog);
    let started = false;
    try {
      const full = await streamAnswer("/api/analyze_compatibility",
        { a: currentCompat.a, b: currentCompat.b, compatibility: currentCompat.compatibility, question },
        (text) => {
          if (!started) { aiMsg.innerHTML = ""; started = true; }
          aiMsg.innerHTML = renderMarkdown(text);
          compatChatLog.scrollTop = compatChatLog.scrollHeight;
        });
      if (!full) aiMsg.textContent = "(no answer returned)";
    } catch (err) {
      aiMsg.textContent = "Error: " + err.message;
    }
    compatChatLog.scrollTop = compatChatLog.scrollHeight;
  }

  compatChatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const question = compatChatInput.value.trim();
    if (!question) return;
    compatChatInput.value = "";
    askCompat(question);
  });

  // Quick-question buttons for the compatibility chat
  function renderCompatQuestions() {
    const grid = $("compat-questions");
    if (!grid) return;
    grid.innerHTML = "";
    COMPAT_QUESTIONS.forEach((q) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn btn-small compat-q-btn";
      btn.textContent = q.title;
      btn.title = q.desc;
      btn.addEventListener("click", () => askCompat(q.prompt));
      grid.appendChild(btn);
    });
  }
})();
