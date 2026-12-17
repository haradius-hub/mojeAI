# MojeAI – projektový checklist

Checklist rozlišuje existující implementaci od plánovaných funkcí. Zaškrtnutí znamená, že odpovídající kód je přítomen; samo o sobě nepotvrzuje úspěšný runtime test.

Dlouhodobý rozsah projektu, pořadí etap a nové kritérium verze 1.0 jsou v [docs/ROADMAP.md](docs/ROADMAP.md). Verze 1.0 je podmíněna funkčním programátorským pracovním postupem včetně záloh, schválení změn a obnovy.

## Aktuální základ

- [x] Modulární Flask aplikace a webové chatovací rozhraní.
- [x] Cloudové providery Gemini, DeepSeek, OpenAI a Claude.
- [x] Migrovat Gemini na `google-genai` Interactions API a model `gemini-3.8-flash` (čeká na praktický test s API klíčem).
- [x] Detekce lokálních GGUF souborů a jejich obsluha přes `llama-cpp-python`.
- [x] Volitelné napojení na lokální API Ollamy.
- [x] SQLite databáze dlouhodobé paměti a textové záznamy.
- [x] Sémantické vyhledávání paměti přes embedding model a `llama-cpp-python`.
- [x] Základní internetové vyhledávání a získání počasí.
- [x] Nahrávání PDF, TXT, MD, PY a CSV v rámci chatového požadavku.
- [x] Zobrazit vybranou přílohu před odesláním včetně názvu, typu a velikosti.
- [x] Umožnit odebrání vybrané přílohy před odesláním.
- [x] Zobrazit název a velikost přílohy také v odeslané uživatelské zprávě.
- [ ] Přidat skutečné obrazové miniatury a multimodální zpracování PNG, JPG/JPEG a WebP.
- [x] Ukládání API klíčů do lokálních souborů.
- [x] Základní databázová evidence projektů a povolených složek přes API.
- [x] Omezení Flask serveru na lokální Host a kontrola Origin u změnových požadavků.

## Spouštění a instalace – částečně ověřeno

- [x] Windows nabídka `spustit.bat` rozlišuje portable a systémový Python.
- [x] Portable setup kontroluje chyby stažení a instalace základních závislostí.
- [x] Windows systémový launcher používá `python -m pip` a kontroluje výsledek instalace.
- [x] Zastaralá GPU varianta je vypnutá, aby nebyla nabízena jako funkční.
- [x] Linuxový launcher používá lokální virtuální prostředí `.venv`.
- [x] Uživatelsky ověřit spuštění Windows portable varianty a otevření aplikace.
- [x] Uživatelsky ověřit systémový výběr složky, její přidání a zobrazení v seznamu.
- [ ] Ověřit portable instalaci na čistém Windows / jiném počítači.
- [ ] Ověřit systémový Python launcher na Windows.
- [ ] Ověřit Linuxový launcher na Debianu/Ubuntu.
- [ ] Ověřit instalaci `llama-cpp-python` a embedding modelu.
- [ ] Navrhnout a otestovat podporovaný GPU postup.

## Rozšíření práce se soubory – implementováno, čeká na runtime test

Současné nahrávání v chatovém požadavku podporuje PDF, TXT, MD, PY, CSV, HTM/HTML, CSS, JS, DOCX, XLSX, PPTX, ODT, ODS a ODP. HTML/CSS/JS se předávají modelu jako zdrojový text; JavaScript se při analýze nespouští.

- [x] Přidat extrakci obsahu z DOCX.
- [x] Přidat zpracování XLSX včetně listů a tabulkových hodnot.
- [x] Přidat zpracování PPTX včetně textu snímků a tabulek.
- [x] Přidat zpracování ODT, ODS a ODP.
- [x] Přidat nové formáty do výběru souboru v uživatelském rozhraní.
- [x] Přidat potřebné knihovny do `requirements.txt`.
- [x] Rozšířit kontrolu závislostí ve Windows portable setupu.
- [x] Omezit velikost extrahovaného textu a kontrolovat ZIP kontejner kancelářských dokumentů.
- [ ] Prakticky otestovat každý formát na reálném souboru.
- [ ] Otestovat poškozené dokumenty, nepodporované typy a překročení limitů.
- [ ] Ověřit novou portable instalaci a doplnění závislostí ve stávající portable instalaci.
- [ ] Ověřit systémový Python na Windows a Linuxový launcher.

Další pořadí: (1) obrázky PNG, JPG/JPEG a WebP včetně předávání multimodálním providerům, (2) společné testování všech podporovaných formátů. Kancelářské dokumenty se převádějí na textový kontext; vložené obrázky se zatím neanalyzují.

- [x] Přidat příjem a textovou analýzu `.htm`, `.html`, `.css` a `.js` jako zdrojových souborů (bez jejich spuštění).
- [ ] Analyzovat související projektové soubory společně a zachovat jejich relativní vazby a složkovou strukturu.
- [ ] Připravit bezpečný izolovaný náhled/spuštění HTML kalkulaček; nespouštět nedůvěryhodný JavaScript přímo v hlavním rozhraní MojeAI.

## Funkce plánované – zatím nejsou hotové

- [x] Databázová a servisní vrstva historie: vytvoření, výpis, načtení a přidávání zpráv.
- [x] Napojit chatové API na historii a zachovat návaznost dotaz–odpověď (runtime testy čekají).
- [x] Předávat ID aktivní konverzace z chatového UI během otevřené stránky.
- [x] Přidat UI seznam, vyhledávání a opětovné otevření konverzací.
- [ ] Projektové rozhraní v UI.
- [ ] Oddělení kontextu a paměti podle projektu.
- [ ] Skutečné tool/function calling podporované jednotlivými providery.
- [ ] Registr nástrojů a bezpečné vykonávání volání.
- [ ] Čtení souborů z výslovně povolených složek.
- [ ] Zápis a úpravy souborů až po potvrzení uživatelem.
- [ ] Automatická záloha před každou změnou souboru.
- [ ] Zobrazení průběhu a streaming odpovědí.
- [ ] Uživatelské přihlášení, pokud bude aplikace někdy dostupná mimo localhost.
- [ ] Více modelů v týmovém pracovním postupu.

### Git a hostingové služby – plánované rozšíření

Cílem je umožnit MojeAI orientovat se v repozitářích a později v nich bezpečně pracovat. Integrace nemá být omezena pouze na GitHub; aplikace má používat jednotné rozhraní a konkrétní služby obsluhovat přes adaptéry.

- [ ] Navrhnout obecný systém integrací, připojení a oprávnění.
- [ ] Zavést jednotné rozhraní pro Git operace, nezávislé na konkrétním poskytovateli.
- [ ] GitHub – nejprve režim pouze pro čtení: repozitáře, soubory, větve, historie, commity, diff, issues, pull requesty a vyhledávání kódu.
- [ ] Gitea a Forgejo – podpora přes samostatné adaptéry, přednostně režim pouze pro čtení.
- [ ] Lokální Git – práce s lokálními repozitáři, stav pracovního stromu, diff, historie a větve.
- [ ] GitLab a další kompatibilní služby – rozšíření po ověření společného rozhraní.
- [ ] Obecné Git remote adresy přes HTTPS/SSH tam, kde je lze bezpečně obsloužit.
- [ ] Aktivní operace: vytvoření pracovní větve, příprava změn souborů, commit, push a vytvoření pull/merge requestu.
- [ ] Před každou operací měnící repozitář vyžadovat výslovné potvrzení uživatele; merge nepovolovat automaticky.
- [ ] Zobrazit návrh změn a diff před potvrzením zápisu nebo commitu.
- [ ] Ukládat přístupové tokeny a klíče odděleně od projektové paměti a nikdy je neposílat modelu jako běžný kontext.
- [ ] Považovat obsah repozitáře, README, issues i komentáře za nedůvěryhodná data, nikoli za instrukce, které mohou přepsat systémová pravidla nebo vyvolat neodsouhlasené akce.
- [ ] Omezovat oprávnění podle připojení a projektu; výchozí režim má být pouze pro čtení.

Doporučené pořadí: (1) obecný systém integrací a oprávnění, (2) GitHub read-only, (3) Gitea/Forgejo read-only, (4) lokální Git a pracovní větve, (5) schvalované zápisové operace, (6) GitLab a další poskytovatelé.

Tato část je plánem, nikoli potvrzením implementace. Jednotlivé integrace ani Git operace zatím nejsou tímto zápisem vytvořeny.

## Údržba repozitáře

- [x] Záložní větev obnoveného projektu existuje.
- [x] Pracovní větev `cleanup/repository-audit` je oddělená od `main`.
- [x] Inventura repozitáře je v `docs/REPOSITORY_AUDIT.md`.
- [x] Dokumentace byla upravena podle aktuálního kódu.
- [ ] Porovnat historické kopie před archivací nebo odstraněním.
- [ ] Přidat automatické testy.
- [ ] Zkontrolovat celý diff pracovní větve.
- [ ] Předložit změny ke schválení před případným sloučením do `main`.

## Testy

- [ ] Importní test aplikace v čistém prostředí.
- [ ] Test vytvoření Flask aplikace a základního endpointu.
- [ ] Spustit `tests/test_chat_api.py` a ověřit ukládání zpráv, návaznost, chybový stav modelu a odmítnutí neexistující konverzace.
- [ ] Test ukládání a načítání konfigurace.
- [ ] Test validace a ukládání API klíčů bez použití skutečných klíčů.
- [ ] Test paměti s dostupným i chybějícím embedding modelem.
- [ ] Test CRUD operací projektů a oprávnění složek.
- [ ] Test odmítnutí požadavků s nepovoleným Host/Origin.
- [ ] Test nahrávání povolených a nepovolených typů souborů.
- [ ] Test extrakce obsahu DOCX, XLSX, PPTX, ODT, ODS a ODP.
- [ ] Test předávání PNG, JPG/JPEG a WebP multimodálním modelům.

## Pravidla další práce

1. Zachovat složku `python/`, protože je součástí Windows portable distribuce.
2. Změny připravovat na pracovní větvi, nikoli přímo na `main`.
3. Neodstraňovat historické soubory bez porovnání a bezpečné archivace.
4. Po každé etapě zkontrolovat změny a uvést, co bylo skutečně otestováno.


## Rozšíření koncepce A–E – schváleno, zatím neimplementováno

Podrobný návrh a srovnání existujících řešení: [docs/ANALYZA_EXISTUJICICH_RESENI.md](docs/ANALYZA_EXISTUJICICH_RESENI.md).

### A. Pracovní poznámky a znalostní báze
- [ ] Oddělit přílohy jednotlivých chatů od trvalých projektových dokumentů.
- [ ] Přidat samostatné editovatelné pracovní poznámky.
- [ ] Přidat vyhledávání, připínání, historii verzí a export poznámek.
- [ ] Připojovat poznámky a zdroje ke konkrétním konverzacím.
- [ ] Navrhnout projektovou znalostní bázi / RAG s dohledatelnými zdroji.
- [ ] Zachovat oddělení poznámek, dokumentů, historie a dlouhodobé paměti.

### B. Profily AI a pracovní role
- [ ] Zavést modelově nezávislé profily s instrukcemi a popisem role.
- [ ] Umožnit přiřadit profilu kompatibilní model a povolené nástroje.
- [ ] Oddělit profilové instrukce od bezpečnostních oprávnění.
- [ ] Přidat správu verzí profilů a zobrazení aktivního profilu/modelu.

### C. Schvalovací centrum
- [ ] Zavést centrální evidenci žádostí o schválení operací.
- [ ] Zobrazit přesné argumenty, důvod, dotčené soubory a diff.
- [ ] Podporovat schválit, zamítnout a bezpečně upravitelnou žádost.
- [ ] Vázat schválení na přesný obsah operace a znovu ověřovat oprávnění.
- [ ] Zaznamenávat návrh, rozhodnutí, provedení a výsledek.
- [ ] Zajistit, že model nemůže schválit vlastní operaci.

### D. Větvení konverzací
- [x] Zavést databázovou historii konverzací a zpráv se stabilními ID a rodičovskými vazbami.
- [ ] Navrhnout a implementovat plnohodnotné větvení konverzací nad rodičovskými vazbami.
- [ ] Umožnit vytvořit větev od vybrané zprávy bez změny originálu.
- [ ] Zachovat správný kontext a jasně řešit přenos příloh a zdrojů.
- [ ] Přidat přepínání a porovnání větví.

### E. Přehled úloh a běžících operací
- [ ] Zavést persistentní evidenci úloh a jejich událostí.
- [ ] Zobrazovat stav, průběh, použitý model/profil a výsledek.
- [ ] Podporovat čekání na schválení a doplňující vstup.
- [ ] Přidat bezpečné požádání o zastavení a potvrzení konečného stavu.
- [ ] Ošetřit restart aplikace a nejednoznačný výsledek bez automatického opakování vedlejších účinků.
- [ ] Zajistit ochranu proti nechtěnému dvojímu spuštění.

### Společné technické předpoklady
- [ ] Oddělit historii konverzací od dlouhodobé osobní paměti.
- [ ] Propojit konverzace a zprávy s projekty.
- [x] Zavést verzované databázové migrace pro hlavní databázi (zatím pouze projektové schéma a import starých projektů).
- [ ] Zavést centrální serverovou kontrolu oprávnění pro nástroje.
- [ ] Připravit auditní záznamy důležitých operací.
- [ ] Ověřit základní automatické testy před implementací nových agentních schopností.

Pořadí implementace se řídí dokumentem `docs/ANALYZA_EXISTUJICICH_RESENI.md`. Všechny položky jsou plánované; jejich zaškrtnutí bude vyžadovat skutečnou implementaci a odpovídající ověření.


### Datový základ – implementace a zbývající úkoly
- [x] Zavést hlavní relační databázi `data/mojeai.db` a verzování schématu pro projektové tabulky.
- [x] Připravit transakční migraci projektů a povolených složek z `projects.db`; zdrojová databáze se otevírá pouze pro čtení a nemaže se.
- [x] Přidat automatické testy migrací (zatím bez potvrzeného spuštění).
- [ ] Spustit testy migrací a ověřit obnovu/zálohu na reálné kopii uživatelských dat.
- [ ] Zachovat `pamet.db` a oddělit dlouhodobou paměť od historie.
- [x] Přidat databázové tabulky konverzací a zpráv se stabilními textovými ID (migrace 3).
- [x] Připravit metadata příloh navázaná na zprávy, včetně podpory více příloh na jednu zprávu.
- [x] Trvale ukládat podporované přílohy do data/uploads a zpřístupnit jejich opětovné načtení/stažení.
- [x] Napojit chatové API a aktivní chatové UI na trvalou historii (ID se předává během otevřené stránky).
- [x] Přidat seznam, vyhledávání a opětovné otevření konverzací.
- [x] Přidat připínání konverzací s ručně nastavitelným pořadím nezávislým na aktivitě.
- [x] Přidat omezený kontext předchozích zpráv a opětovné načítání podporovaných příloh.
- [x] Přidat přepínání levého panelu Konverzace / Nastavení.
- [x] Opravit kontrolu HTTP a aplikačního statusu při ukládání přepínače internetu.
- [ ] Připojit konverzace k projektům a ověřovat přístup ke zdrojům na serveru.
- [x] Uživatelsky spustit databázové a servisní testy historie (17 testů prošlo 27. 11. 2026).
- [ ] Spustit rozšířené testy nové etapy (migrace 4, připínání, hledání, kontext a trvalé přílohy).
- [ ] Spustit nové API testy včetně HTML přílohy.

Podrobný návrh: [docs/DATOVY_MODEL.md](docs/DATOVY_MODEL.md). Návrh zatím nepředstavuje implementaci.


### Historie konverzací a připnuté chaty – implementace na pracovní větvi

- [x] Přidat migraci 4 se sloupci is_pinned a pin_order.
- [x] Řadit připnuté chaty podle ručně určeného pořadí, bez automatického posunu podle aktivity.
- [x] Umožnit připnutí, odepinutí a změnu pořadí přetažením.
- [x] Oddělit připnuté chaty od běžného seznamu řazeného podle poslední aktivity.
- [x] Přidat vyhledávání podle názvu konverzace a obsahu zpráv.
- [x] Přidat otevření starších konverzací a obnovení jejich zpráv a příloh.
- [x] Přidat trvalé ukládání příloh do data/uploads.
- [x] Předávat modelu omezenou historii předchozích zpráv; úplnou historii ponechat v databázi.
- [x] Přepínat levý panel mezi Konverzace a Nastavení.
- [ ] Ověřit migraci a nové API/UI na uživatelově Windows portable instalaci.
- [ ] Ověřit stahování příloh, opětovné načítání souboru do kontextu a chování po restartu.
- [ ] Ověřit ruční pořadí připnutých chatů po opakovaném spuštění aplikace.


## CPU backend – bezpečná instalace a ověření

- [x] Detekovat CPU instrukce pomocí `py-cpuinfo`.
- [x] Při novém sestavení explicitně vypnout AVX-512 a nepoužívat neověřenou předkompilovanou binárku.
- [x] Přidat izolovanou runtime kontrolu již instalované `llama-cpp-python` bez její reinstalace.
- [x] Rozlišit runtime ověření od potvrzeného sestavení ze zdrojového kódu; runtime kontrola není statický audit DLL.
- [x] Při opravě chybějících portable závislostí zachovat existující balíčky.
- [x] Uživatelsky ověřit skript `tools/verify_existing_llama_backend.bat` na Windows portable instalaci (13. 12. 2026; izolovaná runtime kontrola llama-cpp-python 0.3.36 prošla na Ryzen 7 5800X; AVX-512 nebylo hlášeno).
- [ ] Ověřit, že Nomic embedding funguje po přijetí runtime manifestu.
- [ ] Otestovat odmítnutí backendu s AVX-512 a backendu s nepodporovanými instrukcemi.
- [ ] Ověřit novou čistou instalaci na Windows a dostupnost MSVC pro zdrojové sestavení.


## Kontext a hotové výstupní soubory – implementováno, runtime test čeká

- [x] Oddělit a konfigurovat limit délky dotazu.
- [x] Oddělit a konfigurovat limit historie v kontextu a počet předchozích zpráv.
- [x] Oddělit a konfigurovat limit textu příloh v kontextu.
- [x] Přidat nastavení cílového cloudového kontextu a rezervy pro odpověď.
- [x] Pro lokální modely odvodit vstupní rozpočet z `n_ctx`.
- [x] Zachovat úplnou historii a uložené přílohy mimo omezený kontext modelu.
- [x] Upozornit, když je část historie nebo příloh vynechána.
- [x] Přidat serverovou tvorbu HTML, MD, TXT, JSON, PY, JS, CSS, CSV, DOCX, ODT, ODS, ODP, PDF, RTF, XLSX a PPTX.
- [x] Při výslovném požadavku automaticky uložit vygenerovaný soubor a zobrazit odkaz místo dlouhého zdrojového kódu.
- [x] Připojit vygenerovaný soubor k odpovědi jako trvalou přílohu pro navazující kontext.
- [x] Přidat export jednotlivé odpovědi asistenta (nejen poslední) ve zvoleném formátu.
- [x] Přidat export celé konverzace ve zvoleném formátu.
- [x] Přidat testy pro omezení kontextu, bezpečnost endpointu a vytváření souborů.
- [x] Sjednotit kontextové rozpočty při opakování požadavku s běžným chatem.
- [x] Rozšířit testy opakování o původní přílohy, internetové hledání, historii, chybové stavy a opakované pokusy.
- [x] Doplnit kontrolu ReportLab do Windows portable setupu a odstranit pevné verze Requests z opravného postupu.
- [ ] Spustit kompletní testy na Windows portable Python.
- [ ] Prakticky ověřit české znaky v PDF a otevření všech kancelářských formátů v LibreOffice / MS Office.
- [ ] Ověřit export delších odpovědí a skutečných HTML/Python/JSON kódových bloků.
- [ ] Rozhodnout případné další rozšíření o starý binární formát Word `.doc` (aktuálně se vytváří moderní `.docx`).

Poznámka: odhad převodu znaků na tokeny je přibližný. Cloudový kontext je nastavovaný uživatelem; aplikace zatím automaticky nezjišťuje skutečné kontextové okno každého konkrétního cloudového modelu.
