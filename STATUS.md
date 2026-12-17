# MojeAI – aktuální stav projektu

Tento dokument popisuje stav zjištěný kontrolou zdrojového kódu a dosavadním praktickým ověřením v pracovní větvi `cleanup/repository-audit`. Uživatel potvrdil funkční spuštění Windows portable varianty a funkční výběr i připojení složky v aplikaci. Systémový Python na Windows a Linux zatím prakticky ověřeny nebyly.

## Vize

MojeAI má být přenositelná aplikační a orchestrace vrstva pro různé modely – cloudové i lokální. Ollama zůstává samostatným backendem, nikoli konkurentem, kterého by projekt měl znovu implementovat.

Dlouhodobým cílem je osobní AI pracovní prostředí s historií, dlouhodobou a projektovou pamětí, skutečným tool calling a bezpečnou prací se soubory. Současný kód představuje pouze základ této vize.

## Implementované části

### Aplikace a modely
- Modulární Flask aplikace: `app.py`, `config.py`, `core/`, `routes/`, `static/` a `templates/`.
- Chatovací rozhraní a nastavení systémového promptu, modelu, API klíčů, internetu a parametrů lokálního modelu.
- Poskytovatelé Gemini, DeepSeek, OpenAI a Claude. Gemini používá `google-genai` a Interactions API s modelem `gemini-3.8-flash`; požadavky jsou nastaveny jako `store=False`, aby se konverzace neukládala do serverové historie Gemini.
- Lokální GGUF modely přes `llama-cpp-python`.
- Připojení k lokálnímu API Ollamy a načtení seznamu modelů.
- Základní internetové vyhledávání a získání počasí.
- Přijetí PDF, TXT, MD, PY, CSV, HTM/HTML, CSS, JS, DOCX, XLSX, PPTX, ODT, ODS a ODP do konkrétního chatového požadavku. CSV zůstává podporováno; nové kancelářské formáty se extrahují do textového kontextu.
- Výběr souboru zobrazuje před odesláním kartu s názvem, typem a velikostí; přílohu lze odebrat. Uživatelská zpráva po odeslání zobrazuje název přílohy. Jde o přehled přílohy, nikoli o náhled obsahu dokumentu.
- Výběr složky systémovým dialogem a její přidání do seznamu připojených složek; uživatel potvrdil funkčnost v Windows portable variantě.

### Paměť a projekty
- Dlouhodobá paměť používá SQLite databázi `data/pamet.db` a textové záznamy ve složce `pamet/`.
- Sémantické vyhledávání vyžaduje `llama-cpp-python` a model `nomic-embed-text-v1.5.Q8_0.gguf`.
- Backend eviduje projekty, popisy, instrukce a povolené složky v hlavní databázi `data/mojeai.db`. Historická `data/projects.db` se při prvním startu importuje read-only migrací a zůstává zachována. Projekty zatím nejsou propojené s chatem ani oddělenou pamětí.

### Provoz a bezpečnost
- Windows portable: Embedded Python 3.12.3, `setup_portable.bat` a `run.py`.
- Windows systémový Python: `spustit_cpu.bat`.
- Linux: `spustit.sh` vytváří a používá lokální `.venv`.
- Server naslouchá na `127.0.0.1:5000`; aplikace kontroluje lokální Host a Origin u změnových požadavků.
- API klíče se ukládají do lokálních souborů `api_klic/*.txt`, které ignoruje Git.

## Stav spouštěcích cest po úpravě

- `spustit.bat` nabízí portable Python (doporučený) a systémový Python (CPU).
- `setup_portable.bat` kontroluje chyby stahování a instalace základních závislostí; instalace `llama-cpp-python` je doplňková a při selhání vypíše upozornění.
- `spustit_cpu.bat` vytváří izolované prostředí `.venv-system/`, instaluje závislosti pouze do něj a spouští server jeho interpretem. Tím nezasahuje do balíčků jiných aplikací v systémovém Pythonu.
- `browser_launcher.py` poskytuje jednotný výběr portable prohlížečů z `www/`, systémového prohlížeče Windows nebo ručního otevření adresy; používá jej portable i systémový launcher.
- `spustit_gpu.bat` je záměrně vypnutý, protože původní detekce GPU a instalace neodpovídaly aktuálnímu kódu.
- `spustit.sh` používá virtuální prostředí, aby se vyhnul instalaci balíčků do systémového Pythonu (např. Debian/Ubuntu s PEP 668).

### Prakticky ověřeno uživatelem

- Windows portable varianta se po instalaci/spuštění otevřela a aplikace fungovala.
- Systémový dialog pro výběr složky se otevře, vybraná složka se přidá a zobrazí v levém seznamu připojených složek.

Toto ověření se vztahuje na konkrétní uživatelské prostředí a testovanou verzi pracovní větve. Nejde o čistou instalaci na jiném počítači ani o ověření všech spouštěcích variant.

## Gemini API

- Staré `google-generativeai` a model `gemini-2.0-flash` byly nahrazeny SDK `google-genai` a Interactions API s `gemini-3.8-flash`.
- Gemini volání používá `store=False`; kontext aplikace se předává jako jeden textový vstup a serverová historie Interactions se neukládá.
- Kód byl staticky zkontrolován, skutečný API požadavek s uživatelským klíčem zatím nebyl proveden.

## Databázový základ – první implementační etapa

- Hlavní SQLite databáze `data/mojeai.db` je inicializována verzovaným migračním mechanismem.
- Migrace 1 vytváří tabulky projektů, povolených složek a index.
- Migrace 2 bezpečně kopíruje existující projekty a složky z `data/projects.db`, zachovává jejich ID a původní databázi otevírá pouze pro čtení.
- Migrace jsou evidovány v tabulce `schema_migrations`; každá změna schématu/import je provedena v transakci.
- `data/pamet.db` a soubory ve složce `pamet/` zůstávají mimo tuto migraci a nejsou upravovány.
- Přidány automatické testy migrace: čistá databáze, zachování dat, opakované spuštění, odmítnutí vadného schématu a CRUD projektů.
- Migrace 3 vytváří tabulky `conversations`, `messages` a `attachments` včetně indexů a omezení rodičovské zprávy na stejnou konverzaci.
- Tabulka `attachments` eviduje více příloh u jedné zprávy (název, úložnou cestu, MIME typ, velikost, SHA-256 a čas); binární ukládání souborů ani upload API zatím nejsou implementovány.
- Testy migrací 1–3 a vztahů historie byly doplněny, ale nové testy migrace 3 zatím nebyly spuštěny v runtime.

## Co není implementováno

- Plnohodnotné větvení konverzací a přepínání větví; současné rodičovské vazby zpráv nejsou kompletním modelem větví.
- Modelové function/tool calling, registr nástrojů a vykonávání volání podle rozhodnutí modelu.
- AI čtení souborů z povolených projektových složek.
- Bezpečné zápisy souborů, potvrzování uživatelem a automatické zálohy před změnou.
- Projektově oddělený kontext a paměť.
- Uživatelské rozhraní pro správu projektů.
- Přihlášení a řízení oprávnění pro více uživatelů.
- Ověřená GPU instalace a akcelerace.
- Rozšířené zpracování dokumentů DOCX, XLSX, PPTX, ODT, ODS a ODP.
- Nahrávání obrázků PNG, JPG/JPEG a WebP a jejich předávání multimodálním modelům.

## Stav rozšíření práce se soubory

- UI přehled jedné vybrané přílohy je implementován. Skutečné obrazové náhledy a multimodální zpracování obrázků zatím hotové nejsou.

- Kód pro extrakci DOCX, XLSX, PPTX, ODT, ODS a ODP je přidán do `core/file_processing.py`.
- Chatový endpoint a výběr souboru v UI přijímají DOCX, XLSX, PPTX, ODT, ODS a ODP; CSV zůstává podporováno.
- Chatový endpoint a výběr souboru v UI nově přijímají také `.htm`, `.html`, `.css` a `.js`. Tyto soubory se předávají modelu jako zdrojový text; JavaScript se nespouští. Runtime test HTML přílohy je připraven, ale zatím nebyl spuštěn.
- Závislosti `python-docx`, `openpyxl`, `python-pptx` a `odfpy` jsou v `requirements.txt`; portable setup kontroluje jejich přítomnost.
- Extrakce dokumentů převádí text a dostupné tabulkové hodnoty na textový kontext. Nejde o zachování původního formátování ani o obrazovou analýzu vložených obrázků.
- Je zavedena kontrola ZIP kontejnerů a limit 100 000 znaků extrahovaného textu.
- Implementace zatím čeká na runtime testy skutečnými dokumenty a na ověření všech tří instalačních cest.

### Další práce se soubory

1. Přidat nahrávání obrázků PNG, JPG/JPEG a WebP a jejich předávání providerům/modelům s podporou obrazového vstupu.
2. Otestovat PDF, TXT, MD, PY, CSV, DOCX, XLSX, PPTX, ODT, ODS a ODP; ověřit extrakci textu/tabulek, chybné a poškozené soubory, nepodporované typy a limity velikosti.
3. Otestovat Windows portable instalaci po doplnění nových závislostí, systémový Python a Linux.

## Další technické úkoly

1. Otestovat portable instalaci na čistém Windows.
2. Otestovat systémovou Python variantu Windows.
3. Otestovat Linuxový launcher na Debianu/Ubuntu včetně vytvoření `.venv`.
4. Ověřit instalaci a použití `llama-cpp-python` a embedding modelu.
5. Prověřit chování paměti při chybějícím modelu a při souběžných požadavcích.
6. Přidat automatické testy backendu a bezpečnostních omezení.
7. Dokončit runtime ověření historie API a následně přidat UI pro seznam a opětovné otevření konverzací.
8. Navázat bezpečnou správou projektových souborů a izolovaným náhledem HTML kalkulaček.
8. Historické soubory odstraňovat až po porovnání a archivaci.

## Poznámka k ověření

Windows portable aplikaci a připojování složek prakticky ověřil uživatel. Asistent neprováděl samostatný runtime test. Systémový Python, Linuxový launcher, GPU, embedding model a rozšířené formáty souborů zůstávají neověřené.

## Historie konverzací – druhá implementační etapa

- Přidán `core/conversations.py` s oddělenou servisní vrstvou pro vytvoření, výpis, načítání a doplňování konverzací a zpráv.
- Výpis konverzací podporuje stránkování a počet zpráv; načtení konverzace vrací zprávy i metadata připojených souborů.
- Validují se role, délky vstupů, stavy zpráv, stránkovací parametry a rodičovské vazby. SQL dotazy používají parametry.
- `routes/chat.py` nyní ukládá uživatelskou zprávu před voláním modelu a odpověď jako navazující zprávu. Při dalším požadavku se uživatelská zpráva naváže na předchozí odpověď.
- Chatové UI předává ID aktivní konverzace, zobrazuje seznam historie, umožňuje vyhledávání a znovuotevření chatů. Levý panel přepíná mezi Konverzace a Nastavení.
- Při výjimce modelu nebo chybové odpovědi poskytovatele se uloží uživatelský dotaz i neúspěšná odpověď se stavem `failed`.
- Dlouhodobá paměť `pamet.db` zůstává zachována a nadále se používá odděleně od historie.
- Trvalé ukládání podporovaných příloh do data/uploads a metadata navázaná na zprávu jsou implementována; více souborů na jednu zprávu a obrázkové vstupy zůstávají plánované.
- Přidány API testy v `tests/test_chat_api.py`; čekají na runtime spuštění spolu se stávajícími testy.


## Aktualizace historie a uživatelského rozhraní – 27. 11. 2026

**Implementováno na pracovní větvi cleanup/repository-audit; runtime test nové etapy čeká.**

- Databázová migrace 4 přidává připínání konverzací a stabilní pin_order. Dosavadní chaty zůstávají zachované a výchozím stavem jsou nepřipnuté.
- Připnuté konverzace se řadí podle ručně určeného pořadí a aktivita je nepřesouvá. Ostatní konverzace se řadí podle poslední aktivity.
- Přidáno API pro seznam, hledání podle názvu/obsahu, detail, připnutí, změnu pořadí a stažení příloh.
- Levý panel nyní obsahuje výchozí sekci Konverzace a přepínání do Nastavení. Seznam nabízí nový chat, hledání, otevření historie, připnutí a přetažení připnutých položek.
- Chat API sestavuje modelový kontext z nejvýše 12 posledních zpráv. Celkový limit je nejvýše 24 000 znaků a pro lokální modely se upravuje podle n_ctx. Historie v databázi zůstává úplná.
- Podporované nahrané soubory se ukládají do data/uploads/<conversation_id>/, metadata jsou propojena se zprávou. Limit jednoho souboru je 25 MB.
- Při pokračování se z trvalého úložiště znovu načítá obsah podporovaných textových a kancelářských příloh.
- Opraveno ukládání přepínače internetu – UI kontroluje HTTP i aplikační status.

**Automatické testy:** rozšířeny testy migrací, ConversationManageru a chat API o připínání, pořadí, vyhledávání, omezenou historii, kontext předchozích zpráv a trvalé přílohy. Testy nebyly v tomto vývojovém prostředí spuštěny; vyžadují lokální spuštění uživatelem.

**Omezení:** plnohodnotné větvení, stránkování vykreslení velmi dlouhých chatů, více souborů na jednu zprávu, obrázky a bezpečný HTML preview nejsou součástí této etapy.


## Kontextové limity a tvorba výstupních souborů – implementováno, čeká na runtime test

**Pracovní větev `cleanup/repository-audit`; kód a automatické testy jsou připravené, ale v tomto prostředí nebyl spuštěn runtime test aplikace.**

- Limity dotazu, počtu zpráv v kontextu, délky historie, rozsahu příloh, cílového cloudového kontextu a rezervy pro odpověď jsou nyní samostatně nastavitelné v Nastavení.
- Výchozí hodnoty: dotaz 40 000 znaků, historie 60 000 znaků / 30 zpráv, přílohy v kontextu 30 000 znaků, cloudový kontext 32 768 tokenů a rezerva odpovědi 4 096 tokenů.
- U lokálních modelů se rozpočet odvozuje od nastavení `n_ctx`; cloudový rozpočet je orientační uživatelské nastavení, nikoli automaticky zjištěná kapacita konkrétního API modelu.
- Kontext se sestavuje s prioritou aktuálního dotazu a příloh; starší historie a původní přílohy zůstávají v databázi/úložišti. Při vynechání části historie nebo příloh se přidá upozornění.
- Přidána lokální tvorba souborů z odpovědi asistenta: HTML, Markdown, TXT, JSON, Python, JavaScript, CSS, CSV, DOCX, ODT/ODS/ODP, PDF, RTF, XLSX a PPTX. Pro Word se vytváří DOCX, nikoli zastaralý binární DOC.
- Každá odpověď asistenta má vlastní exportní akci; samostatné tlačítko exportuje celé vlákno. Odkaz na vytvořený soubor zůstává viditelný v chatu.
- Při výslovném zadání hotového kódového nebo dokumentového souboru (např. HTML kalkulačky, PDF či DOCX) aplikace uloží odpovídající výstup jako soubor a v odpovědi zobrazí pouze odkaz ke stažení. Stejný postup se použije při opakovaném generování; běžné ukázky kódu ve vysvětlení se automaticky nepřevádějí. Vygenerovaný soubor se připojí k odpovědi jako trvalá příloha, takže jeho obsah zůstane dostupný i pro další navazující dotazy.
- Opakování požadavku nyní znovu používá původní uživatelskou zprávu, model, vyhledávání a uložené textové přílohy; prompt dodržuje stejné kontextové rozpočty jako běžné odeslání. Znovu lze vygenerovat i úspěšnou odpověď bez duplikace uživatelské zprávy.
- Generování souborů je na straně aplikace a není závislé na konkrétním provideru. Obsah kancelářských dokumentů se převádí do základního strukturovaného dokumentu; nejde zatím o plnohodnotný editor ani o zachování původního vzhledu Markdownu.
- Přidány testy kontextového rozpočtu, tvorby/stahování artefaktů a rozšířené API testy opakování (přílohy, vyhledávání, historie, chybové stavy a opakované pokusy). Testy této poslední úpravy zatím nebyly spuštěny. Portable setup nově kontroluje také ReportLab a opravný postup již znovu nepřipíná pevnou verzi Requests. Praktické otevření DOCX/ODF/PDF/XLSX/PPTX v kancelářských aplikacích čeká na uživatelský test.
