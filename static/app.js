let aktualniModel = '';
let dostupneModely = [];
let vybraneSoubory = [];
// ID aktuální konverzace; po obnovení stránky se zatím začne nový chat.
let aktivniKonverzaceId = null;
let aktivniRequestId = null;
let probihaOdesilaniDotazu = false;
let posledniOdpovedProExport = '';
let aktualniZpravy = [];

function zobrazToast(zprava, error = false) {
    const toast = document.getElementById('toast');
    toast.textContent = zprava;
    toast.className = 'toast' + (error ? ' error' : '');
    toast.classList.add('show');
    clearTimeout(toast._timeout);
    toast._timeout = setTimeout(() => toast.classList.remove('show'), 4000);
}

// ====== VÝBĚR SLOŽKY PŘES DIALOG ======
async function otevritDialogSlozky() {
    try {
        zobrazToast('⏳ Otevírám systémové okno pro výběr složky...');
        const res = await fetch('/api/vybrat-slozku');
        const data = await res.json();

        if (data.status === 'ok' && data.cesta) {
            // Vybraná složka se rovnou připojí; stejné tlačítko už znovu neotevírá dialog.
            await pridatSlozku(data.cesta);
        } else if (data.status === 'cancel') {
            zobrazToast('Výběr složky byl zrušen.');
        } else {
            zobrazToast(data.zprava || 'Nepodařilo se otevřít dialog.', true);
        }
    } catch (e) {
        zobrazToast('❌ Chyba při komunikaci s dialogem pro výběr složky.', true);
    }
}

// ====== ZPRACOVÁNÍ GPU ======
async function nactiGpuInfo() {
    try {
        const res = await fetch('/api/gpu-info');
        const data = await res.json();
        const status = document.getElementById('gpuStatus');
        const detail = document.getElementById('gpuDetail');
        const checkbox = document.getElementById('gpuPovolen');
        
        if (data.dostupna) {
            status.textContent = `✅ ${data.nazev}`;
            
            if (data.cuda) {
                detail.innerHTML = '💡 NVIDIA GPU – akcelerace by měla fungovat.';
                checkbox.disabled = false;
            } else {
                detail.innerHTML = `⚠️ ${data.doporuceni} <a href="https://ollama.com" target="_blank" style="color:#58a6ff;">Stáhnout Ollamu</a>`;
                checkbox.disabled = true;
                checkbox.checked = false;
            }
        } else {
            status.textContent = '❌ Žádná GPU';
            detail.innerHTML = 'Model poběží na CPU.';
            checkbox.disabled = true;
            checkbox.checked = false;
        }
    } catch (e) {
        console.error('Chyba GPU:', e);
        document.getElementById('gpuStatus').textContent = '❌ Nelze detekovat';
    }
}

// ====== KOMPATIBILITA LOKÁLNÍHO CPU BACKENDU ======
async function nactiBackendInfo() {
    const status = document.getElementById('nativeBackendStatus');
    if (!status) return;
    try {
        const res = await fetch('/api/backend-info', { cache: 'no-store' });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || 'HTTP ' + res.status);
        const cpu = data.cpu || {};
        const processor = cpu.processor || 'Neznámý procesor';
        const features = [];
        if (cpu.avx) features.push('AVX');
        if (cpu.avx2) features.push('AVX2');
        if (cpu.fma) features.push('FMA');
        if (cpu.f16c) features.push('F16C');
        const cpuLine = processor + ' · ' + (features.length ? features.join(', ') : 'bez detekovaných AVX rozšíření');
        status.textContent = (data.compatible ? '✅ ' : '⚠️ ') + cpuLine + '\n' + (data.message || 'Stav backendu není znám.');
        status.style.whiteSpace = 'pre-line';
        status.style.color = data.compatible ? '#3fb950' : '#d29922';
    } catch (error) {
        status.textContent = '⚠️ Stav lokálního CPU backendu nelze zjistit: ' + error.message + '. Cloudové modely mohou fungovat dál.';
        status.style.color = '#d29922';
    }
}

// ====== NAČTENÍ KONFIGURACE ======
async function nactiKonfiguraci() {
    try {
        const res = await fetch('/api/config');
        const data = await res.json();
        nactiVyberEmbeddingModelu(data);
        const select = document.getElementById('modelSelect');
        select.innerHTML = '';
        
        let prvniModel = null;
        let prvniModelValue = null;
        
        // Cloudové modely
        const apiModely = ['gemini', 'deepseek', 'openai', 'claude'];
        const dostupneApi = apiModely.filter(m => data.dostupne_modele.some(d => d.id === m));
        
        if (dostupneApi.length > 0) {
            const group = document.createElement('optgroup');
            group.label = '☁️ Cloudové modely';
            dostupneApi.forEach(m => {
                const opt = document.createElement('option');
                opt.value = m;
                const zaznam = data.dostupne_modele.find(d => d.id === m);
                opt.textContent = m.charAt(0).toUpperCase() + m.slice(1) + (zaznam?.ma_klic ? ' 🔑' : ' (chybí klíč)');
                group.appendChild(opt);
                if (!prvniModel) { prvniModel = opt.textContent; prvniModelValue = m; }
            });
            select.appendChild(group);
        }
        
        // Lokální modely
        const lokalniModely = data.dostupne_modele.filter(d => typeof d === 'object' && d.typ === 'lokalni');
        if (lokalniModely.length > 0) {
            const group = document.createElement('optgroup');
            group.label = '📁 Lokální modely';
            lokalniModely.forEach(m => {
                const opt = document.createElement('option');
                opt.value = m.id;
                opt.textContent = m.nazev;
                group.appendChild(opt);
                if (!prvniModel) { prvniModel = opt.textContent; prvniModelValue = m.id; }
            });
            select.appendChild(group);
        }

        // Ollama
        const ollamaModely = data.dostupne_modele.filter(d => d.typ === 'ollama');
        if (ollamaModely.length > 0) {
            const group = document.createElement('optgroup');
            group.label = '🦙 Ollama';
            ollamaModely.forEach(m => {
                const opt = document.createElement('option');
                opt.value = m.id;
                opt.textContent = m.nazev;
                group.appendChild(opt);
                if (!prvniModel) { prvniModel = opt.textContent; prvniModelValue = m.id; }
            });
            select.appendChild(group);
        }

        if (!prvniModel) {
            select.innerHTML = '<option value="">❌ Žádný model nenalezen</option>';
            document.getElementById('modelStatus').textContent = '⚠️ Vlož API klíč nebo model do složky modely/';
        } else {
            const vychozi = data.config.vychozi_model || prvniModelValue;
            select.value = vychozi;
            aktualniModel = vychozi;
            const displayName = select.options[select.selectedIndex]?.text || vychozi;
            document.getElementById('modelStatus').textContent = `📍 ${displayName}`;
            document.getElementById('aktivniModel').textContent = `🔹 ${displayName}`;
        }
        
        document.getElementById('systemPrompt').value = data.config.system_prompt || '';
        document.getElementById('internetPovolen').checked = data.config.internet || false;
        document.getElementById('gpuPovolen').checked = data.config.pouzit_gpu || false;
        
        document.getElementById('nCtx').value = data.config.n_ctx || 2048;
        document.getElementById('nThreads').value = data.config.n_threads || 4;
        document.getElementById('maxQueryChars').value = data.config.max_query_chars || 40000;
        document.getElementById('maxHistoryChars').value = data.config.max_history_chars || 60000;
        document.getElementById('maxHistoryMessages').value = data.config.max_history_messages || 30;
        document.getElementById('maxAttachmentContextChars').value = data.config.max_attachment_context_chars || 30000;
        document.getElementById('cloudContextTokens').value = data.config.cloud_context_tokens || 32768;
        document.getElementById('responseReserveTokens').value = data.config.response_reserve_tokens || 4096;
        
        nactiSlozky();
        nactiPamet();
        nactiGpuInfo();
        nactiBackendInfo(); 
        
    } catch (e) {
        console.error('Chyba načítání konfigurace:', e);
        zobrazToast('Chyba načítání konfigurace', true);
    }
}

// ====== EMBEDDINGOVÝ MODEL PAMĚTI ======
function nactiVyberEmbeddingModelu(data) {
    const select = document.getElementById('embeddingModelSelect');
    const status = document.getElementById('embeddingModelStatus');
    const modely = data.dostupne_embedding_modely || [];
    select.replaceChildren();

    if (!modely.length) {
        select.add(new Option('❌ Nenalezen žádný embeddingový model', ''));
        select.disabled = true;
        document.getElementById('reindexMemoryButton').disabled = true;
        status.textContent = 'Vlož soubor .gguf do modely/auxiliary/embeddings/ a restartuj aplikaci.';
        return;
    }

    select.disabled = false;
    document.getElementById('reindexMemoryButton').disabled = false;
    modely.forEach(model => {
        const velikost = model.velikost ? ' (' + (model.velikost / (1024 ** 3)).toFixed(2) + ' GB)' : '';
        select.add(new Option(model.nazev + velikost, model.id));
    });
    const vychozi = data.config.embedding_model || modely[0].id;
    select.value = modely.some(model => model.id === vychozi) ? vychozi : modely[0].id;
    status.textContent = select.value === vychozi
        ? 'Zvolený model se používá pro nové zápisy a vyhledávání v paměti.'
        : 'Uložený model nebyl nalezen. Nastavuji první dostupný model.';
    if (select.value !== vychozi) ulozEmbeddingModel();
}

async function ulozEmbeddingModel() {
    const select = document.getElementById('embeddingModelSelect');
    const model = select.value;
    if (!model) return;
    select.disabled = true;
    try {
        const res = await fetch('/api/config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ embedding_model: model })
        });
        const data = await res.json();
        if (!res.ok || data.status !== 'ok') throw new Error(data.zprava || 'HTTP ' + res.status);
        document.getElementById('embeddingModelStatus').textContent =
            'Model změněn. Starší vektory jsou vytvořené jiným modelem; přepočítej paměť tlačítkem níže.';
        zobrazToast('✅ Embeddingový model uložen');
    } catch (error) {
        zobrazToast('❌ Model se nepodařilo uložit: ' + error.message, true);
        await nactiKonfiguraci();
    } finally {
        select.disabled = false;
    }
}

async function preindexujPamet() {
    const button = document.getElementById('reindexMemoryButton');
    const status = document.getElementById('embeddingModelStatus');
    if (!confirm('Přepočítat všechny uložené vzpomínky zvoleným embeddingovým modelem? U větší paměti to může chvíli trvat.')) return;
    button.disabled = true;
    status.textContent = '⏳ Přepočítávám vektory paměti…';
    try {
        const res = await fetch('/api/pamet/reindex', { method: 'POST' });
        const data = await res.json();
        if (!res.ok || data.status !== 'ok') throw new Error(data.zprava || 'HTTP ' + res.status);
        status.textContent = data.zprava;
        zobrazToast('✅ ' + data.zprava);
    } catch (error) {
        status.textContent = 'Přepočet se nezdařil.';
        zobrazToast('❌ ' + error.message, true);
    } finally {
        button.disabled = false;
    }
}

// ====== ULOŽENÍ API KLÍČE ======
async function ulozKlic() {
    const klic = document.getElementById('apiKlic').value.trim();
    const model = document.getElementById('modelSelect').value;
    
    if (!klic) { zobrazToast('❌ Vlož API klíč!', true); return; }
    
    const apiModely = ['gemini', 'deepseek', 'openai', 'claude'];
    if (!apiModely.includes(model)) { 
        zobrazToast('❌ Pro tento model není potřeba API klíč (nebo vyber cloudový model)', true); 
        return; 
    }
    
    try {
        const res = await fetch('/api/config/keys', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ provider: model, key: klic })
        });
        const data = await res.json();
        
        if (data.status === 'ok') {
            zobrazToast(`✅ Klíč pro ${model} byl úspěšně uložen.`);
            document.getElementById('apiKlic').value = '';
            setTimeout(nactiKonfiguraci, 1000);
        } else {
            zobrazToast(`❌ Chyba: ${data.zprava}`, true);
        }
    } catch (e) {
        zobrazToast('❌ Chyba komunikace se serverem.', true);
    }
}

// ====== ULOŽENÍ PROMPTU ======
async function ulozPrompt() {
    const prompt = document.getElementById('systemPrompt').value.trim();
    if (!prompt) { zobrazToast('❌ Zadej prompt!', true); return; }
    try {
        await fetch('/api/prompt', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ prompt: prompt })
        });
        zobrazToast('✅ Prompt uložen');
    } catch (e) {
        zobrazToast('❌ Chyba při ukládání promptu', true);
    }
}

// ====== TOGGLY (INTERNET, GPU) ======
async function ulozInternet() {
    const povolen = document.getElementById('internetPovolen').checked;
    try {
        const res = await fetch('/api/config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ internet: povolen })
        });
        const data = await res.json();
        if (!res.ok || data.status !== 'ok') {
            throw new Error(data.zprava || 'HTTP ' + res.status);
        }
        zobrazToast(povolen ? '✅ Internet povolen' : 'Internet zakázán');
    } catch (e) {
        document.getElementById('internetPovolen').checked = !povolen;
        zobrazToast('❌ Internet se nepodařilo uložit: ' + e.message, true);
    }
}

async function ulozGpu() {
    const povolen = document.getElementById('gpuPovolen').checked;
    try {
        await fetch('/api/config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ pouzit_gpu: povolen })
        });
        zobrazToast(povolen ? '✅ GPU povolena' : '❌ GPU zakázána');
    } catch (e) {
        zobrazToast('❌ Chyba', true);
    }
}

async function ulozVykon() {
    const n_ctx = parseInt(document.getElementById('nCtx').value);
    const n_threads = parseInt(document.getElementById('nThreads').value);
    if (isNaN(n_ctx) || isNaN(n_threads)) { zobrazToast('❌ Zadej platná čísla', true); return; }
    
    try {
        await fetch('/api/config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ n_ctx: n_ctx, n_threads: n_threads })
        });
        zobrazToast('✅ Výkon uložen. (Změna se projeví při dalším dotazu)');
    } catch (e) {
        zobrazToast('❌ Chyba při ukládání', true);
    }
}

async function ulozLimityKontextu() {
    const ids = {
        max_query_chars: 'maxQueryChars',
        max_history_chars: 'maxHistoryChars',
        max_history_messages: 'maxHistoryMessages',
        max_attachment_context_chars: 'maxAttachmentContextChars',
        cloud_context_tokens: 'cloudContextTokens',
        response_reserve_tokens: 'responseReserveTokens'
    };
    const values = {};
    for (const [key, id] of Object.entries(ids)) {
        const value = Number(document.getElementById(id).value);
        if (!Number.isInteger(value) || value <= 0) {
            zobrazToast('❌ Zkontroluj číselné limity kontextu.', true);
            return;
        }
        values[key] = value;
    }
    try {
        const res = await fetch('/api/config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(values)
        });
        const data = await res.json();
        if (!res.ok || data.status !== 'ok') throw new Error(data.zprava || 'HTTP ' + res.status);
        zobrazToast('✅ Limity kontextu uloženy. Projeví se při dalších požadavcích.');
    } catch (error) {
        zobrazToast('❌ Limity se nepodařilo uložit: ' + error.message, true);
        await nactiKonfiguraci();
    }
}

// ====== SLOŽKY ======
async function pridatSlozku(vybranaCesta = null) {
    const cesta = (vybranaCesta || document.getElementById('slozkaCesta').value).trim();
    if (!cesta) { zobrazToast('❌ Zadej cestu ke složce!', true); return; }
    try {
        const res = await fetch('/api/slozka', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ cesta: cesta })
        });
        const data = await res.json();
        if (data.status === 'ok') {
            zobrazToast(`✅ ${data.zprava}`);
            document.getElementById('slozkaCesta').value = '';
            const aktualniSlozky = await nactiSlozky();
            const ulozenaCesta = cesta.replace(/\\/g, '/').toLowerCase();
            const jeViditelna = aktualniSlozky.some(s =>
                String(s.cesta || '').replace(/\\/g, '/').toLowerCase() === ulozenaCesta
            );
            if (!jeViditelna) {
                zobrazToast('⚠️ Server složku přijal, ale seznam ji zatím nevrací. Zkontroluj prosím konfiguraci.', true);
                return;
            }
            nactiPamet();
        } else {
            zobrazToast(`❌ ${data.zprava}`, true);
        }
    } catch (e) {
        zobrazToast('❌ Chyba při přidávání složky', true);
    }
}

async function nactiSlozky() {
    try {
        const res = await fetch('/api/slozky', { cache: 'no-store' });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        if (!Array.isArray(data)) throw new Error('Neplatná odpověď seznamu složek');
        const list = document.getElementById('slozkyList');
        if (data.length === 0) {
            list.innerHTML = '<span style="color:#8b949e;">Žádné připojené složky</span>';
        } else {
            list.innerHTML = data.map(s => `
                <div class="slozka-polozka">
                    <span class="cesta">📁 ${s.cesta} ${s.chybi ? '⚠️' : ''}</span>
                    <span class="pocet">${s.pocet || 0} souborů</span>
                    <span class="smazat" onclick="odebratSlozku('${s.cesta.replace(/\\/g, '\\\\')}')">✕</span>
                </div>
            `).join('');
        }
        return data;
    } catch (e) {
        console.error('Chyba načítání složek:', e);
        zobrazToast('❌ Seznam připojených složek se nepodařilo načíst.', true);
        return [];
    }
}

async function odebratSlozku(cesta) {
    try {
        await fetch('/api/slozka', {
            method: 'DELETE',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ cesta: cesta })
        });
        nactiSlozky();
        zobrazToast('✅ Složka odebrána');
    } catch (e) {
        zobrazToast('❌ Chyba při odebírání', true);
    }
}

// ====== NAHRÁVÁNÍ SOUBORŮ ======
function formatVelikostiSouboru(bytes) {
    if (bytes < 1024) return bytes + ' B';
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' kB';
    return (bytes / (1024 * 1024)).toFixed(2) + ' MB';
}

function ikonaPrilohy(pripona) {
    const ikony = {
        '.pdf': '📕', '.docx': '📘', '.odt': '📘',
        '.htm': '🌐', '.html': '🌐', '.css': '🎨', '.js': '📜',
        '.xlsx': '📗', '.ods': '📗', '.csv': '📊',
        '.pptx': '📙', '.odp': '📙',
        '.py': '🐍', '.md': '📝', '.txt': '📄'
    };
    return ikony[pripona] || '📎';
}

function vykresliPrilohu() {
    const kontejner = document.getElementById('attachmentPreview');
    if (!kontejner) return;
    kontejner.replaceChildren();

    if (!vybraneSoubory.length) {
        kontejner.hidden = true;
        return;
    }

    vybraneSoubory.forEach((soubor, index) => {
        const pripona = '.' + (soubor.name.split('.').pop() || '').toLowerCase();
        const karta = document.createElement('div');
        karta.className = 'attachment-card';

        const ikona = document.createElement('span');
        ikona.className = 'attachment-icon';
        ikona.textContent = ikonaPrilohy(pripona);

        const informace = document.createElement('div');
        informace.className = 'attachment-details';
        const nazev = document.createElement('strong');
        nazev.textContent = soubor.name;
        nazev.title = soubor.name;
        const metadata = document.createElement('span');
        metadata.textContent = pripona.replace('.', '').toUpperCase() + ' · ' + formatVelikostiSouboru(soubor.size);
        informace.append(nazev, metadata);

        const odebrat = document.createElement('button');
        odebrat.type = 'button';
        odebrat.className = 'attachment-remove';
        odebrat.textContent = '✕';
        odebrat.title = 'Odebrat přílohu';
        odebrat.setAttribute('aria-label', 'Odebrat přílohu ' + soubor.name);
        odebrat.addEventListener('click', () => odeberPrilohu(index));

        karta.append(ikona, informace, odebrat);
        kontejner.appendChild(karta);
    });
    kontejner.hidden = false;
}

function odeberPrilohu(index) {
    vybraneSoubory.splice(index, 1);
    document.getElementById('fileInput').value = '';
    vykresliPrilohu();
}

function nastavPrilohy(soubory) {
    const nove = Array.from(soubory || []);
    if (!nove.length) return;
    const maxPocet = 10;
    const zbyvajici = Math.max(0, maxPocet - vybraneSoubory.length);
    const prijate = nove.slice(0, zbyvajici);
    const klice = new Set(vybraneSoubory.map(s => s.name + ':' + s.size + ':' + s.lastModified));
    prijate.forEach(soubor => {
        const klic = soubor.name + ':' + soubor.size + ':' + soubor.lastModified;
        if (!klice.has(klic)) {
            vybraneSoubory.push(soubor);
            klice.add(klic);
        }
    });
    document.getElementById('fileInput').value = '';
    vykresliPrilohu();
    if (nove.length > prijate.length) {
        zobrazToast('Lze přiložit nejvýše 10 souborů. Další soubory nebyly přidány.', true);
    } else {
        zobrazToast('📎 Připojeno souborů: ' + vybraneSoubory.length);
    }
}

document.getElementById('fileInput').addEventListener('change', function(e) {
    nastavPrilohy(e.target.files);
});

// Zabraň výchozímu otevření přetažených souborů prohlížečem mimo chat.
// Samotné připojení souboru zůstává povolené pouze v chatDropZone.
window.addEventListener('dragover', event => {
    if (obsahujePretahovanySoubor(event)) event.preventDefault();
});

window.addEventListener('drop', event => {
    if (obsahujePretahovanySoubor(event)) event.preventDefault();
});

// Přetažení souboru lze zahájit i ukončit kdekoli v prostoru chatu.
const chatDropZone = document.querySelector('.chat');
const dropOverlay = document.getElementById('fileDropOverlay');
let hloubkaPretazeniSouboru = 0;

function obsahujePretahovanySoubor(event) {
    return event.dataTransfer && Array.from(event.dataTransfer.types || []).includes('Files');
}

chatDropZone.addEventListener('dragenter', event => {
    if (!obsahujePretahovanySoubor(event)) return;
    event.preventDefault();
    hloubkaPretazeniSouboru++;
    chatDropZone.classList.add('file-drag-active');
    dropOverlay.hidden = false;
});

chatDropZone.addEventListener('dragover', event => {
    if (!obsahujePretahovanySoubor(event)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = 'copy';
});

chatDropZone.addEventListener('dragleave', event => {
    if (!obsahujePretahovanySoubor(event)) return;
    event.preventDefault();
    hloubkaPretazeniSouboru = Math.max(0, hloubkaPretazeniSouboru - 1);
    if (hloubkaPretazeniSouboru === 0) {
        chatDropZone.classList.remove('file-drag-active');
        dropOverlay.hidden = true;
    }
});

chatDropZone.addEventListener('drop', event => {
    if (!obsahujePretahovanySoubor(event)) return;
    event.preventDefault();
    hloubkaPretazeniSouboru = 0;
    chatDropZone.classList.remove('file-drag-active');
    dropOverlay.hidden = true;

    const soubory = Array.from(event.dataTransfer.files || []);
    if (!soubory.length) return;
    nastavPrilohy(soubory);
});

// ====== ODESLÁNÍ ZPRÁVY ======
async function poslatDotaz(options = {}) {
    const input = document.getElementById('userInput');
    let dotaz = input.value.trim();
    
    if (!dotaz && !vybraneSoubory.length) return;
    
    input.value = '';
    input.style.height = 'auto';
    
    // Zjištění explicitního hledání přes //
    let force_search = Boolean(options.forceSearch);
    if (dotaz.startsWith('//')) {
        force_search = true;
        dotaz = dotaz.substring(2).trim();
    }

    const select = document.getElementById('modelSelect');
    if (options.model) {
        select.value = options.model;
        if (select.value !== options.model) {
            zobrazToast("Původní model už není dostupný. Vyber jiný model a odešli upravený dotaz ručně.", true);
            return;
        }
    }
    const model = select.value;
    const selectedOption = select.options[select.selectedIndex];
    
    if (!model) { zobrazToast('❌ Není vybraný žádný model', true); return; }
    if (probihaOdesilaniDotazu) return;
    probihaOdesilaniDotazu = true;
    
    const messages = document.getElementById('messages');
    const souboryKOdeslani = [...vybraneSoubory];
    const detailPrilohy = souboryKOdeslani.map(soubor =>
        `<div class="message-attachment">${ikonaPrilohy('.' + (soubor.name.split('.').pop() || '').toLowerCase())} <span>${escapeHtml(soubor.name)}</span> <small>${formatVelikostiSouboru(soubor.size)}</small></div>`
    ).join('');
    messages.insertAdjacentHTML('beforeend', `<div class="message user">${escapeHtml(dotaz)}${detailPrilohy}<span class="time">${new Date().toLocaleTimeString()}</span></div>`);
    messages.scrollTop = messages.scrollHeight;
    document.getElementById('statusText').textContent = '⏳ Přemýšlím...';
    
    const formData = new FormData();
    aktivniRequestId = crypto.randomUUID();
    formData.append('request_id', aktivniRequestId);
    formData.append('dotaz', dotaz);
    formData.append('model', model);
    formData.append('force_search', force_search);
    if (aktivniKonverzaceId) formData.append('conversation_id', aktivniKonverzaceId);
    if (options.branchMode) {
        formData.append('branch_mode', 'true');
        if (options.parentMessageId) formData.append('parent_message_id', options.parentMessageId);
        if (options.sourceMessageId) formData.append('source_message_id', options.sourceMessageId);
    }
    souboryKOdeslani.forEach(soubor => formData.append('files', soubor));

    vybraneSoubory = [];
    document.getElementById('fileInput').value = '';
    vykresliPrilohu();

    const tlacitkoOdeslat = document.querySelector('.chat-input button:last-child');
    const puvodniTextTlacitka = tlacitkoOdeslat ? tlacitkoOdeslat.textContent : '';
    if (tlacitkoOdeslat) {
        tlacitkoOdeslat.disabled = true;
        tlacitkoOdeslat.textContent = '⏳ Odesílám…';
    }
    const tlacitkoZastavit = document.getElementById("stopRequestButton");
    if (tlacitkoZastavit) tlacitkoZastavit.hidden = false;

    try {
        const res = await fetch('/api/chat', {
            method: 'POST',
            body: formData
        });
        const data = await res.json();
        // I při chybě ukládání odpovědi může být uživatelská zpráva už uložena.
        // Zachováme proto ID konverzace i pro případné pokračování.
        if (data.conversation_id) aktivniKonverzaceId = data.conversation_id;
        if (typeof data.odpoved === 'string' && data.status !== 'failed') {
            posledniOdpovedProExport = data.odpoved;
        }
        if (!res.ok) {
            throw new Error(data.odpoved || `Server vrátil chybu HTTP ${res.status}`);
        }

        if (data.conversation_id) await otevriKonverzaci(data.conversation_id);
        document.getElementById('statusText').textContent =
            data.status === 'interrupted' ? '⏹ Požadavek přerušen' :
            (data.status === 'failed' ? '❌ Odpověď se nepodařila' : '✅ Hotovo');
        nactiPamet();
        await nactiKonverzace();
        
        // Detekce typických vzorů "přemýšlení"
        // 1. Bloky mezi OTAZKA: a ODPOVED:
        // 2. Věty začínající slovy Nyní, Znovu, Analýza, Rozbor, Tato odpověď, Při tvorbě

    } catch (err) {
        messages.insertAdjacentHTML('beforeend', `<div class="message assistant" style="color:#f85149;">❌ Chyba: ${escapeHtml(err.message)}</div>`);
        document.getElementById('statusText').textContent = '❌ Chyba';
        zobrazToast(err.message || '❌ Chyba komunikace se serverem', true);
    } finally {
        probihaOdesilaniDotazu = false;
        aktivniRequestId = null;
        if (tlacitkoZastavit) tlacitkoZastavit.hidden = true;
        if (tlacitkoOdeslat) {
            tlacitkoOdeslat.disabled = false;
            tlacitkoOdeslat.textContent = puvodniTextTlacitka;
        }
    }
}



async function exportujObsah(content, format, filename, targetContainer, button = null) {
    if (!content || !content.trim()) { zobrazToast("Není co exportovat.", true); return; }
    const originalText = button ? button.textContent : "";
    if (button) { button.disabled = true; button.textContent = "⏳ Exportuji…"; }
    try {
        const res = await fetch("/api/artifacts", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ content, format, filename })
        });
        const data = await res.json();
        if (!res.ok || data.status !== "ok") throw new Error(data.message || "HTTP " + res.status);
        const link = document.createElement("a");
        link.href = data.download_url + "?name=" + encodeURIComponent(data.filename);
        link.download = data.filename; link.className = "message-attachment";
        link.textContent = "⬇ " + data.filename;
        if (targetContainer) targetContainer.appendChild(link);
        else {
            const notice = document.createElement("div");
            notice.className = "message assistant artifact-notice";
            notice.append("Soubor vytvořen: ", link);
            document.getElementById("messages").appendChild(notice);
        }
        link.click(); zobrazToast("✅ Soubor vytvořen: " + data.filename);
    } catch (error) {
        zobrazToast("❌ Soubor se nepodařilo vytvořit: " + error.message, true);
    } finally {
        if (button) { button.disabled = false; button.textContent = originalText; }
    }
}

async function exportujOdpoved(message, index, button) {
    const format = document.getElementById("artifactFormat").value;
    await exportujObsah(message.content || "", format, "odpoved-" + (index + 1), button.parentElement, button);
}

async function exportujCeleVlakno() {
    if (!aktivniKonverzaceId || !aktualniZpravy.length) {
        zobrazToast("Nejprve otevři konverzaci, kterou chceš exportovat.", true); return;
    }
    const content = aktualniZpravy.map(message => {
        const role = message.role === "user" ? "Uživatel" : "Asistent";
        const attachments = (message.attachments || []).map(item => "[Příloha: " + item.original_name + "]").join("\n");
        const timestamp = message.created_at ? " (" + message.created_at + ")" : "";
        return "## " + role + timestamp + "\n\n" + (message.content || "") +
            (attachments ? "\n\n" + attachments : "");
    }).join("\n\n---\n\n");
    const format = document.getElementById("artifactFormat").value;
    await exportujObsah(content, format, "konverzace", document.getElementById("messages"),
        document.getElementById("createArtifactButton"));
}
// ====== SPRÁVA HISTORIE KONVERZACÍ ======
let posledniPanel = "conversations";
let pretahovanaKonverzace = null;

function prepniPanel(panel) {
    posledniPanel = panel === "settings" ? "settings" : "conversations";
    document.getElementById("conversationsPanel").hidden = posledniPanel !== "conversations";
    document.getElementById("settingsPanel").hidden = posledniPanel !== "settings";
    document.getElementById("conversationsTab").classList.toggle("active", posledniPanel === "conversations");
    document.getElementById("settingsTab").classList.toggle("active", posledniPanel === "settings");
    document.getElementById("sidebarSectionTitle").textContent =
        posledniPanel === "settings" ? "Nastavení" : "Konverzace";
}

function novyChat() {
    aktivniKonverzaceId = null;
    aktualniZpravy = [];
    posledniOdpovedProExport = '';
    document.getElementById("messages").innerHTML =
        '<div class="message assistant">👋 Ahoj! Zeptej se mě na cokoli. Mám přístup k tvé paměti a připojeným složkám.<span class="time">Právě teď</span></div>';
    document.getElementById("statusText").textContent = "✅ Nová konverzace";
    document.getElementById("userInput").focus();
    nactiKonverzace();
}

async function prejmenujKonverzaci(conversationId, currentTitle) {
    const novyNazev = prompt("Zadej nový název chatu:", currentTitle || "");
    if (novyNazev === null) return;
    const title = novyNazev.trim();
    if (!title) {
        zobrazToast("Název chatu nesmí být prázdný.", true);
        return;
    }
    if (title.length > 200) {
        zobrazToast("Název chatu může mít nejvýše 200 znaků.", true);
        return;
    }
    try {
        const res = await fetch("/api/conversations/" + encodeURIComponent(conversationId), {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ title })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "HTTP " + res.status);
        await nactiKonverzace();
        zobrazToast("Název chatu byl změněn.");
    } catch (error) {
        zobrazToast("Chat se nepodařilo přejmenovat: " + error.message, true);
    }
}

async function smazKonverzaci(conversationId, title) {
    if (probihaOdesilaniDotazu && aktivniKonverzaceId === conversationId) {
        zobrazToast("Tento chat se právě používá. Počkej na dokončení odpovědi.", true);
        return;
    }
    const nazev = title || "Nová konverzace";
    if (!confirm(
        'Opravdu chceš trvale smazat chat "' + nazev +
        '"? Smažou se také jeho zprávy a nahrané přílohy. Tuto akci nelze vrátit.'
    )) return;

    try {
        const res = await fetch("/api/conversations/" + encodeURIComponent(conversationId), {
            method: "DELETE"
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "HTTP " + res.status);

        if (aktivniKonverzaceId === conversationId) {
            aktivniKonverzaceId = null;
            posledniOdpovedProExport = '';
            document.getElementById("messages").innerHTML =
                '<div class="message assistant">👋 Ahoj! Zeptej se mě na cokoli. Mám přístup k tvé paměti a připojeným složkám.<span class="time">Právě teď</span></div>';
            document.getElementById("statusText").textContent = "✅ Chat smazán";
        }
        await nactiKonverzace();
        zobrazToast("🗑️ Chat byl smazán");
    } catch (error) {
        zobrazToast("Chat se nepodařilo smazat: " + error.message, true);
    }
}

function vytvorPolozkuKonverzace(conversation, pinned) {
    const item = document.createElement("div");
    item.className = "conversation-item" +
        (conversation.id === aktivniKonverzaceId ? " active" : "");
    item.dataset.id = conversation.id;
    item.draggable = pinned && !document.getElementById("conversationSearch").value.trim();

    const open = document.createElement("button");
    open.type = "button";
    open.className = "conversation-open";
    open.textContent = conversation.title || "Nová konverzace";
    open.title = (conversation.title || "Nová konverzace") +
        " · " + conversation.message_count + " zpráv";
    open.addEventListener("click", () => otevriKonverzaci(conversation.id));

    const pin = document.createElement("button");
    pin.type = "button";
    pin.className = "conversation-pin";
    pin.textContent = pinned ? "📌" : "📍";
    pin.title = pinned ? "Odepnout konverzaci" : "Připnout konverzaci";
    pin.setAttribute("aria-label", pin.title);
    pin.addEventListener("click", () => zmenPripnuti(conversation.id, !pinned));

    const rename = document.createElement("button");
    rename.type = "button";
    rename.className = "conversation-rename";
    rename.textContent = "✎";
    rename.title = "Přejmenovat chat";
    rename.setAttribute("aria-label", "Přejmenovat chat " + (conversation.title || "Nová konverzace"));
    rename.addEventListener("click", () => prejmenujKonverzaci(
        conversation.id, conversation.title
    ));

    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "conversation-delete";
    remove.textContent = "✕";
    remove.title = "Smazat chat";
    remove.setAttribute("aria-label", "Smazat chat " + (conversation.title || "Nová konverzace"));
    remove.addEventListener("click", () => smazKonverzaci(
        conversation.id, conversation.title
    ));

    item.append(open, pin, rename, remove);
    if (pinned) {
        const order = document.createElement("span");
        order.className = "conversation-order";
        order.textContent = String(conversation.pin_order || "");
        item.prepend(order);
    }
    return item;
}

async function nactiKonverzace() {
    const search = document.getElementById("conversationSearch").value.trim();
    try {
        const res = await fetch("/api/conversations?limit=100&q=" + encodeURIComponent(search), {
            cache: "no-store"
        });
        if (!res.ok) throw new Error("HTTP " + res.status);
        const data = await res.json();
        const pinned = data.conversations.filter(item => item.is_pinned);
        const recent = data.conversations.filter(item => !item.is_pinned);
        const pinnedList = document.getElementById("pinnedConversations");
        const recentList = document.getElementById("recentConversations");
        pinnedList.replaceChildren();
        recentList.replaceChildren();

        if (!pinned.length) {
            pinnedList.innerHTML = '<div class="conversation-empty">Zatím žádné připnuté chaty</div>';
        } else {
            pinned.forEach(item => pinnedList.appendChild(
                vytvorPolozkuKonverzace(item, true)
            ));
        }
        if (!recent.length) {
            recentList.innerHTML = '<div class="conversation-empty">Žádné další konverzace</div>';
        } else {
            recent.forEach(item => recentList.appendChild(
                vytvorPolozkuKonverzace(item, false)
            ));
        }
    } catch (error) {
        console.error("Chyba načítání konverzací:", error);
        document.getElementById("recentConversations").innerHTML =
            '<div class="conversation-empty error">Historii se nepodařilo načíst</div>';
    }
}

async function zmenPripnuti(conversationId, pinned) {
    try {
        const res = await fetch("/api/conversations/" + encodeURIComponent(conversationId) + "/pin", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ pinned })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "HTTP " + res.status);
        await nactiKonverzace();
    } catch (error) {
        zobrazToast("Připnutí se nepodařilo: " + error.message, true);
    }
}

async function ulozPoradiPripnutych() {
    const ids = Array.from(
        document.getElementById("pinnedConversations").querySelectorAll(".conversation-item")
    ).map(item => item.dataset.id);
    try {
        const res = await fetch("/api/conversations/pinned-order", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ conversation_ids: ids })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "HTTP " + res.status);
        await nactiKonverzace();
    } catch (error) {
        zobrazToast("Změnu pořadí se nepodařilo uložit: " + error.message, true);
        await nactiKonverzace();
    }
}

async function upravAZnovu(message) {
    const upravenyText = prompt(
        "Uprav původní dotaz. Původní zpráva zůstane zachována:",
        message.content || ""
    );
    if (upravenyText === null) return;
    if (!upravenyText.trim()) {
        zobrazToast("Dotaz nesmí být prázdný.", true);
        return;
    }
    if (probihaOdesilaniDotazu) return;
    let forceSearch = false;
    try {
        forceSearch = Boolean(JSON.parse(message.usage_json || "{}").force_search);
    } catch (_error) {}
    document.getElementById("userInput").value = upravenyText;
    await poslatDotaz({
        branchMode: true,
        parentMessageId: message.parent_message_id || null,
        sourceMessageId: message.id,
        model: message.model,
        forceSearch
    });
}

async function vytvorNovouVetev(message) {
    const navazujiciText = prompt(
        "Zadej nový dotaz pro alternativní pokračování od tohoto místa:",
        ""
    );
    if (navazujiciText === null) return;
    if (!navazujiciText.trim()) {
        zobrazToast("Dotaz nové větve nesmí být prázdný.", true);
        return;
    }
    if (probihaOdesilaniDotazu) return;
    document.getElementById("userInput").value = navazujiciText;
    await poslatDotaz({
        branchMode: true,
        parentMessageId: message.id,
        model: message.model || undefined
    });
}

async function zastavPozadavek() {
    if (!aktivniRequestId) return;
    const button = document.getElementById("stopRequestButton");
    if (button) button.disabled = true;
    document.getElementById("statusText").textContent = "⏹ Přerušuju požadavek…";
    try {
        const res = await fetch("/api/chat/cancel", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ request_id: aktivniRequestId })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "HTTP " + res.status);
        document.getElementById("statusText").textContent = "⏹ Přerušení požadavku přijato…";
    } catch (error) {
        zobrazToast("Požadavek se nepodařilo přerušit: " + error.message, true);
    } finally {
        if (button) button.disabled = false;
    }
}

async function opakujPozadavek(conversationId, userMessageId) {
    if (probihaOdesilaniDotazu) {
        zobrazToast("Počkej na dokončení právě probíhajícího požadavku.", true);
        return;
    }
    if (!confirm("Znovu odeslat původní požadavek? Použije se uložený text, model i původní přílohy.")) return;
    probihaOdesilaniDotazu = true;
    aktivniRequestId = crypto.randomUUID();
    document.getElementById("statusText").textContent = "↻ Opakuji požadavek…";
    const stopButton = document.getElementById("stopRequestButton");
    if (stopButton) stopButton.hidden = false;
    try {
        const res = await fetch(
            "/api/conversations/" + encodeURIComponent(conversationId) +
            "/messages/" + encodeURIComponent(userMessageId) + "/retry",
            {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ request_id: aktivniRequestId })
            }
        );
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || data.odpoved || "HTTP " + res.status);
        await otevriKonverzaci(conversationId);
        document.getElementById("statusText").textContent =
            data.status === "interrupted" ? "⏹ Požadavek přerušen" :
            (data.status === "failed" ? "❌ Opakování selhalo" : "✅ Opakování dokončeno");
        if (data.status === "failed") zobrazToast(data.odpoved || "Opakované generování selhalo.", true);
        else if (data.status === "interrupted") zobrazToast("Opakovaný požadavek byl přerušen.", true);
        else zobrazToast("Odpověď byla znovu vygenerována.");
        nactiPamet();
    } catch (error) {
        zobrazToast("Požadavek se nepodařilo zopakovat: " + error.message, true);
        document.getElementById("statusText").textContent = "❌ Chyba";
    } finally {
        probihaOdesilaniDotazu = false;
        aktivniRequestId = null;
        if (stopButton) stopButton.hidden = true;
    }
}

async function otevriKonverzaci(conversationId) {
    try {
        const res = await fetch("/api/conversations/" + encodeURIComponent(conversationId), {
            cache: "no-store"
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "HTTP " + res.status);
        aktivniKonverzaceId = data.id;
        aktualniZpravy = data.messages || [];
        const messages = document.getElementById("messages");
        messages.replaceChildren();
        const assistantMessages = (data.messages || []).filter(message =>
            message.role === "assistant" && message.status !== "failed" && message.status !== "interrupted"
        );
        posledniOdpovedProExport = assistantMessages.length
            ? (assistantMessages[assistantMessages.length - 1].content || "") : "";

        let poradiOdpovedi = 0;
        (data.messages || []).forEach(message => {
            const wrapper = document.createElement("div");
            wrapper.className = "message " + (message.role === "user" ? "user" : "assistant");
            const body = document.createElement("div");
            body.innerHTML = marked.parse(message.content || "");
            wrapper.appendChild(body);

            (message.attachments || []).forEach(attachment => {
                const link = document.createElement("a");
                link.className = "message-attachment";
                link.href = "/api/attachments/" + encodeURIComponent(attachment.id);
                link.textContent = "📎 " + attachment.original_name +
                    " (" + formatVelikostiSouboru(attachment.size_bytes) + ")";
                link.setAttribute("download", attachment.original_name);
                wrapper.appendChild(link);
            });

            if (message.role === "user") {
                const edit = document.createElement("button");
                edit.type = "button";
                edit.className = "message-action";
                edit.textContent = "✎ Opravit dotaz";
                edit.addEventListener("click", () => upravAZnovu(message));
                wrapper.appendChild(edit);
                const branch = document.createElement("button");
                branch.type = "button";
                branch.className = "message-action";
                branch.textContent = "⑂ Vytvořit novou větev";
                branch.addEventListener("click", () => vytvorNovouVetev(message));
                wrapper.appendChild(branch);
            } else if (message.role === "assistant") {
                const answerIndex = poradiOdpovedi++;
                if (message.parent_message_id) {
                    const retry = document.createElement("button");
                    retry.type = "button";
                    retry.className = "message-action retry";
                    retry.textContent = (message.status === "failed" || message.status === "interrupted")
                        ? "↻ Opakovat požadavek" : "↻ Znovu vygenerovat";
                    retry.addEventListener("click", () => opakujPozadavek(
                        conversationId, message.parent_message_id
                    ));
                    wrapper.appendChild(retry);
                }
                const exportButton = document.createElement("button");
                exportButton.type = "button";
                exportButton.className = "message-action";
                exportButton.textContent = "⬇ Exportovat odpověď";
                exportButton.addEventListener("click", () =>
                    exportujOdpoved(message, answerIndex, exportButton)
                );
                wrapper.appendChild(exportButton);
            }
            if (message.role === "assistant") {
                const branch = document.createElement("button");
                branch.type = "button";
                branch.className = "message-action";
                branch.textContent = "⑂ Vytvořit novou větev";
                branch.addEventListener("click", () => vytvorNovouVetev(message));
                wrapper.appendChild(branch);
            }

            const time = document.createElement("span");
            time.className = "time";
            const parsedDate = new Date(message.created_at);
            time.textContent = Number.isNaN(parsedDate.getTime())
                ? "" : parsedDate.toLocaleString();
            wrapper.appendChild(time);
            messages.appendChild(wrapper);
        });
        if (!data.messages || !data.messages.length) {
            messages.innerHTML = '<div class="message assistant">Tato konverzace zatím neobsahuje zprávy.</div>';
        }
        messages.scrollTop = messages.scrollHeight;
        document.getElementById("statusText").textContent = "📂 Otevřená konverzace";
        await nactiKonverzace();
    } catch (error) {
        zobrazToast("Konverzaci se nepodařilo otevřít: " + error.message, true);
    }
}

document.getElementById("conversationSearch").addEventListener("input", nactiKonverzace);

const pinnedContainer = document.getElementById("pinnedConversations");
pinnedContainer.addEventListener("dragstart", event => {
    const item = event.target.closest(".conversation-item");
    if (!item || !item.draggable) return;
    pretahovanaKonverzace = item;
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", item.dataset.id);
});
pinnedContainer.addEventListener("dragover", event => {
    event.preventDefault();
    const target = event.target.closest(".conversation-item");
    if (!target || !pretahovanaKonverzace || target === pretahovanaKonverzace) return;
    const bounds = target.getBoundingClientRect();
    const after = event.clientY > bounds.top + bounds.height / 2;
    pinnedContainer.insertBefore(
        pretahovanaKonverzace,
        after ? target.nextSibling : target
    );
});
pinnedContainer.addEventListener("drop", async event => {
    event.preventDefault();
    if (!pretahovanaKonverzace) return;
    pretahovanaKonverzace = null;
    await ulozPoradiPripnutych();
});
pinnedContainer.addEventListener("dragend", () => {
    pretahovanaKonverzace = null;
});


// ====== PAMĚŤ ======
async function nactiPamet() {
    try {
        const res = await fetch('/api/pamet');
        const data = await res.json();
        const list = document.getElementById('memoryList');
        if (data.length === 0) {
            list.innerHTML = '<div style="color:#8b949e;font-size:12px;">Zatím žádné vzpomínky</div>';
        } else {
            list.innerHTML = data.map(item => `
                <div class="memory-item">
                    <span class="label">📄 ${item.soubor}</span>
                    <span style="color:#8b949e;">${item.obsah.length > 100 ? item.obsah.slice(0,100)+'...' : item.obsah}</span>
                </div>
            `).join('');
        }
    } catch (e) {
        console.error('Chyba načítání paměti:', e);
    }
}

// Pomocná funkce pro escapování
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// ====== EVENT LISTENERY ======
document.getElementById('modelSelect').addEventListener('change', function() {
    const selectedOption = this.options[this.selectedIndex];
    const displayName = selectedOption?.text || this.value || 'žádný';
    document.getElementById('aktivniModel').textContent = `🔹 ${displayName}`;
    document.getElementById('modelStatus').textContent = `📍 ${displayName}`;
});

document.getElementById('userInput').addEventListener('keydown', function(e) {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); poslatDotaz(); }
});

document.getElementById('userInput').addEventListener('input', function() {
    this.style.height = 'auto';
    this.style.height = Math.min(this.scrollHeight, 150) + 'px';
});

// ====== START APLIKACE ======
prepniPanel("conversations");
nactiKonfiguraci();
nactiKonverzace();
setInterval(nactiPamet, 15000);