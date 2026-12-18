# routes/chat.py
from flask import Blueprint, request, jsonify, send_file
from config import Config
from core.memory import memory_manager
from core.providers import Providers
from core.conversations import conversation_manager, ConversationError
from core.file_processing import extract_document_text
from routes.artifacts import ArtifactError, create_artifact_file
from datetime import datetime
import multiprocessing
import threading
import queue
import requests
import os
import shutil
import tempfile
from werkzeug.utils import secure_filename
import json
import re
from urllib.parse import quote
import hashlib
import uuid
from ddgs import DDGS

chat_bp = Blueprint('chat', __name__)

ARTIFACT_OUTPUT_INSTRUCTIONS = """Pokud uživatel požádá o hotový soubor ke stažení, rozhodni o vhodném formátu podle účelu výstupu a celé relevantní předchozí konverzace, nikoli pouze podle poslední zprávy.
Pokud uživatel formát výslovně určí, dodrž ho. Jinak zvol vhodný formát: interaktivní webová aplikace nebo kalkulačka = HTML; dokumentace, poznámky, README a text určený k dalšímu zpracování = Markdown; dokument pro tisk nebo formální sdílení = PDF; editovatelný kancelářský dokument = DOCX nebo ODT; tabulkový výpočet = XLSX nebo ODS; prezentace = PPTX nebo ODP; samostatný skript = odpovídající zdrojový formát.
Při nejasném účelu nebo nedostatečném kontextu se nejprve doptáš a soubor nevytvářej.
Pokud má být soubor vytvořen, vrať na prvním řádku přesně metadata ve tvaru <!-- MOJEAI_ARTIFACT format=html filename=kalkulacka.html -->. Přípustné formáty: html, py, js, css, json, csv, md, txt, pdf, docx, odt, ods, odp, rtf, xlsx, pptx. Název souboru musí mít odpovídající příponu.
Pro html, py, js, css, json a csv dej za metadata jeden úplný kódový blok označený příslušným jazykem; nepřidávej jiný text. Pro md, txt, pdf, docx, odt, ods, odp, rtf, xlsx a pptx dej za metadata kompletní obsah dokumentu nebo tabulky.
Nevydávej neúplnou ukázku za hotové řešení. Metadata nevypisuj, pokud soubor nevytváříš."""

_AUTO_ARTIFACT_LANGUAGES = {
    "html": "html", "htm": "html",
    "python": "py", "py": "py",
    "javascript": "js", "js": "js",
    "css": "css", "json": "json", "csv": "csv",
}

def _is_explicit_file_request(prompt):
    """Avoid converting ordinary code examples into files."""
    text = (prompt or "").lower()
    asks_to_create = re.search(
        r"\b(vytvoř|vytvor|vytvořit|vytvorit|vygeneruj|napiš|napis|napsat|naprogramuj|udělej|udelej|udělat|udelat|dej|dát|dat|ulož|uloz|stáhni|stahni|chci|potřebuji|potrebuji|připrav|priprav|exportuj|download|create|generate|build|write)\b|\bke\s+stažení\b|\bke\s+stazeni\b",
        text
    )
    names_file = re.search(
        r"\b(soubor\w*|html|pdf|docx|odt|ods|odp|rtf|md|markdown|txt|xlsx|pptx|"
        r"python|javascript|css|json|csv|kalkulačk\w*|kalkulack\w*|stránk\w*|"
        r"strank\w*|aplikac\w*|skript\w*|program\w*|web|word|excel|powerpoint)\b",
        text
    )
    download_phrase = re.search(r"\\bke\\s+stažení\\b|\\bke\\s+stazeni\\b", text)
    return bool(asks_to_create and (names_file or download_phrase))


def _create_requested_artifact(prompt, answer, history=""):
    """Convert an explicit or context-supported file request into a managed artifact."""
    if not _is_explicit_file_request(prompt) or not isinstance(answer, str):
        return answer, None
    pattern = re.compile(
        r"\s*(\x60{3,})(html|htm|python|py|javascript|js|css|json|csv)"
        r"(?:\s+filename=([^\s]+))?\s*\r?\n([\s\S]*?)\r?\n\1\s*",
        re.IGNORECASE
    )
    match = pattern.fullmatch(answer)
    metadata = re.match(
        r"\\s*<!--\\s*MOJEAI_ARTIFACT\\s+format=([a-z0-9]+)\\s+filename=([^\\s>]+)\\s*-->\\s*",
        answer, re.IGNORECASE
    )
    requested_formats = [
        (r"\b(html|htm)\b", "html"),
        (r"\b(pdf)\b", "pdf"),
        (r"\b(docx|word)\b", "docx"),
        (r"\b(odt)\b", "odt"), (r"\b(ods)\b", "ods"),
        (r"\b(odp)\b", "odp"), (r"\b(rtf)\b", "rtf"),
        (r"\b(markdown|md)\b", "md"), (r"\b(txt)\b", "txt"),
        (r"\b(xlsx|excel)\b", "xlsx"), (r"\b(pptx|powerpoint)\b", "pptx"),
    ]
    prompt_format = next(
        (fmt for expression, fmt in requested_formats
         if re.search(expression, prompt, re.IGNORECASE)),
        None
    )
    if metadata:
        fmt = metadata.group(1).lower()
        filename = metadata.group(2)
        content = answer[metadata.end():].strip()
        if fmt in _AUTO_ARTIFACT_LANGUAGES.values():
            code_match = pattern.fullmatch(content)
            if not code_match:
                return answer, None
            content = code_match.group(4)
        elif fmt not in {"pdf", "docx", "odt", "ods", "odp", "rtf", "md", "txt", "xlsx", "pptx"}:
            return answer, None
    elif match:
        fmt = _AUTO_ARTIFACT_LANGUAGES[match.group(2).lower()]
        content = match.group(4)
        filename = match.group(3)
    elif prompt_format in {"pdf", "docx", "odt", "ods", "odp", "rtf", "md", "txt", "xlsx", "pptx"}:
        fmt = prompt_format
        content = answer
        filename = None
    else:
        return answer, None
    if not filename:
        filename = (
            "kalkulacka" if re.search(r"kalkulačk|kalkulack", prompt, re.IGNORECASE)
            else "dokument" if fmt in {"pdf", "docx", "odt", "md", "txt", "rtf"}
            else "vystup"
        )
    try:
        artifact = create_artifact_file(content, fmt, filename)
    except Exception as exc:
        print(f"[VAROVANI] Automatické vytvoření souboru selhalo: {type(exc).__name__}: {exc}")
        return (
            f"Soubor se nepodařilo automaticky vytvořit: {exc}. "
            "Zdrojový kód ponechávám níže.\n\n" + answer,
            None,
        )
    download_url = artifact["download_url"] + "?name=" + quote(artifact["filename"])
    link_answer = "Hotový soubor: [⬇ " + artifact["filename"] + "](" + download_url + ")"
    return link_answer, artifact


def _attach_generated_artifact(message, artifact):
    """Attach the generated file to its assistant message for later context reuse."""
    if not artifact:
        return
    try:
        path = os.path.realpath(os.path.join(Config.DATA_DIR, artifact["storage_path"]))
        root = os.path.realpath(Config.DATA_DIR)
        if os.path.commonpath([root, path]) != root or not os.path.isfile(path):
            raise OSError("Vygenerovaný soubor není v očekávaném úložišti.")
        with open(path, "rb") as file:
            digest = hashlib.sha256(file.read()).hexdigest()
        conversation_manager.add_attachment(
            message["id"], artifact["filename"], artifact["storage_path"],
            artifact["mime_type"], artifact["size_bytes"], digest
        )
    except Exception as exc:
        print(f"[VAROVANI] Soubor {artifact.get('filename', '')} se nepodařilo připojit k historii: {exc}")

_provider_processes = {}
_cancelled_provider_requests = set()
_finished_provider_requests = set()
_provider_process_lock = threading.Lock()


def _provider_process_worker(result_queue, prompt, model_id):
    try:
        result_queue.put({"ok": True, "answer": Providers.generuj(prompt, model_id)})
    except BaseException as exc:
        result_queue.put({
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
        })


def _run_provider_request(prompt, model_id, request_id=None):
    """Run cancellable browser requests in a child process; tests may call inline."""
    if not request_id:
        return Providers.generuj(prompt, model_id), False

    context = multiprocessing.get_context("spawn")
    result_queue = context.Queue()
    process = context.Process(
        target=_provider_process_worker,
        args=(result_queue, prompt, model_id),
        daemon=True,
    )
    with _provider_process_lock:
        if request_id in _cancelled_provider_requests:
            _cancelled_provider_requests.discard(request_id)
            _finished_provider_requests.add(request_id)
            result_queue.close()
            return "⏹ Požadavek byl přerušen.", True
        if request_id in _provider_processes:
            result_queue.close()
            raise RuntimeError("Požadavek s tímto ID již běží.")
        _provider_processes[request_id] = process

    started = False
    try:
        process.start()
        started = True
        with _provider_process_lock:
            cancelled_before_startup_finished = request_id in _cancelled_provider_requests
        if cancelled_before_startup_finished and process.is_alive():
            process.terminate()
        while process.is_alive():
            process.join(timeout=0.2)
        process.join()
        with _provider_process_lock:
            cancelled = request_id in _cancelled_provider_requests
            _cancelled_provider_requests.discard(request_id)
        if cancelled:
            return "⏹ Požadavek byl přerušen uživatelem.", True
        try:
            result = result_queue.get(timeout=2)
        except queue.Empty as exc:
            raise RuntimeError(
                "Proces modelu skončil bez výsledku. Zkus požadavek zopakovat."
            ) from exc
        if not result.get("ok"):
            raise RuntimeError(result.get("error", "Neznámá chyba procesu modelu."))
        return result.get("answer"), False
    finally:
        with _provider_process_lock:
            _provider_processes.pop(request_id, None)
            _cancelled_provider_requests.discard(request_id)
            _finished_provider_requests.add(request_id)
            if len(_finished_provider_requests) > 1000:
                _finished_provider_requests.pop()
        result_queue.close()
        if started:
            if process.is_alive():
                process.terminate()
                process.join(timeout=2)
            process.close()


MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_TOTAL_UPLOAD_BYTES = 50 * 1024 * 1024
MAX_UPLOAD_COUNT = 10
MAX_HISTORY_MESSAGES = 30
MAX_HISTORY_CHARS = 60000


def _saved_attachment_text(attachment):
    """Read only supported text/document attachments from the managed data directory."""
    relative = attachment.get("storage_path", "")
    root = os.path.realpath(Config.DATA_DIR)
    path = os.path.realpath(os.path.join(root, relative))
    if os.path.commonpath([root, path]) != root or not os.path.isfile(path):
        return ""
    extension = os.path.splitext(attachment.get("original_name", ""))[1].lower()
    try:
        if extension == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(path)
            return "\n".join((page.extract_text() or "") for page in reader.pages[:100])[:30000]
        if extension in {".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp"}:
            return extract_document_text(path, extension)[:30000]
        if extension in {
            ".txt", ".md", ".json", ".py", ".csv", ".htm", ".html", ".css", ".js"
        }:
            with open(path, "r", encoding="utf-8-sig") as file:
                return file.read(30000)
    except Exception as exc:
        print(
            f"[VAROVANI] Starší přílohu {attachment.get('original_name', '')} "
            f"nelze načíst: {type(exc).__name__}: {exc}"
        )
    return ""


def _build_history_context(messages, max_chars=MAX_HISTORY_CHARS, max_messages=MAX_HISTORY_MESSAGES):
    """Build bounded chronological context; the full database history is never modified."""
    max_chars = max(0, int(max_chars))
    max_messages = max(1, int(max_messages))
    if max_chars == 0 or not messages:
        return ""

    labels = {"user": "UŽIVATEL", "assistant": "ASISTENT"}
    omission_note = (
        f"[Do kontextu se předává nejvýše posledních {max_messages} zpráv. "
        "Úplná historie zůstává zachovaná v konverzaci.]"
        if len(messages) > max_messages else ""
    )
    truncation_note = "[Část historie byla vynechána kvůli nastavenému limitu kontextu.]"
    remaining = max(0, max_chars - len(omission_note) - (2 if omission_note else 0)
                    - len(truncation_note) - 2)
    selected = []
    history_truncated = False
    for message in reversed(messages[-max_messages:]):
        role = message.get("role")
        if role not in labels:
            continue
        prefix = labels[role] + ":\n" + ("\n\n" if selected else "")
        available = max(0, remaining - len(prefix))
        if available <= 0:
            history_truncated = True
            break
        content = (message.get("content") or "").strip()
        attachment_parts = []
        for attachment in message.get("attachments", []):
            extracted = _saved_attachment_text(attachment)
            if extracted:
                attachment_parts.append(
                    f"[Dříve přiložený soubor: {attachment.get('original_name', 'soubor')}]\n{extracted}"
                )
        if attachment_parts:
            content += "\n\n" + "\n\n".join(attachment_parts)
        if len(content) > available:
            content = content[-available:] if available else ""
            history_truncated = True
        if not content:
            break
        selected.append((role, content))
        remaining -= len(prefix) + len(content)
        if remaining <= 0:
            if len(selected) < len(messages[-max_messages:]):
                history_truncated = True
            break
    selected.reverse()
    if not selected:
        fallback = omission_note or "Žádné předchozí zprávy."
        return fallback[:max_chars]
    result = "\n\n".join(
        f"{labels[role]}:\n{content}" for role, content in selected
    )
    notes = [note for note in (omission_note, truncation_note if history_truncated else "") if note]
    output = ("\n\n".join(notes) + "\n\n" + result) if notes else result
    return output if len(output) <= max_chars else output[-max_chars:]

def hledej_na_internetu(dotaz):
    dotaz_lower = dotaz.lower()
    
    if any(x in dotaz_lower for x in ['pocasi', 'počasí', 'teplota']) \
       and not any(x in dotaz_lower for x in ['kde jsi', 'odkud', 'zdroj', 'odkaz']):
        try:
            mesta = ['praha', 'brno', 'ostrava', 'plzen', 'plzeň', 'liberec', 'olomouc', 
                     'české budějovice', 'ceske budejovice', 'hradec králové', 'hradec kralove',
                     'pardubice', 'zlin', 'zlín', 'jihlava', 'karlovy vary', 'usti', 'ústí']
            mesto = 'praha'
            for m in mesta:
                if m in dotaz_lower:
                    mesto = m
                    break
            
            geo = requests.get('https://geocoding-api.open-meteo.com/v1/search', params={'name': mesto, 'count': 1, 'language': 'cs'}, timeout=10).json()
            if not geo.get('results'): return f"Nepodařilo se najít město {mesto}."
            
            lat = geo['results'][0]['latitude']
            lon = geo['results'][0]['longitude']
            nazev_mesta = geo['results'][0]['name']
            
            weather = requests.get('https://api.open-meteo.com/v1/forecast', params={'latitude': lat, 'longitude': lon, 'current': 'temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m', 'timezone': 'Europe/Prague'}, timeout=10).json()
            cur = weather.get('current', {})
            
            kody = {0: 'jasno', 1: 'převážně jasno', 2: 'polojasno', 3: 'zataženo', 45: 'mlha', 51: 'slabé mrholení', 61: 'déšť', 63: 'střední déšť', 71: 'slabé sněžení', 80: 'přeháňky', 95: 'bouřka'}
            pocasi_text = kody.get(cur.get('weather_code'), 'neznámé')
            
            return (f"Aktuální počasí v {nazev_mesta}: {pocasi_text}, teplota {cur.get('temperature_2m', '?')}°C, vlhkost {cur.get('relative_humidity_2m', '?')}%, vítr {cur.get('wind_speed_10m', '?')} km/h.")
        except Exception as e:
            return f"Chyba při zjišťování počasí: {e}"
    
    try:
        with DDGS() as ddgs:
            vysledky = [f"- {r['title']}: {r['body']}" for r in ddgs.text(dotaz, max_results=3)]
            if vysledky: return "\n".join(vysledky)
    except Exception as e:
        print(f"DDG chyba: {e}")
    
    try:
        response = requests.get('https://api.duckduckgo.com/', params={'q': dotaz, 'format': 'json', 'no_html': 1, 'skip_disambig': 1}, timeout=10).json()
        vysledky = []
        if response.get('Abstract'): vysledky.append(response['Abstract'])
        for topic in response.get('RelatedTopics', [])[:3]:
            if isinstance(topic, dict) and topic.get('Text'): vysledky.append(topic['Text'])
        if vysledky: return "\n".join(vysledky)
    except Exception as e:
        pass
    
    return "Nenalezeny zadne relevantni vysledky."

@chat_bp.route('/api/chat', methods=['POST'])
def chat():
    # Zjistíme, zda jde o multipart (soubor) nebo JSON
    if request.content_type and 'multipart/form-data' in request.content_type:
        dotaz = request.form.get('dotaz', '')
        model_id = request.form.get('model', 'gemini')
        force_search = request.form.get('force_search') == 'true'
        conversation_id = request.form.get('conversation_id') or None
        branch_mode = request.form.get('branch_mode') == 'true'
        parent_message_id = request.form.get('parent_message_id') or None
        source_message_id = request.form.get('source_message_id') or None
        request_id = request.form.get('request_id') or None
        model_info = None  # Cesta modelu se nikdy nepřebírá od klienta.
        nahrane_soubory = [soubor for soubor in (request.files.getlist('files') + request.files.getlist('file')) if soubor and soubor.filename]
    else:
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return jsonify({'odpoved': 'Neplatný formát požadavku.'}), 400
        dotaz = data.get('dotaz', '')
        model_id = data.get('model', 'gemini')
        force_search = data.get('force_search', False)
        conversation_id = data.get('conversation_id') or None
        branch_mode = data.get('branch_mode', False)
        parent_message_id = data.get('parent_message_id')
        source_message_id = data.get('source_message_id')
        request_id = data.get('request_id')
        model_info = None  # Cesta modelu se nikdy nepřebírá od klienta.
        nahrane_soubory = []

    max_query_chars = int(Config.nacti().get("max_query_chars", 40000))
    if not isinstance(dotaz, str) or len(dotaz) > max_query_chars:
        return jsonify({'odpoved': f'Dotaz musí být text do {max_query_chars:,} znaků.'}), 400
    if not isinstance(model_id, str) or len(model_id) > 200:
        return jsonify({'odpoved': 'Neplatný identifikátor modelu.'}), 400
    if not isinstance(force_search, bool):
        return jsonify({'odpoved': 'Neplatná hodnota force_search.'}), 400
    if not isinstance(branch_mode, bool):
        return jsonify({'odpoved': 'Neplatná hodnota branch_mode.'}), 400
    if parent_message_id is not None and (
        not isinstance(parent_message_id, str) or not parent_message_id.strip()
        or len(parent_message_id) > 128
    ):
        return jsonify({'odpoved': 'Neplatné ID výchozí zprávy.'}), 400
    if not branch_mode and (parent_message_id is not None or source_message_id is not None):
        return jsonify({'odpoved': 'Výchozí zpráva vyžaduje režim nové větve.'}), 400
    if source_message_id is not None and (
        not isinstance(source_message_id, str) or not source_message_id.strip()
        or len(source_message_id) > 128
    ):
        return jsonify({'odpoved': 'Neplatné ID původní zprávy.'}), 400
    if request_id is not None and (
        not isinstance(request_id, str) or not request_id.strip() or len(request_id) > 128
    ):
        return jsonify({'odpoved': 'Neplatné ID požadavku.'}), 400
    if conversation_id is not None and (
        not isinstance(conversation_id, str) or not conversation_id.strip()
        or len(conversation_id) > 128
    ):
        return jsonify({'odpoved': 'Neplatné ID konverzace.'}), 400
    if not dotaz and not nahrane_soubory:
        return jsonify({'odpoved': 'Prosim napis otazku nebo nahraj soubor.'})

    if len(nahrane_soubory) > MAX_UPLOAD_COUNT:
        return jsonify({'odpoved': f'Lze přiložit nejvýše {MAX_UPLOAD_COUNT} souborů najednou.'}), 413

    text_casti_souboru = []
    upload_items = []
    celkova_velikost = 0
    povolene_pripony = {
        '.pdf', '.txt', '.md', '.json', '.py', '.csv', '.htm', '.html', '.css', '.js',
        '.docx', '.xlsx', '.pptx', '.odt', '.ods', '.odp'
    }

    for nahrany_soubor in nahrane_soubory:
        puvodni_nazev = secure_filename(nahrany_soubor.filename or '')
        pripona = os.path.splitext(puvodni_nazev)[1].lower()
        if pripona not in povolene_pripony:
            return jsonify({'odpoved': f'Nepodporovaný typ souboru: {puvodni_nazev or "soubor"}.'}), 400

        temp_file = tempfile.NamedTemporaryFile(prefix='mojeai_', suffix=pripona, delete=False)
        cesta = temp_file.name
        temp_file.close()
        try:
            nahrany_soubor.save(cesta)
            upload_size = os.path.getsize(cesta)
            celkova_velikost += upload_size
            if upload_size > MAX_UPLOAD_BYTES:
                return jsonify({'odpoved': f'Soubor {puvodni_nazev} překračuje limit 25 MB.'}), 413
            if celkova_velikost > MAX_TOTAL_UPLOAD_BYTES:
                return jsonify({'odpoved': 'Celková velikost příloh překračuje limit 50 MB.'}), 413

            if pripona == '.pdf':
                from pypdf import PdfReader
                reader = PdfReader(cesta)
                casti = []
                zbyva = 100000
                for page in reader.pages[:300]:
                    cast = page.extract_text() or ''
                    casti.append(cast[:zbyva])
                    zbyva -= len(casti[-1])
                    if zbyva <= 0:
                        break
                obsah = "\n".join(casti)
            elif pripona in {'.docx', '.xlsx', '.pptx', '.odt', '.ods', '.odp'}:
                obsah = extract_document_text(cesta, pripona)
            else:
                with open(cesta, 'r', encoding='utf-8-sig') as f:
                    obsah = f.read(100001)
                if len(obsah) > 100000:
                    return jsonify({'odpoved': f'Textový obsah souboru {puvodni_nazev} překračuje limit 100 000 znaků.'}), 413

            with open(cesta, 'rb') as uploaded_file:
                upload_bytes = uploaded_file.read()
            original_name = (nahrany_soubor.filename or 'soubor')[:255]
            upload_items.append({
                'bytes': upload_bytes,
                'original_name': original_name,
                'mime_type': nahrany_soubor.mimetype,
                'extension': pripona,
            })
            if obsah:
                text_casti_souboru.append(
                    f"[Soubor: {original_name}]\n{obsah}"
                )
        except ValueError as e:
            kod = 413 if 'překračuje limit' in str(e) or 'překračuje bezpečnostní limit' in str(e) else 400
            return jsonify({'odpoved': str(e)}), kod
        except Exception as e:
            print(f"[CHYBA] Nepodařilo se přečíst nahraný soubor {puvodni_nazev}: {type(e).__name__}: {e}")
            return jsonify({'odpoved': f'Soubor {puvodni_nazev or "soubor"} se nepodařilo přečíst. Může být poškozený nebo mít nepodporovaný obsah.'}), 400
        finally:
            if os.path.exists(cesta):
                os.remove(cesta)

    text_ze_souboru = "\n\n".join(text_casti_souboru)

    config = Config.nacti()
    ted = datetime.now().strftime("%d.%m.%Y %H:%M")
    
    internet_info = ""
    slova_pro_hledani = ['pocasi', 'počasí', 'teplota', 'novinky', 'zpravy', 'zprávy', 'dnes', 'aktualni', 'aktuální']
    chce_hledat = force_search or (config.get('internet', False) and any(s in dotaz.lower() for s in slova_pro_hledani))
    
    if chce_hledat:
        print(f"[INFO] Vyhledavam na internetu: {dotaz}")
        vysledky = hledej_na_internetu(dotaz)
        internet_info = f"\nDŮLEŽITÉ: Níže jsou výsledky vyhledávání na internetu. POUŽIJ JE ve své odpovědi.\nVÝSLEDKY Z INTERNETU:\n{vysledky}\n"
        memory_manager.uloz(f"Internetove vyhledavani: {dotaz}\nVysledek: {vysledky}", zdroj="internet")

    vzpominky = memory_manager.hledej(dotaz, pocet=config.get("max_vzpominek", 5))
    kontext = "\n".join(vzpominky) if vzpominky else "Zadne relevantni vzpominky."

    previous_messages = []
    source_message = None
    if source_message_id:
        if not conversation_id or not branch_mode:
            return jsonify({'odpoved': 'Původní přílohy lze převzít pouze při úpravě zprávy v existujícím chatu.'}), 400
        try:
            source_message = conversation_manager.get_message(source_message_id)
            source_parent_id = source_message.get("parent_message_id") or None
            requested_parent_id = parent_message_id or None
            if (
                source_message.get("conversation_id") != conversation_id
                or source_message.get("role") != "user"
                or (
                    requested_parent_id is not None
                    and requested_parent_id != source_parent_id
                )
            ):
                return jsonify({'odpoved': 'Původní zpráva neodpovídá zvolené větvi konverzace.'}), 400

            # The stored message is authoritative. This also handles older clients
            # that omit a null parent ID when correcting a root message.
            parent_message_id = source_parent_id
            copied_text = []
            for attachment in source_message.get("attachments", []):
                extracted = _saved_attachment_text(attachment)
                if extracted:
                    copied_text.append(
                        f"[Původně přiložený soubor: {attachment.get('original_name', 'soubor')}]\n{extracted}"
                    )
            if copied_text:
                text_ze_souboru = "\n\n".join([text_ze_souboru, *copied_text]).strip()
        except ConversationError as exc:
            return jsonify({'odpoved': str(exc)}), 400

    history_message_limit = int(config.get("max_history_messages", MAX_HISTORY_MESSAGES))
    if conversation_id:
        try:
            if branch_mode:
                previous_messages = conversation_manager.get_message_chain(
                    conversation_id, end_message_id=parent_message_id,
                    limit=history_message_limit
                )
            else:
                recent_messages = conversation_manager.get_recent_messages(
                    conversation_id, limit=history_message_limit
                )
                parent_message_id = (
                    recent_messages[-1]["id"]
                    if recent_messages and recent_messages[-1].get("role") == "assistant"
                    else None
                )
                previous_messages = (
                    conversation_manager.get_message_chain(
                        conversation_id, end_message_id=parent_message_id,
                        limit=history_message_limit
                    )
                    if parent_message_id else []
                )
        except ConversationError as exc:
            return jsonify({'odpoved': str(exc)}), 400

    # Rozpočet se počítá odděleně od úplné historie v DB. Konzervativní odhad 3 znaky/token;
    # skutečný tokenizer se liší podle jazyka i modelu, proto zůstává rezerva.
    try:
        if model_id.startswith(("ollama/", "lokalni_")):
            context_tokens = max(512, int(config.get("n_ctx", 2048)))
        else:
            context_tokens = max(4096, int(config.get("cloud_context_tokens", 32768)))
        response_reserve = max(256, int(config.get("response_reserve_tokens", 4096)))
        if model_id.startswith(("ollama/", "lokalni_")):
            # U malých lokálních oken nerezervuj více než čtvrtinu pro výstup.
            response_reserve = min(response_reserve, max(256, context_tokens // 4))
        else:
            response_reserve = min(response_reserve, max(256, context_tokens // 2))
        input_budget_chars = max(256, (context_tokens - response_reserve) * 3)
    except (TypeError, ValueError):
        input_budget_chars = 100000

    base_required_chars = (
        len(config.get("system_prompt", "")) + len(kontext) + len(internet_info)
        + len(dotaz) + 1500
    )
    if base_required_chars > input_budget_chars:
        return jsonify({
            "odpoved": (
                "Dotaz a základní instrukce jsou příliš dlouhé pro kontext zvoleného modelu. "
                "Zkrať dotaz, nebo zvyš jeho kontextové okno v nastavení modelu."
            )
        }), 413

    attachment_budget = min(
        int(config.get("max_attachment_context_chars", 30000)),
        max(0, (input_budget_chars - base_required_chars) // 2)
    )
    if len(text_ze_souboru) > attachment_budget:
        text_ze_souboru = (
            text_ze_souboru[:attachment_budget]
            + "\n[Obsah příloh byl zkrácen podle nastaveného rozpočtu kontextu. Původní soubory zůstávají uložené.]"
        )

    fixed_context_chars = base_required_chars + len(text_ze_souboru)
    history_budget = min(
        int(config.get("max_history_chars", MAX_HISTORY_CHARS)),
        max(0, input_budget_chars - fixed_context_chars)
    )
    historie_info = _build_history_context(
        previous_messages, history_budget, history_message_limit
    )
    soubor_info = (
        f"\nOBSAH NAHRANÉHO SOUBORU:\n{text_ze_souboru}\n"
        if text_ze_souboru else ""
    )

    prompt = f"""{config.get('system_prompt')}
{ARTIFACT_OUTPUT_INSTRUCTIONS}
Aktualni datum a cas: {ted}
PAMET:
{kontext}
{internet_info}
PŘEDCHOZÍ PRŮBĚH KONVERZACE:
{historie_info}
{soubor_info}
OTAZKA: {dotaz}
ODPOVED:"""

    # Uživatelova zpráva se uloží před voláním modelu.
    try:
        if not conversation_id:
            nazev = (dotaz.strip() or (upload_items[0]['original_name'] if upload_items else '') or "Nová konverzace")[:200]
            conversation = conversation_manager.create_conversation(title=nazev)
            conversation_id = conversation["id"]

        provider = (
            "ollama" if model_id.startswith("ollama/")
            else "local" if model_id.startswith("lokalni_")
            else model_id
        )
        user_message = conversation_manager.add_message(
            conversation_id, "user", dotaz, parent_message_id=parent_message_id,
            provider=provider, model=model_id,
            usage_json=json.dumps({
                "force_search": force_search,
                "chce_hledat": chce_hledat,
            }, ensure_ascii=False)
        )

        if source_message is not None:
            # Attachments are unique by storage_path in the database. Create a
            # separate physical copy for the edited message instead of reusing
            # the original path, so both message versions remain independent.
            upload_dir = os.path.join(Config.DATA_DIR, "uploads", conversation_id)
            os.makedirs(upload_dir, exist_ok=True)
            data_root = os.path.realpath(Config.DATA_DIR)
            for attachment in source_message.get("attachments", []):
                source_path = os.path.realpath(
                    os.path.join(data_root, attachment["storage_path"])
                )
                if (
                    os.path.commonpath([data_root, source_path]) != data_root
                    or not os.path.isfile(source_path)
                ):
                    raise ConversationError(
                        f"Původní příloha {attachment['original_name']} již není dostupná."
                    )

                safe_name = secure_filename(attachment["original_name"]) or "soubor"
                stored_name = uuid.uuid4().hex + "_" + safe_name
                destination_path = os.path.join(upload_dir, stored_name)
                relative_path = os.path.relpath(
                    destination_path, Config.DATA_DIR
                ).replace("\\", "/")
                try:
                    shutil.copyfile(source_path, destination_path)
                    conversation_manager.add_attachment(
                        user_message["id"], attachment["original_name"],
                        relative_path, attachment.get("mime_type"),
                        attachment["size_bytes"], attachment["sha256"]
                    )
                except Exception:
                    if os.path.exists(destination_path):
                        os.remove(destination_path)
                    raise

        if upload_items:
            upload_dir = os.path.join(Config.DATA_DIR, "uploads", conversation_id)
            os.makedirs(upload_dir, exist_ok=True)
            for upload in upload_items:
                safe_name = secure_filename(upload['original_name']) or ("soubor" + upload['extension'])
                stored_name = uuid.uuid4().hex + "_" + safe_name
                absolute_path = os.path.join(upload_dir, stored_name)
                relative_path = os.path.relpath(
                    absolute_path, Config.DATA_DIR
                ).replace("\\", "/")
                try:
                    with open(absolute_path, "wb") as stored_file:
                        stored_file.write(upload['bytes'])
                    conversation_manager.add_attachment(
                        user_message["id"], upload['original_name'], relative_path,
                        upload['mime_type'], len(upload['bytes']),
                        hashlib.sha256(upload['bytes']).hexdigest(),
                    )
                except Exception:
                    if os.path.exists(absolute_path):
                        os.remove(absolute_path)
                    raise
    except ConversationError as e:
        return jsonify({'odpoved': str(e)}), 400
    except Exception as e:
        print(f"[CHYBA] Uložení uživatelské zprávy do historie selhalo: {type(e).__name__}: {e}")
        return jsonify({'odpoved': 'Zprávu se nepodařilo bezpečně uložit do historie. Model nebyl spuštěn.'}), 500

    memory_manager.uloz(f"Otazka: {dotaz}", zdroj="dotaz")
    zacatek_generovani = datetime.now()
    generated_artifact = None
    try:
        odpoved, interrupted = _run_provider_request(prompt, model_id, request_id)
        if not isinstance(odpoved, str):
            odpoved = str(odpoved)
        if not odpoved.lstrip().startswith("❌"):
            odpoved, generated_artifact = _create_requested_artifact(dotaz, odpoved, historie_info)
        failed = odpoved.lstrip().startswith("❌")
        status = "interrupted" if interrupted else ("failed" if failed else "completed")
        error_code = "user_cancelled" if interrupted else ("provider_error" if failed else None)
    except Exception as e:
        print(f"[CHYBA] Generování odpovědi selhalo: {type(e).__name__}: {e}")
        odpoved = f"❌ Chyba při generování odpovědi ({type(e).__name__}). Uživatelský dotaz byl uložen."
        status = "failed"
        error_code = type(e).__name__[:200]

    duration_ms = max(0, int((datetime.now() - zacatek_generovani).total_seconds() * 1000))
    try:
        assistant_message = conversation_manager.add_message(
            conversation_id, "assistant", odpoved,
            parent_message_id=user_message["id"], provider=provider,
            model=model_id, status=status, error_code=error_code,
            duration_ms=duration_ms
        )
        _attach_generated_artifact(assistant_message, generated_artifact)
    except Exception as e:
        print(f"[CHYBA] Uložení odpovědi do historie selhalo: {type(e).__name__}: {e}")
        return jsonify({
            'odpoved': odpoved,
            'conversation_id': conversation_id,
            'user_message_id': user_message["id"],
            'historie_chyba': 'Odpověď se nepodařilo uložit do historie.'
        }), 500

    memory_manager.uloz(f"Odpoved: {odpoved}", zdroj="odpoved")

    return jsonify({
        'odpoved': odpoved,
        'conversation_id': conversation_id,
        'user_message_id': user_message["id"],
        'assistant_message_id': assistant_message["id"],
        'status': status
    })

@chat_bp.route("/api/conversations", methods=["GET"])
def list_conversations():
    try:
        limit = int(request.args.get("limit", 100))
        offset = int(request.args.get("offset", 0))
        search = request.args.get("q", "").strip()
        items = conversation_manager.list_conversations(
            limit=limit, offset=offset, search=search
        )
        return jsonify({"conversations": items, "limit": limit, "offset": offset})
    except (ValueError, ConversationError) as exc:
        return jsonify({"error": str(exc)}), 400




@chat_bp.route("/api/chat/cancel", methods=["POST"])
def cancel_chat_request():
    data = request.get_json(silent=True) or {}
    request_id = data.get("request_id") if isinstance(data, dict) else None
    if not isinstance(request_id, str) or not request_id.strip() or len(request_id) > 128:
        return jsonify({"error": "Neplatné ID požadavku."}), 400
    with _provider_process_lock:
        if request_id in _finished_provider_requests:
            return jsonify({"error": "Požadavek už skončil."}), 409
        process = _provider_processes.get(request_id)
        if process is not None and process.pid is not None and not process.is_alive():
            return jsonify({"error": "Požadavek už skončil."}), 409
        _cancelled_provider_requests.add(request_id)
        if process is not None and process.pid is not None:
            process.terminate()
    return jsonify({
        "status": "cancelling",
        "message": "Přerušení místního požadavku bylo přijato."
    }), 202


@chat_bp.route("/api/conversations/<conversation_id>/messages/<message_id>/retry", methods=["POST"])
def retry_message(conversation_id, message_id):
    """Regenerate an assistant response from its original saved user message."""
    try:
        user_message = conversation_manager.get_message(message_id)
        if user_message.get("conversation_id") != conversation_id or user_message.get("role") != "user":
            return jsonify({"error": "Opakovat lze pouze uživatelskou zprávu z této konverzace."}), 400

        config = Config.nacti()
        model_id = user_message.get("model")
        if not isinstance(model_id, str) or not model_id:
            return jsonify({"error": "U původní zprávy není uložen model."}), 400

        try:
            metadata = json.loads(user_message.get("usage_json") or "{}")
        except (TypeError, ValueError):
            metadata = {}
        if isinstance(metadata.get("chce_hledat"), bool):
            force_search = metadata["chce_hledat"]
        else:
            # Older history rows stored only explicit search requests. For those,
            # retain the old flag and infer the automatic trigger from current settings.
            search_terms = (
                "pocasi", "počasí", "teplota", "novinky", "zpravy", "zprávy",
                "dnes", "aktualni", "aktuální",
            )
            force_search = metadata.get("force_search", False) is True or (
                config.get("internet", False)
                and any(term in user_message["content"].lower() for term in search_terms)
            )

        history_limit = int(config.get("max_history_messages", MAX_HISTORY_MESSAGES))
        history_limit = min(50, max(1, history_limit))
        history = conversation_manager.get_message_chain(
            conversation_id, user_message.get("parent_message_id"),
            limit=history_limit
        )

        internet_info = ""
        if force_search:
            vysledky = hledej_na_internetu(user_message["content"])
            memory_manager.uloz(
                f"Internetove vyhledavani: {user_message['content']}\nVysledek: {vysledky}",
                zdroj="internet"
            )
            internet_info = (
                "\nDŮLEŽITÉ: Níže jsou výsledky vyhledávání na internetu. POUŽIJ JE ve své odpovědi.\n"
                "VÝSLEDKY Z INTERNETU:\n" + vysledky + "\n"
            )

        vzpominky = memory_manager.hledej(
            user_message["content"], pocet=config.get("max_vzpominek", 5)
        )
        kontext = "\n".join(vzpominky) if vzpominky else "Zadne relevantni vzpominky."

        attachment_parts = []
        for attachment in user_message.get("attachments", []):
            extracted = _saved_attachment_text(attachment)
            if extracted:
                attachment_parts.append(
                    f"[Původně přiložený soubor: {attachment.get('original_name', 'soubor')}]\n{extracted}"
                )
        text_ze_souboru = "\n\n".join(attachment_parts)

        # Keep retry context budgeting aligned with the normal /api/chat path.
        try:
            if model_id.startswith(("ollama/", "lokalni_")):
                context_tokens = max(512, int(config.get("n_ctx", 2048)))
            else:
                context_tokens = max(4096, int(config.get("cloud_context_tokens", 32768)))
            response_reserve = max(256, int(config.get("response_reserve_tokens", 4096)))
            if model_id.startswith(("ollama/", "lokalni_")):
                response_reserve = min(response_reserve, max(256, context_tokens // 4))
            else:
                response_reserve = min(response_reserve, max(256, context_tokens // 2))
            input_budget_chars = max(256, (context_tokens - response_reserve) * 3)
        except (TypeError, ValueError):
            input_budget_chars = 100000

        dotaz = user_message["content"]
        system_prompt = config.get("system_prompt", "")
        base_required_chars = (
            len(system_prompt) + len(kontext) + len(internet_info) + len(dotaz) + 1500
        )
        if base_required_chars > input_budget_chars:
            return jsonify({
                "error": (
                    "Původní dotaz a základní instrukce jsou příliš dlouhé pro kontext "
                    "zvoleného modelu. Zvyš kontextové okno nebo uprav nastavení."
                )
            }), 413

        attachment_budget = min(
            int(config.get("max_attachment_context_chars", 30000)),
            max(0, (input_budget_chars - base_required_chars) // 2)
        )
        if len(text_ze_souboru) > attachment_budget:
            text_ze_souboru = (
                text_ze_souboru[:attachment_budget]
                + "\n[Obsah příloh byl zkrácen podle nastaveného rozpočtu kontextu. "
                  "Původní soubory zůstávají uložené.]"
            )

        fixed_context_chars = base_required_chars + len(text_ze_souboru)
        history_budget = min(
            int(config.get("max_history_chars", MAX_HISTORY_CHARS)),
            max(0, input_budget_chars - fixed_context_chars)
        )
        history_info = _build_history_context(history, history_budget, history_limit)
        attachment_info = (
            "\nOBSAH NAHRANÉHO SOUBORU:\n" + text_ze_souboru + "\n"
            if text_ze_souboru else ""
        )
        prompt = f"""{system_prompt}
{ARTIFACT_OUTPUT_INSTRUCTIONS}
Aktualni datum a cas: {datetime.now().strftime("%d.%m.%Y %H:%M")}
PAMET:
{kontext}
{internet_info}
PŘEDCHOZÍ PRŮBĚH KONVERZACE:
{history_info}
{attachment_info}
OTAZKA: {dotaz}
ODPOVED:"""

        provider = user_message.get("provider") or (
            "ollama" if model_id.startswith("ollama/")
            else "local" if model_id.startswith("lokalni_")
            else model_id
        )
        request_data = request.get_json(silent=True) or {}
        request_id = request_data.get("request_id") if isinstance(request_data, dict) else None
        if request_id is not None and (
            not isinstance(request_id, str) or not request_id.strip() or len(request_id) > 128
        ):
            return jsonify({"error": "Neplatné ID požadavku."}), 400

        started = datetime.now()
        generated_artifact = None
        try:
            answer, interrupted = _run_provider_request(prompt, model_id, request_id)
            if not isinstance(answer, str):
                answer = str(answer)
            if not answer.lstrip().startswith("❌"):
                answer, generated_artifact = _create_requested_artifact(user_message["content"], answer, history_info)
            failed = answer.lstrip().startswith("❌")
            status = "interrupted" if interrupted else ("failed" if failed else "completed")
            error_code = "user_cancelled" if interrupted else ("provider_error" if failed else None)
        except Exception as exc:
            print(f"[CHYBA] Opakované generování selhalo: {type(exc).__name__}: {exc}")
            answer = f"❌ Chyba při generování odpovědi ({type(exc).__name__})."
            status = "failed"
            error_code = type(exc).__name__[:200]

        assistant_message = conversation_manager.add_message(
            conversation_id, "assistant", answer,
            parent_message_id=user_message["id"], provider=provider,
            model=model_id, status=status, error_code=error_code,
            duration_ms=max(0, int((datetime.now() - started).total_seconds() * 1000))
        )
        _attach_generated_artifact(assistant_message, generated_artifact)
        memory_manager.uloz(f"Odpoved: {answer}", zdroj="odpoved")
        return jsonify({
            "odpoved": answer, "conversation_id": conversation_id,
            "user_message_id": user_message["id"],
            "assistant_message_id": assistant_message["id"], "status": status
        })
    except ConversationError as exc:
        return jsonify({"error": str(exc)}), 404

@chat_bp.route("/api/conversations/<conversation_id>", methods=["GET"])
def get_conversation(conversation_id):
    try:
        conversation = conversation_manager.get_conversation(conversation_id)
        for message in conversation.get("messages", []):
            for attachment in message.get("attachments", []):
                attachment.pop("storage_path", None)
                attachment.pop("sha256", None)
        return jsonify(conversation)
    except ConversationError as exc:
        return jsonify({"error": str(exc)}), 404


@chat_bp.route("/api/conversations/<conversation_id>", methods=["DELETE"])
def delete_conversation(conversation_id):
    try:
        storage_paths = conversation_manager.delete_conversation(conversation_id)
        root = os.path.realpath(Config.DATA_DIR)
        for relative_path in storage_paths:
            path = os.path.realpath(os.path.join(root, relative_path))
            try:
                if os.path.commonpath([root, path]) == root and path != root and os.path.isfile(path):
                    os.remove(path)
            except (OSError, ValueError) as exc:
                print(
                    f"[VAROVANI] Přílohu smazané konverzace nelze odstranit: "
                    f"{type(exc).__name__}: {exc}"
                )

        # Remove the now-empty per-conversation upload directory, but never
        # recursively delete a directory or anything outside the managed root.
        upload_dir = os.path.realpath(
            os.path.join(root, "uploads", conversation_id)
        )
        try:
            if (
                os.path.commonpath([root, upload_dir]) == root
                and os.path.basename(upload_dir) == conversation_id
                and os.path.isdir(upload_dir)
            ):
                os.rmdir(upload_dir)
        except (OSError, ValueError):
            pass

        return jsonify({"status": "ok", "id": conversation_id})
    except ConversationError as exc:
        return jsonify({"error": str(exc)}), 404


@chat_bp.route("/api/conversations/<conversation_id>", methods=["PATCH"])
def rename_conversation(conversation_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or "title" not in data:
        return jsonify({"error": "Očekáván nový název konverzace."}), 400
    try:
        conversation = conversation_manager.rename_conversation(
            conversation_id, data["title"]
        )
        return jsonify(conversation)
    except ConversationError as exc:
        return jsonify({"error": str(exc)}), 400


@chat_bp.route("/api/conversations/<conversation_id>/pin", methods=["POST"])
def set_conversation_pin(conversation_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("pinned"), bool):
        return jsonify({"error": "Očekávána boolean hodnota pinned."}), 400
    try:
        return jsonify(conversation_manager.set_pinned(
            conversation_id, data["pinned"]
        ))
    except ConversationError as exc:
        return jsonify({"error": str(exc)}), 400


@chat_bp.route("/api/conversations/pinned-order", methods=["POST"])
def reorder_pinned_conversations():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Očekávána JSON data."}), 400
    try:
        order = conversation_manager.reorder_pinned(data.get("conversation_ids"))
        return jsonify({"status": "ok", "conversation_ids": order})
    except ConversationError as exc:
        return jsonify({"error": str(exc)}), 400


@chat_bp.route("/api/attachments/<attachment_id>", methods=["GET"])
def download_attachment(attachment_id):
    try:
        attachment = conversation_manager.get_attachment(attachment_id)
        root = os.path.realpath(Config.DATA_DIR)
        path = os.path.realpath(os.path.join(root, attachment["storage_path"]))
        if os.path.commonpath([root, path]) != root or not os.path.isfile(path):
            return jsonify({"error": "Soubor přílohy nebyl nalezen."}), 404
        return send_file(
            path, as_attachment=True,
            download_name=attachment["original_name"],
            mimetype=attachment.get("mime_type") or "application/octet-stream",
        )
    except ConversationError as exc:
        return jsonify({"error": str(exc)}), 404
