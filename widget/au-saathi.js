/* <au-saathi> web component. Vanilla JS, Shadow DOM, zero external deps, accessible, multilingual, voice-enabled.
   Script embed:
     <script async src="https://YOUR-HOST/widget/au-saathi.js" data-api="https://YOUR-HOST" data-position="bottom-right" data-primary-color="#4B1F82" data-accent-color="#F58220"></script>
   NPM / ESM: import '@au-saathi/widget'; */
(() => {
  const S = document.currentScript || document.querySelector('script[src*="au-saathi"]');
  const ds = (S && S.dataset) || {};
  const API = ds.api || '';
  const POS = ds.position || 'bottom-right';
  const CFG_PRIMARY = ds.primaryColor || '#4B1F82';
  const CFG_ACCENT = ds.accentColor || '#F58220';
  const CFG_TITLE = ds.title || '';
  const CFG_LANG = ds.lang || 'en';

  const STR = {
    en: {
      title: CFG_TITLE || 'AU Saathi', ph: 'Ask about AU Bank products...',
      hello: 'Hi! Ask me about AU Bank accounts, charges, documents and more. I answer only from AU Bank\'s website and show my sources.',
      send: 'Send', mic: 'Speak', ttsOn: 'Voice reply ON', ttsOff: 'Voice reply OFF', speakMsg: 'Listen', stopSpeak: 'Stop',
      simple: 'Simplify jargon', sources: 'Sources', guideBtn: 'Guided Journeys',
      fbThanks: 'Thanks for your feedback!',
      chips: ['Which savings account suits me?', 'Documents to open an account', 'Where is the schedule of charges?'],
      voice: 'en-IN',
      guides: [
        { label: '🏦 Find Savings Account', sub: 'Pick an option:', steps: [
          { label: 'Digital Zero-Balance', q: 'Tell me about AU Digital Savings Account benefits and eligibility' },
          { label: 'Value Savings Account', q: 'What is AU Value Savings Account and its minimum balance?' },
          { label: 'Compare Both Accounts', q: 'Compare AU Digital Savings Account and AU Value Savings Account' }
        ]},
        { label: '🪪 Open Account & KYC', sub: 'Step-by-step help:', steps: [
          { label: '1. Check Eligibility', q: 'Who is eligible to open an AU Digital Savings Account?' },
          { label: '2. Required Documents', q: 'What documents are required to open an AU Digital Savings Account?' },
          { label: '3. Video KYC Process', q: 'How does Video Banking and Video KYC work?' }
        ]},
        { label: '💰 Rates & Charges', sub: 'Choose a topic:', steps: [
          { label: 'Savings Interest Rates', q: 'What are the current AU Savings Account interest rates?' },
          { label: 'FD Interest Rates', q: 'What are the current Fixed Deposit interest rates including senior citizens?' },
          { label: 'Schedule of Charges', q: 'What is the minimum balance fee for AU Value Savings Account?' }
        ]},
        { label: '🛡️ Help & Safety', sub: 'Get directed safely:', steps: [
          { label: 'Resume Stuck Process', q: 'I am unable to complete a process. What should I do next?' },
          { label: 'Report Fraud / Unauthorised Txn', q: 'Someone made an unauthorised transaction from my account' },
          { label: 'Apply for Cheque Book', q: 'How do I apply for a cheque book online?' }
        ]}
      ]
    },
    hi: {
      title: CFG_TITLE || 'AU साथी', ph: 'AU Bank के बारे में पूछें...',
      hello: 'नमस्ते! AU Bank के खाते, शुल्क, दस्तावेज़ आदि के बारे में पूछें। मैं केवल AU की वेबसाइट से उत्तर देता हूँ और स्रोत दिखाता हूँ।',
      send: 'भेजें', mic: 'बोलें', ttsOn: 'वॉइस उत्तर चालू', ttsOff: 'वॉइस उत्तर बंद', speakMsg: 'सुनें', stopSpeak: 'रोकें',
      simple: 'आसान भाषा', sources: 'स्रोत', guideBtn: 'गाइडेड सहायता',
      fbThanks: 'प्रतिक्रिया के लिए धन्यवाद!',
      chips: ['मेरे लिए कौन सा बचत खाता सही है?', 'खाता खोलने के दस्तावेज़', 'शुल्क सूची कहाँ है?'],
      voice: 'hi-IN',
      guides: [
        { label: '🏦 बचत खाता चुनें', sub: 'विकल्प चुनें:', steps: [
          { label: 'डिजिटल जीरो-बैलेंस खाता', q: 'AU डिजिटल बचत खाते के फायदे और पात्रता क्या हैं?' },
          { label: 'वैल्यू बचत खाता', q: 'AU वैल्यू बचत खाता और न्यूनतम बैलेंस क्या है?' },
          { label: 'दोनों खातों की तुलना', q: 'AU Digital Savings Account और AU Value Savings Account की तुलना करें' }
        ]},
        { label: '🪪 खाता खोलना व KYC', sub: 'चरण-दर-चरण:', steps: [
          { label: '1. पात्रता', q: 'डिजिटल बचत खाता खोलने की पात्रता क्या है?' },
          { label: '2. आवश्यक दस्तावेज़', q: 'डिजिटल बचत खाता खोलने के लिए कौन से दस्तावेज़ चाहिए?' },
          { label: '3. वीडियो KYC प्रक्रिया', q: 'वीडियो बैंकिंग और वीडियो KYC कैसे काम करता है?' }
        ]},
        { label: '💰 ब्याज दर व शुल्क', sub: 'विषय चुनें:', steps: [
          { label: 'बचत खाता ब्याज दर', q: 'AU बचत खाते की ब्याज दरें क्या हैं?' },
          { label: 'FD ब्याज दरें', q: 'फिक्स्ड डिपॉजिट और वरिष्ठ नागरिक ब्याज दरें क्या हैं?' },
          { label: 'न्यूनतम बैलेंस शुल्क', q: 'AU Value Savings Account में न्यूनतम बैलेंस न रखने पर शुल्क क्या है?' }
        ]},
        { label: '🛡️ सहायता व सुरक्षा', sub: 'सही मदद पाएँ:', steps: [
          { label: 'अधूरी प्रक्रिया पूरी करें', q: 'मेरा आवेदन अधूरा रह गया है, आगे क्या करूँ?' },
          { label: 'धोखाधड़ी की रिपोर्ट', q: 'मेरे खाते से अनधिकृत लेनदेन हुआ है, शिकायत कैसे करें?' },
          { label: 'चेकबुक आवेदन', q: 'ऑनलाइन चेकबुक के लिए आवेदन कैसे करें?' }
        ]}
      ]
    },
    hinglish: {
      title: CFG_TITLE || 'AU Saathi', ph: 'AU Bank ke bare mein poochein...',
      hello: 'Namaste! AU Bank ke accounts, charges, documents ke bare mein poochein. Main sirf AU ki website se jawab deta hoon aur sources dikhata hoon.',
      send: 'Bhejein', mic: 'Bolein', ttsOn: 'Voice reply ON', ttsOff: 'Voice reply OFF', speakMsg: 'Sunein', stopSpeak: 'Rokein',
      simple: 'Aasaan bhasha', sources: 'Sources', guideBtn: 'Guided Help',
      fbThanks: 'Feedback ke liye dhanyavaad!',
      chips: ['Mere liye kaun sa savings account sahi hai?', 'Account kholne ke documents', 'Charges ki list kahan hai?'],
      voice: 'hi-IN',
      guides: [
        { label: '🏦 Savings Account Chunein', sub: 'Option chunein:', steps: [
          { label: 'Digital Zero-Balance', q: 'AU Digital Savings Account ke benefits aur eligibility kya hain?' },
          { label: 'Value Savings Account', q: 'AU Value Savings Account mein minimum balance kitna hai?' },
          { label: 'Dono Compare Karein', q: 'AU Digital Savings Account aur AU Value Savings Account compare karo' }
        ]},
        { label: '🪪 Account Kholna & KYC', sub: 'Step-by-step:', steps: [
          { label: '1. Eligibility Check', q: 'digital savings account kaun khol sakta hai, age kitni honi chahiye?' },
          { label: '2. Zaroori Documents', q: 'digital savings account kholne ke liye kya documents chahiye?' },
          { label: '3. Video KYC Kaise Karein', q: 'video banking aur video KYC kaise hota hai?' }
        ]},
        { label: '💰 Interest Rates & Charges', sub: 'Topic chunein:', steps: [
          { label: 'Savings Interest Rate', q: 'savings account par kitna interest rate milta hai?' },
          { label: 'FD Interest Rates', q: 'senior citizen aur regular FD interest rates kya hain?' },
          { label: 'Minimum Balance Charge', q: 'AU Value Savings Account mein minimum balance na rakhne par kitna charge lagta hai?' }
        ]},
        { label: '🛡️ Madad & Suraksha', sub: 'Sahi channel:', steps: [
          { label: 'Adhoora Process Resume', q: 'agar application beech mein ruk jaye toh resume kaise karein?' },
          { label: 'Fraud Report Karein', q: 'mere card se fraud ho gaya, kya karun' },
          { label: 'Cheque Book Apply', q: 'online cheque book kaise apply karein?' }
        ]}
      ]
    }
  };

  const CSS = `
  :host{all:initial;font-family:Inter,system-ui,-apple-system,sans-serif;--p:${CFG_PRIMARY};--v:#7A3FBF;--o:${CFG_ACCENT};--c:#FFF8F2;--i:#221436}
  *{box-sizing:border-box}
  .fab{position:fixed;${POS.includes('left') ? 'left' : 'right'}:20px;bottom:20px;width:60px;height:60px;border-radius:50%;border:0;background:linear-gradient(135deg,var(--p),var(--v));color:#fff;font-size:26px;cursor:pointer;box-shadow:0 6px 20px #0004;z-index:2147483000;transition:transform .15s}
  .fab:hover{transform:scale(1.06)}
  .fab:focus-visible,button:focus-visible,input:focus-visible,a:focus-visible{outline:3px solid var(--o);outline-offset:2px}
  .panel{position:fixed;${POS.includes('left') ? 'left' : 'right'}:20px;bottom:90px;width:min(410px,calc(100vw - 24px));height:min(640px,calc(100vh - 110px));background:var(--c);border-radius:16px;box-shadow:0 12px 42px #0005;display:none;flex-direction:column;overflow:hidden;color:var(--i);z-index:2147483000;border:1px solid #eadff5}
  .panel.open{display:flex}
  @media(max-width:520px){.panel{left:0;right:0;bottom:0;width:100vw;height:85vh;border-radius:16px 16px 0 0}}
  header{background:linear-gradient(135deg,var(--p),var(--v));color:#fff;padding:10px 12px;display:flex;align-items:center;gap:6px}
  header h2{font-size:15.5px;margin:0;flex:1;font-weight:700}
  .lang button,.tts-btn{background:#ffffff26;color:#fff;border:0;border-radius:12px;padding:4px 8px;font-size:11.5px;cursor:pointer}
  .lang button[aria-pressed=true],.tts-btn[aria-pressed=true]{background:var(--o);color:#fff}
  .x{background:none;border:0;color:#fff;font-size:22px;cursor:pointer;line-height:1;padding:0 4px}
  .gnav{display:flex;gap:6px;padding:8px 10px;background:#f7effc;border-bottom:1px solid #eadff5;overflow-x:auto;scrollbar-width:none}
  .gnav::-webkit-scrollbar{display:none}
  .gbtn{white-space:nowrap;border:1px solid #d9c6ef;background:#fff;color:var(--p);border-radius:14px;padding:4px 10px;font-size:12px;font-weight:600;cursor:pointer}
  .gbtn:hover,.gbtn.active{background:var(--p);color:#fff;border-color:var(--p)}
  .gsteps{display:none;flex-direction:column;gap:6px;padding:8px 12px;background:#fff;border-bottom:1px solid #eadff5}
  .gsteps.open{display:flex}
  .gsteps small{font-size:11.5px;color:#6c5b7d;font-weight:600}
  .gsteps .row{display:flex;flex-wrap:wrap;gap:6px}
  .log{flex:1;overflow:auto;padding:12px;display:flex;flex-direction:column;gap:10px}
  .m{max-width:90%;padding:10px 12px;border-radius:14px;font-size:13.8px;line-height:1.48;word-break:break-word}
  .m p{margin:0 0 6px}.m p:last-child{margin-bottom:0}.m ul{margin:4px 0 6px 18px;padding:0}.m li{margin:2px 0}
  .m table{border-collapse:collapse;width:100%;font-size:12px;margin:6px 0;display:block;overflow-x:auto}
  .m th,.m td{border:1px solid #e2d4f0;padding:4px 7px;text-align:left}
  .m th{background:#f3eafa;color:var(--p);font-weight:700}
  .u{align-self:flex-end;background:#e9dcf7;white-space:pre-wrap}.a{align-self:flex-start;background:#fff;border:1px solid #eadff5}
  .cite-tag{display:inline-block;background:#f3eafa;color:var(--p);border-radius:6px;padding:0 5px;font-size:11.5px;font-weight:700;margin:0 1px;text-decoration:none}
  .warn{font-size:12px;color:#8a5a00;background:#fff1d6;border-radius:8px;padding:6px 9px}
  .chips{display:flex;flex-wrap:wrap;gap:6px}.chip,.pill{border:1.5px solid var(--o);background:#fff;color:var(--i);border-radius:16px;padding:5px 10px;font-size:12px;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:4px}
  .chip:hover{background:#fff5eb}
  .pill{border-color:var(--v);color:var(--p);background:#f3eafa}.pill:hover{background:#e9dcf7}
  .src{font-size:12px;display:flex;flex-wrap:wrap;gap:6px;margin-top:2px}
  .actions{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-top:2px}
  .fb{display:inline-flex;align-items:center;gap:4px;margin-left:auto}
  .fb button{background:#f7effc;border:1px solid #e2d4f0;border-radius:12px;cursor:pointer;font-size:13px;padding:2px 8px}
  .fb button:hover{background:#e9dcf7}
  .fb span{font-size:11.5px;color:#4B1F82;font-weight:600}
  form{display:flex;gap:6px;padding:10px;border-top:1px solid #eadff5;background:#fff}
  input{flex:1;border:1.5px solid #cdb8e6;border-radius:20px;padding:9px 12px;font-size:14px;color:var(--i);background:#fff}
  .b{border:0;border-radius:50%;width:40px;height:40px;background:var(--p);color:#fff;cursor:pointer;font-size:16px;flex-shrink:0}.b.mic.on{background:var(--o)}
  .cur::after{content:"▍";animation:bl 1s steps(2) infinite}
  @keyframes bl{50%{opacity:0}} @media(prefers-reduced-motion:reduce){.cur::after{animation:none}.fab{transition:none}}`;

  function renderRichText(el, text, citations) {
    el.textContent = '';
    const citeMap = {};
    (citations || []).forEach(c => { if (c.id) citeMap[String(c.id)] = c.url; });
    const lines = String(text || '').split(/\n/);
    let ul = null;
    const appendInline = (parent, line) => {
      const parts = line.split(/(\*\*[^*]+\*\*|\[\d+\])/g);
      parts.forEach(part => {
        if (!part) return;
        if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
          const st = document.createElement('strong');
          st.textContent = part.slice(2, -2);
          parent.append(st);
        } else if (/^\[\d+\]$/.test(part)) {
          const id = part.slice(1, -1);
          if (citeMap[id]) {
            const a = document.createElement('a');
            a.className = 'cite-tag';
            a.href = citeMap[id];
            a.target = '_blank';
            a.rel = 'noopener';
            a.textContent = part;
            parent.append(a);
          } else {
            parent.append(document.createTextNode(part));
          }
        } else {
          parent.append(document.createTextNode(part));
        }
      });
    };
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i].trimEnd();
      if (line.trim().startsWith('|') && line.includes('|', 1)) {
        ul = null;
        const tbl = document.createElement('table');
        let isHead = true;
        while (i < lines.length && lines[i].trim().startsWith('|')) {
          const rawRow = lines[i].trim();
          if (/^\|[\s\-:|]+\|$/.test(rawRow)) { isHead = false; i++; continue; }
          const cells = rawRow.replace(/^\||\|$/g, '').split('|').map(c => c.trim());
          const tr = document.createElement('tr');
          cells.forEach(cell => {
            const td = document.createElement(isHead ? 'th' : 'td');
            appendInline(td, cell);
            tr.append(td);
          });
          tbl.append(tr);
          isHead = false;
          i++;
        }
        i--;
        el.append(tbl);
        continue;
      }
      if (/^\s*[-*•]\s+/.test(line)) {
        if (!ul) { ul = document.createElement('ul'); el.append(ul); }
        const li = document.createElement('li');
        appendInline(li, line.replace(/^\s*[-*•]\s+/, ''));
        ul.append(li);
      } else {
        ul = null;
        if (!line.trim()) continue;
        const p = document.createElement('p');
        appendInline(p, line);
        el.append(p);
      }
    }
  }

  class AUSaathi extends HTMLElement {
    connectedCallback() {
      this.lang = this.getAttribute('lang') || CFG_LANG || 'en';
      if (!STR[this.lang]) this.lang = 'en';
      this.sid = null; this.last = ''; this.tts = false; this.activeGuide = -1;
      const r = this.attachShadow({ mode: 'open' });
      r.innerHTML = `<style>${CSS}</style>
      <button class="fab" aria-label="Open AU Saathi chat" aria-expanded="false">💬</button>
      <section class="panel" role="dialog" aria-label="AU Saathi assistant">
        <header>
          <h2 id="t"></h2>
          <button type="button" class="tts-btn" aria-pressed="false" title="Toggle voice response">🔇</button>
          <span class="lang" role="group" aria-label="Language"></span>
          <button class="x" aria-label="Close chat">×</button>
        </header>
        <div class="gnav" role="navigation" aria-label="Guided journeys"></div>
        <div class="gsteps" aria-live="polite"></div>
        <div class="log" role="log" aria-live="polite"></div>
        <form>
          <input aria-label="Your question" autocomplete="off" maxlength="500">
          <button type="button" class="b mic" aria-label="Speak your question">🎤</button>
          <button class="b" aria-label="Send">➤</button>
        </form>
      </section>`;
      this.$ = s => r.querySelector(s);
      this.fab = this.$('.fab'); this.panel = this.$('.panel'); this.log = this.$('.log'); this.inp = this.$('input');
      this.ttsBtn = this.$('.tts-btn'); this.gnav = this.$('.gnav'); this.gsteps = this.$('.gsteps');

      for (const [k, l] of [['en', 'EN'], ['hi', 'हिं'], ['hinglish', 'Hinglish']]) {
        const b = document.createElement('button'); b.type = 'button'; b.textContent = l; b.dataset.k = k;
        b.onclick = () => this.setLang(k);
        this.$('.lang').append(b);
      }
      this.ttsBtn.onclick = () => this.toggleTts();
      this.fab.onclick = () => this.toggle();
      this.$('.x').onclick = () => this.toggle(false);
      this.panel.addEventListener('keydown', e => { if (e.key === 'Escape') this.toggle(false); if (e.key === 'Tab') this.trap(e); });
      this.$('form').onsubmit = e => { e.preventDefault(); this.ask(this.inp.value); };
      this.$('.mic').onclick = () => this.listen();
      this.setLang(this.lang);
      this.hello();
    }

    trap(e) {
      const f = [...this.shadowRoot.querySelectorAll('.panel button,.panel input,.panel a')].filter(x => !x.disabled && x.offsetParent !== null);
      if (!f.length) return;
      const a = this.shadowRoot.activeElement;
      if (e.shiftKey && a === f[0]) { f[f.length - 1].focus(); e.preventDefault(); }
      else if (!e.shiftKey && a === f[f.length - 1]) { f[0].focus(); e.preventDefault(); }
    }

    toggle(o) {
      const open = o ?? !this.panel.classList.contains('open');
      this.panel.classList.toggle('open', open);
      this.fab.setAttribute('aria-expanded', String(open));
      if (open) this.inp.focus();
      else { this.stopSpeak(); this.fab.focus(); }
    }

    toggleTts() {
      this.tts = !this.tts;
      this.ttsBtn.setAttribute('aria-pressed', String(this.tts));
      this.ttsBtn.textContent = this.tts ? '🔊' : '🔇';
      this.ttsBtn.title = this.tts ? STR[this.lang].ttsOn : STR[this.lang].ttsOff;
      if (!this.tts) this.stopSpeak();
    }

    stopSpeak() {
      if ('speechSynthesis' in window) window.speechSynthesis.cancel();
    }

    speak(text) {
      if (!('speechSynthesis' in window)) return;
      this.stopSpeak();
      const clean = String(text || '').replace(/\[\d+\]/g, '').replace(/\*\*/g, '').trim();
      if (!clean) return;
      const u = new SpeechSynthesisUtterance(clean);
      u.lang = STR[this.lang].voice;
      window.speechSynthesis.speak(u);
    }

    setLang(k) {
      this.lang = STR[k] ? k : 'en';
      const s = STR[this.lang];
      this.$('#t').textContent = s.title;
      this.inp.placeholder = s.ph;
      this.$('.mic').title = s.mic;
      this.ttsBtn.title = this.tts ? s.ttsOn : s.ttsOff;
      this.shadowRoot.querySelectorAll('.lang button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.k === this.lang)));
      this.activeGuide = -1;
      this.renderGuides();
    }

    renderGuides() {
      const s = STR[this.lang];
      this.gnav.textContent = '';
      this.gsteps.classList.remove('open');
      this.gsteps.textContent = '';
      s.guides.forEach((g, idx) => {
        const b = document.createElement('button');
        b.type = 'button'; b.className = 'gbtn' + (this.activeGuide === idx ? ' active' : '');
        b.textContent = g.label;
        b.onclick = () => this.openGuide(idx);
        this.gnav.append(b);
      });
    }

    openGuide(idx) {
      if (this.activeGuide === idx) {
        this.activeGuide = -1;
        this.renderGuides();
        return;
      }
      this.activeGuide = idx;
      this.gnav.querySelectorAll('.gbtn').forEach((b, i) => b.classList.toggle('active', i === idx));
      const g = STR[this.lang].guides[idx];
      this.gsteps.textContent = '';
      const sm = document.createElement('small'); sm.textContent = g.sub;
      const row = document.createElement('div'); row.className = 'row';
      g.steps.forEach(st => {
        const b = document.createElement('button');
        b.type = 'button'; b.className = 'chip'; b.textContent = st.label;
        b.onclick = () => {
          this.activeGuide = -1;
          this.renderGuides();
          this.ask(st.q);
        };
        row.append(b);
      });
      this.gsteps.append(sm, row);
      this.gsteps.classList.add('open');
    }

    add(cls, text) {
      const d = document.createElement('div');
      d.className = 'm ' + cls;
      d.textContent = text;
      this.log.append(d);
      this.log.scrollTop = 1e9;
      return d;
    }

    hello() {
      const s = STR[this.lang];
      this.add('a', s.hello);
      this.chips(s.chips);
    }

    chips(list) {
      const w = document.createElement('div');
      w.className = 'chips';
      list.forEach(t => {
        const b = document.createElement('button');
        b.className = 'chip'; b.type = 'button'; b.textContent = t;
        b.onclick = () => { w.remove(); this.ask(t); };
        w.append(b);
      });
      this.log.append(w);
      this.log.scrollTop = 1e9;
    }

    listen() {
      const R = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!R) {
        this.add('warn', 'Voice input is not supported in this browser. Please type your question.');
        return;
      }
      const r = new R();
      r.lang = STR[this.lang].voice;
      const m = this.$('.mic');
      m.classList.add('on');
      r.onresult = e => { this.inp.value = e.results[0][0].transcript; this.ask(this.inp.value); };
      r.onerror = () => { m.classList.remove('on'); this.add('warn', 'Could not capture voice. Please try again or type your question.'); };
      r.onend = () => m.classList.remove('on');
      r.start();
    }

    async sendFeedback(rating, wrap) {
      try {
        await fetch(API + '/v1/feedback', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ session_id: this.sid || 'anon', rating, comment: this.last.slice(0, 200) })
        });
      } catch (_) {}
      wrap.textContent = '';
      const sp = document.createElement('span');
      sp.textContent = STR[this.lang].fbThanks;
      wrap.append(sp);
    }

    async ask(q) {
      q = (q || '').trim();
      if (!q) return;
      if (!this.panel.classList.contains('open')) this.toggle(true);
      this.inp.value = ''; this.last = q;
      this.add('u', q);
      const bubble = this.add('a cur', '');
      let rawText = ''; let final = null;
      try {
        const res = await fetch(API + '/v1/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ message: q, session_id: this.sid, lang: this.lang })
        });
        if (!res.ok) throw new Error(res.status);
        const rd = res.body.getReader(), dec = new TextDecoder();
        let buf = '';
        for (;;) {
          const { value, done } = await rd.read();
          if (done) break;
          buf += dec.decode(value, { stream: true });
          let i;
          while ((i = buf.indexOf('\n\n')) >= 0) {
            const blk = buf.slice(0, i); buf = buf.slice(i + 2);
            const evMatch = /event: (\w+)/.exec(blk);
            const dataMatch = /data: (.*)/s.exec(blk);
            if (!evMatch || !dataMatch) continue;
            const ev = evMatch[1], data = JSON.parse(dataMatch[1]);
            if (ev === 'meta') this.sid = data.session_id;
            else if (ev === 'token') { rawText += data.t; bubble.textContent = rawText; this.log.scrollTop = 1e9; }
            else if (ev === 'final') final = data;
          }
        }
      } catch (e) {
        bubble.textContent = 'Sorry, I could not reach the service. Please try again, or visit the AU Bank website directly.';
      }
      bubble.classList.remove('cur');
      if (final) this.finish(bubble, rawText.trim(), final);
    }

    finish(bubble, rawText, f) {
      renderRichText(bubble, rawText, f.citations);
      if (this.tts) this.speak(rawText);
      (f.warnings || []).forEach(w => this.add('warn', w));
      if (f.citations?.length) {
        const s = document.createElement('div');
        s.className = 'src';
        f.citations.forEach(c => {
          const a = document.createElement('a');
          a.className = 'pill'; a.href = c.url; a.target = '_blank'; a.rel = 'noopener';
          a.textContent = (c.id ? `[${c.id}] ` : '') + (c.title || 'Open page').slice(0, 38) + ' ↗';
          s.append(a);
        });
        this.log.append(s);
      }
      const act = document.createElement('div');
      act.className = 'actions';
      if (!f.abstained && f.route === 'informational') {
        const b = document.createElement('button');
        b.className = 'pill'; b.type = 'button'; b.textContent = STR[this.lang].simple;
        b.onclick = () => { b.remove(); this.ask('Explain in very simple words: ' + this.last); };
        act.append(b);
      }
      if ('speechSynthesis' in window) {
        const spk = document.createElement('button');
        spk.className = 'pill'; spk.type = 'button'; spk.textContent = '🔊 ' + STR[this.lang].speakMsg;
        spk.onclick = () => this.speak(rawText);
        act.append(spk);
      }
      const fb = document.createElement('div');
      fb.className = 'fb';
      const up = document.createElement('button'); up.type = 'button'; up.ariaLabel = 'Helpful'; up.textContent = '👍';
      const dn = document.createElement('button'); dn.type = 'button'; dn.ariaLabel = 'Not helpful'; dn.textContent = '👎';
      up.onclick = () => this.sendFeedback(1, fb);
      dn.onclick = () => this.sendFeedback(-1, fb);
      fb.append(up, dn);
      act.append(fb);
      this.log.append(act);
      if (f.suggestions) this.chips(f.suggestions);
      this.log.scrollTop = 1e9;
    }
  }
  if (!customElements.get('au-saathi')) {
    customElements.define('au-saathi', AUSaathi);
    document.body.append(document.createElement('au-saathi'));
  }
})();
