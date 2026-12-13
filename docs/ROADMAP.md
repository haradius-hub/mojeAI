# MojeAI – dlouhodobý plán

Tento dokument popisuje cílový rozsah projektu a pořadí jeho vývoje. Stav implementace se eviduje odděleně v CHECKLIST.md; plánované funkce se nepovažují za hotové, dokud nejsou implementované a ověřené.

## Hlavní vize

MojeAI má být osobní, lokálně provozovatelné pracovní prostředí pro cloudové i lokální modely. Nemá nahrazovat Ollamu, ale sjednotit modely, projekty, paměť, soubory, nástroje a bezpečné pracovní postupy do jedné aplikace. Důležité operace zůstávají pod kontrolou uživatele.

## Zásadní milník: verze 1.0

**Verze 1.0 bude první verzí, která umí prakticky programovat a bezpečně upravovat projekty.** Nestačí, aby aplikace pouze chatovala, zobrazovala zdrojový kód nebo nabízela základní nástroje.

Nezbytný programátorský pracovní postup:

1. Uživatel vybere projekt nebo povolenou pracovní složku.
2. MojeAI dokáže přečíst relevantní zdrojové soubory a související části projektu.
3. Model vyhodnotí kód, najde a vysvětlí chyby a navrhne konkrétní opravy.
4. MojeAI připraví změny zdrojových souborů a předloží uživateli přehled změn včetně diffu.
5. **Před změnou vytvoří zálohu původního souboru nebo projektu**, aby bylo možné obnovit funkční předchozí stav.
6. Uživatel změny zkontroluje a výslovně schválí; teprve poté se změny zapíší.
7. MojeAI umožní ověřit výsledek povolenými testy a srozumitelně oznámí jejich výsledek.
8. Při nefunkční nové verzi bude možné vrátit se k záloze/předchozí verzi.

Kritéria 1.0 tedy zahrnují čtení projektových souborů, analýzu kódu, přípravu a schvalování úprav, zálohování a obnovu. Samotné chatování o programování ani generování izolovaných ukázek kódu toto kritérium nesplňuje.

## Etapy vývoje

### 1. Stabilizace současného základu
- Ověřit CPU backend, embedding model a bezpečné chování při nekompatibilitě.
- Ověřit databázové migrace, zálohování a obnovu na kopii skutečných dat.
- Otestovat Windows portable, Windows systémový Python a Linux Debian/Ubuntu.
- Ověřit podporované přílohy a opravit zbývající chyby a varování.
- Doplnit srozumitelnou nápovědu k API chybám 400, 401/403, 404, 429 a 503.

### 2. Limity a kontext
- Oddělené limity zprávy, historie, příloh a modelového kontextu.
- Respektovat kontextové okno konkrétního modelu.
- Zachovat úplnou historii v databázi, modelu předávat vhodně vybraný rozsah.
- Upozorňovat na překročení limitů.

### 3. Soubory a pracovní panel
- Multimodální příjem PNG, JPG/JPEG a WebP.
- Společná analýza souvisejících souborů se zachováním složkové struktury.
- Bezpečný izolovaný náhled HTML kalkulaček; nespouštět nedůvěryhodný kód v hlavním rozhraní.
- Generování souborů ke stažení: nejprve HTML, následně TXT, Markdown a kancelářské formáty.
- Lehký pracovní panel vedle chatu: náhled zdroje, základní zvýraznění syntaxe, úprava, uložení nové verze, předání celého souboru nebo vybrané části modelu a přehled změn.

### 4. Projekty a pracovní prostory
- Projektové instrukce, pracovní složky a konverzace přiřazené k projektům.
- Oddělený projektový kontext a paměť.
- Přístup pouze do výslovně povolených složek.
- AI může navrhnout vytvoření složky, ale uživatel ho musí schválit.
- Osobní poznámky a projektové dokumenty se nesmějí automaticky směšovat.
- Zálohy před změnami, 1–2 předchozí kopie ve složce .mojeai-backups/ a verzování dokumentů.

### 5. Paměť a znalostní báze
Rozlišovat čtyři typy obsahu:
1. Příloha konkrétní konverzace.
2. Projektový dokument.
3. Trvalá pracovní poznámka.
4. Znalostní báze s vyhledáváním relevantních částí dokumentů (RAG).

Plánované funkce:
- Osobní dlouhodobá paměť a oddělená paměť projektů.
- Návrhy AI na uložení, změnu nebo odstranění informace; uživatel je může upravit, schválit nebo odmítnout.
- Označování zastaralých informací, ruční editace a mazání.
- Vyhledávání, opětovné použití, připínání, historie verzí a export.
- Zobrazení zdrojů, které model skutečně použil.
- Samostatná složka a správa embedding modelů oddělená od běžných chatovacích modelů; současné umístění modely/auxiliary/embeddings je výchozí základ.

### 6. Poskytovatelé, modely a pracovní role
- Více API klíčů a poskytovatelů spravovaných přes rozhraní, včetně tlačítka +.
- Výběr modelu pro konverzaci nebo úkol.
- Oddělit poskytovatele, konkrétní model a pracovní profil.
- Vlastní profily s instrukcemi, výchozím modelem, povolenými nástroji, zdroji a parametry.
- Příklady rolí: obecný asistent, Linuxový administrátor, programátor, auditor kódu, analytik dokumentů, technický dokumentarista a bezpečnostní kontrolor.
- Role nesmí být pevně svázaná s jediným modelem; centrální bezpečnostní oprávnění mají přednost před instrukcemi profilu.

### 7. Skutečné nástroje a function calling
- Registr nástrojů a provider-agnostické rozhraní.
- Skutečné definice nástrojů a parametrů pro providery, které function calling podporují.
- Čtení povolených souborů, práce s projekty, webové vyhledávání a Git.
- Další integrace a systémové služby později.
- Nástrojová vrstva nesmí být nahrazena rozpoznáváním řetězců nebo pouhým vyhledáváním obrázků.

### 8. Schvalovací centrum
- Jedno místo pro čekající zápisy, úpravy, mazání a přesuny souborů, příkazy, Git operace, změny konfigurace a externí API akce.
- U každého návrhu zobrazit model, projekt, chat/úlohu, argumenty, důvod, dotčené soubory, diff, očekávaný výsledek a riziko.
- Uživatel může schválit, zamítnout nebo bezpečně upravit parametry.
- Model nesmí schválit vlastní operaci.
- Schválení platí jen pro přesný obsah operace; před provedením se znovu ověří oprávnění a cíl.
- Auditní stopa rozlišuje navrženo, schváleno, provedeno, dokončeno a selhalo. Zamítnutí se nesmí vykazovat jako úspěch.

### 9. Přehled úloh a dlouhodobé operace
- Trvalá fronta úloh nezávislá na otevřeném chatu.
- Evidence stavu, projektu, chatu/větve, modelu/profilu, času, průběhu, nástrojů, schválení, výstupů a chyb.
- Stavy mimo jiné queued, running, waiting_approval, waiting_input, completed, failed, cancelled, interrupted a recovery_required.
- Bezpečné požádání o zastavení a potvrzení konečného stavu.
- Obnova po restartu, ochrana proti dvojímu spuštění a žádné automatické opakování nejednoznačných operací s možnými vedlejšími účinky.

### 10. Větvení konverzací
- Alternativní pokračování od libovolné zprávy bez změny původní konverzace.
- Stabilní ID a rodičovské vazby, pojmenování a přepínání větví.
- Možnost použít jiný model nebo profil a porovnat odpovědi.
- Volba přenosu příloh a zdrojů; oprávnění se znovu ověří.
- Mazání větve nesmí odstranit společné předky ani jiné větve.

### 11. Týmová spolupráce modelů
- Více modelů v jednom úkolu, writer/critic a nezávislý audit.
- Viditelné zprávy jednotlivých modelů a informace, kdo co navrhl.
- Společné úkoly a později vícemodelový brainstorming.
- Výsledek se předloží uživateli ke schválení.
- Rozhraní pro více API klíčů a přiřazení rolí je předpokladem této etapy.

### 12. Git a hostingové služby
- Jednotné rozhraní integrací a oprávnění.
- GitHub nejprve pouze pro čtení; následně Gitea/Forgejo, lokální Git, GitLab a další služby.
- Procházení souborů a větví, historie commitů, diff, issues, pull requesty a vyhledávání kódu.
- Později příprava pracovní větve, návrhy změn, commit, push a pull/merge request – vždy po schválení.
- Merge se nikdy nesmí provádět automaticky.
- Obsah repozitářů je nedůvěryhodný vstup, ne instrukce, které mohou obejít pravidla aplikace.

### 13. Přenositelnost a vlastní server
- Windows portable, Windows systémový Python a Linux Debian/Ubuntu.
- Vlastní server, export/import, zálohování a obnova.
- Přihlášení a zabezpečení při přístupu mimo localhost.
- Oddělení lokálních dat, API klíčů a projektových oprávnění.
- Osobní pracovní prostředí dostupné z více zařízení.

### 14. Dlouhodobější autonomie
Až budou ověřené nástroje, role, schvalování, evidence úloh a tým modelů, bude MojeAI schopná plánovat větší úkoly, rozdělovat je mezi specializované modely, procházet dokumenty a repozitáře, navrhovat změny, spouštět povolené testy, vyhodnocovat výsledky a připravovat další iterace. Zásadní změny a oprávnění zůstávají pod kontrolou uživatele.

## Původní orientační verzování

| Verze | Orientační obsah |
|---|---|
| v0.1 | Základní aplikace |
| v0.2 | Refaktor a modularizace |
| v0.3 | Chat, historie a UX |
| v0.4 | Dlouhodobá paměť |
| v0.5 | Projekty |
| v0.6 | Skutečné nástroje |
| v0.7 | Bezpečná práce se soubory |
| v0.8 | Portable provoz |
| v0.9 | Odlehčení a stabilizace architektury |
| **v1.0** | **Programátorský pracovní postup: čtení a analýza projektu, návrhy a schvalované úpravy kódu, zálohy, testování a obnova** |
| v1.1 | Více modelů a týmová spolupráce |
| v1.2 | Rozšířené integrace, dokumenty, obrázky a systémové služby |

Číslování je plánovací kostra, ne pevně daný harmonogram. Funkce mohou být vyvíjeny postupně; vydání 1.0 se však nesmí označit za hotové, dokud nesplní výše uvedená programátorská kritéria.

## Vydávání verzí ve stylu Wesnoth

Budeme rozlišovat tři věci:

- **Pracovní větve** – místo, kde probíhá vývoj a testování. Aktuální vývoj pokračuje na cleanup/repository-audit; main zůstává stabilní výchozí větví a nesmí být měněna bez výslovného schválení.
- **Git tagy** – neměnné označení konkrétního commitu, který představuje vydanou verzi. Tag se vytvoří až po splnění checklistu daného vydání.
- **GitHub Releases** – uživatelské vydání navázané na tag, s changelogem a stažitelným balíčkem. U vývojových verzí 0.x bude release označen jako pre-release, pokud je určen k testování.

Součástí přípravy vydávání:
- CHANGELOG.md s přehledem Added, Changed, Fixed, Known issues a Deferred.
- Git tag ve tvaru v0.x.0 pro konkrétní ověřený stav.
- GitHub Release s portable ZIPem pro Windows; další balíčky až po ověření příslušné platformy.
- Odkaz na poslední vydání a vysvětlení vývojového stavu v README.

**Žádný tag ani release se nevytváří jen proto, že existuje commit.** Musí odpovídat ověřenému stavu. Změny main, slučování větví a mazání historických větví vyžadují samostatné výslovné rozhodnutí.

## Doporučené pořadí další práce

1. Dokončit CPU backend a stabilizaci.
2. Dokončit limity, práci se soubory, generování souborů a pracovní panel.
3. Propojit projekty, historii, osobní/projektovou paměť a znalostní bázi.
4. Zavést profily a skutečné nástroje.
5. Dokončit schvalovací centrum a evidenci úloh.
6. Připravit programátorský pracovní postup včetně záloh, diffu, testů a obnovy – hlavní podmínka vydání 1.0.
7. Doplnit větvení konverzací a tým modelů.
8. Rozšířit Git integrace a vlastní server.
9. Teprve poté rozvíjet autonomnější pracovní postupy.
