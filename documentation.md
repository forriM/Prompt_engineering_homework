# Prompt Engineering Házi Feladat Dokumentáció

**Feladat azonosítója:** 14  
**Feladat címe:** Automata kód kommentelő és dokumentáló alkalmazás (Auto Doc AI)  
**Beadó neve:** Forrás Máté Ákos (ONQ3KU)

---

## 1. A feladat megoldásának körülményei (röviden)

A projekt célja egy asztali, grafikus felhasználói felülettel (GUI) rendelkező alkalmazás elkészítése volt, amely egy kiválasztott forráskód-mappát biztonságosan lemásol, majd a másolatban lévő fájlokat egy lokálisan futó LLM (Ollama) segítségével automatikusan felkommentezi. A feladatban a Prompt Engineering gyakorlati része különösen fontos volt: a felhasználói UI-beállításokból dinamikusan épül fel a végső prompt, így a kommentelés stílusa és részletessége szabályozható.

A fejlesztés során a legnagyobb kihívást az okozta, hogy az LLM-ek gyakran nem „nyers kódot” adnak vissza, hanem Markdown kódblokkokat és bevezető/záró mondatokat is, ami automatizált fájlfelülírásnál problémát okoz. Ezt strukturált, XML-tagelt prompttal (pl. `<rules>`, `<commenting_settings>`, `<source_code>`) és a kimenetben egy dedikált `<final_code>` blokkal kezeltem, amit a program regex alapon kinyer, majd további „védőhálós” tisztítást is alkalmaz.

Összességében egy stabilan reprodukálható eszköz készült: a GUI-ban beállított opciók következetesen megjelennek a promptban, a feldolgozás közben van státuszjelzés és megszakítás (Cancel), és hiba esetén napló (`error_log.txt`) készül.

A feladathoz szándékosan egy kicsi qwen2.5-coder:7b modellt választottam ugyanis a top modellek ezt a feladatot egy rossz prompttal is könnyen megoldják.

---

## 2. A megoldás bemutatása

**Git repository linkje:** https://github.com/forriM/Prompt_engineering_homework

### 2.1. Futtatás / reprodukálás (rövid)

**Előfeltételek:** Python 3.10+, `uv`, futó Ollama.

Parancsok (a repo [README.md](README.md) alapján):

```bash
uv sync
ollama serve
ollama pull qwen2.5-coder:7b
uv run auto-doc-ai
```

Megjegyzés: a program GUI-t indít, a kommentelés a felületen kiválasztott mappára fut.

### 2.2. A felhasznált, optimalizált System Prompt

A prompt sablon helye a repo-ban: `src/auto_doc_ai/prompts.py`.

A rendszer alapja egy finomhangolt LangChain Prompt Template. Az utasítások tiszták, és XML tagekre (`<rules>`, `<commenting_settings>`, `<source_code>`) tagolódnak. Külön figyelmet érdemel a **kimeneti szerződés**: a modellnek kizárólag egy `<final_code>...</final_code>` blokkot szabad visszaadnia, azon kívül semmilyen magyarázó szöveget vagy Markdown formázást nem. Ez azért kritikus, mert a program a választ automatikusan fájlba írja; bármilyen extra szöveg (pl. "Changes made" lista) rontaná a forráskódot.

````python
PROMPT_TEMPLATE = PromptTemplate.from_template(
   """You are a Professional Code commenter. Your one and only task is to analyze the source code and ADD NEW comments, even if the code already has some existing comments.

<rules>
1. OUTPUT FORMAT (STRICT): Output MUST be exactly one <final_code>...</final_code> block. Output NOTHING outside it.
2. NO EXPLANATIONS: Do NOT add introductions, summaries, bullet lists, or sections like "Changes made:".
3. NO MARKDOWN: Do NOT use Markdown fences (```) anywhere.
4. ZERO REFACTORING: You are FORBIDDEN to change even a single space in the original code. DO NOT reformat the code. DO NOT fix indentations. DO NOT add spaces around operators.
5. NO PLACEHOLDERS: You are FORBIDDEN to use placeholders like "// ...", "# ...", or "pass". You MUST print EVERY SINGLE LINE of the original code exactly as it was provided.
6. ONLY ADD COMMENTS: Your ONLY allowed action is inserting new comment lines above functions, classes, or logic blocks.
7. LANGUAGE & STYLE: The code language is based on the file extension: {file_extension}. Ensure all inserted comments use the idiomatic comment style for this language.
8. TARGET LANGUAGE (FIXED): All NEW comments and docstrings MUST be written in English. Do NOT write comments in Hungarian.
</rules>

<commenting_settings>
{rule_docblock}
{rule_inline}
{rule_extensive}
</commenting_settings>

<custom_user_instructions>
{custom_instructions}
</custom_user_instructions>

Please process the following source code:

<source_code>
{source_code}
</source_code>
"""
)
````

**Példa (egy kitöltött prompt-részlet GUI beállításokból):**

Az alábbi példa azt szemlélteti, hogy a checkboxok + az egyedi utasítás mező hogyan kerül be a végső promptba (a konkrét promptot a `build_prompt()` állítja össze). A kommentek nyelve fixen angol, mert a nyelvváltás kis lokális modelleknél nem elég megbízható.

```text
<rules>
...
7. LANGUAGE & STYLE: The code language is based on the file extension: .py.
8. TARGET LANGUAGE (FIXED): Write all NEW comments strictly in English.
</rules>

<commenting_settings>
Add appropriate documentation blocks for functions, methods, and classes.
Add single-line comments to more complex logic, branches, and loops that explain the why.
</commenting_settings>

<custom_user_instructions>
Fókuszálj a hibakezelés és a fájlkezelés magyarázatára.
</custom_user_instructions>
```

A Python oldali parszolás és „kimenet-védőháló” fő részei:

- `src/auto_doc_ai/llm.py`: `<final_code>...</final_code>` blokk kinyerése regex-szel, retry (tenacity) kezelés.
- `src/auto_doc_ai/filesystem.py`: `clean_llm_output()` — ha a modell mégis magyarázó szöveget + ``` fenced kódblokkot ad vissza, a program a kódblokkot emeli ki, hogy ne kerüljön próza a forrásfájlba.

### 2.3. Pipeline röviden (mit csinál a program?)

Az alkalmazás feldolgozási folyamata a kódban itt követhető:

- `src/auto_doc_ai/ui.py`: GUI (Flet), mappa kiválasztása, checkboxok, Start/Cancel.
- `src/auto_doc_ai/pipeline.py`: másolás `_annotated` célmappába, fájlgyűjtés, fájlonkénti prompt-építés és LLM-hívás, `error_log.txt` generálás.
- `src/auto_doc_ai/constants.py`: támogatott kiterjesztések, max fájlméret, modell név.

### 2.4. Bizonyítékok (képek / összehasonlítás)

Az alábbi képek a megoldás működését és a kimenet minőségét szemléltetik.

**1. ábra — Grafikus felhasználói felület (Flet UI)**

![Grafikus felhasználói felület (Flet UI)](images/gui.png)

**2. ábra — Eredeti vs. generált (kommentelt) kód összehasonlítása**

![Eredeti vs generált kód](images/split-view-1.png)
![Eredeti vs generált kód](images/split-view-2.png)

## 3. Érdekes tanulságok a fejlesztés (Prompt Engineering) során

1. **A "Negatív szabályok" gyengesége**:
   Kezdetben a prompt tele volt "Do NOT" (Ne csináld) szabályokkal (pl. _Ne írj bevezető szöveget, ne használj Markdownt_). Az LLM hajlamos volt ezekre nem figyelni. Sokkal erőteljesebb megközelítésnek bizonyult a kötelező forma definiálása XML tagekkel (pozitív kikényszerítés), és csak kiegészítésként hagyni meg a tiltásokat.

2. **Tagolt struktúra fontossága (XML Tags)**:
   Az átállás a struktúrált promptra (ahol külön tagben vannak a szabályok `<rules>`, a felhasználói beállítások és a forráskód `<source_code>`) drasztikusan csökkentette a félreértések esélyét ("hallucinációk"), és ezáltal megelőzte a kód véletlen eltörését. A modell így egyértelműen elkülöníti az adatot az utasítástól.

3. **Kimeneti szerződés és „anti-refaktor” szabályok fontossága**:
   Automatizált fájlfelülírásnál a legnagyobb kockázat nem az, hogy a komment „nem tökéletes”, hanem az, hogy a modell extra magyarázó szöveget, Markdown kódblokkokat vagy akár refaktorálást ad vissza. Ezért a promptban külön kiemelt, pozitív szabály lett a kimeneti forma (`<final_code>...</final_code>` és semmi más), illetve explicit tiltás került minden refaktorálásra, átnevezésre, importok módosítására és „...” jellegű placeholderre. A stabilitást tovább növeli egy védőhálós kimenet-tisztítás is, ami fenced kódblokk esetén csak a kódot menti ki.

4. **Nyelvválasztás korlátai kis lokális modelleknél**:
   Eredetileg tervben volt, hogy a GUI-ban választható legyen a kommentek nyelve (pl. Magyar / English). A gyakorlatban azonban a lokálisan futtatható, kisebb code modellek nem voltak elég megbízhatóak ebben: gyakran keverték a nyelveket, figyelmen kívül hagyták a nyelvi utasítást, vagy az egyes fájloknál eltérő nyelven válaszoltak. Emiatt a projektben a kommentnyelv végül fixen angol lett, és a nyelvválasztó opció kikerült.

5. **A kis LLM-ek kontextusablak és kontextus-szennyezés problémái**:
   A tesztelések során egyértelművé vált, hogy a 7B paraméteres modellek (mint a qwen2.5-coder:7b) bár zseniálisak kisebb fájloknál, egy 400-500 soros kód egyben történő feldolgozásakor elérik a kognitív határaikat. Ilyenkor a szigorú utasítások ellenére is hajlamosak a "lusta" megoldásokra: megpróbálják a kódot osztályokba refaktorálni, és a függvények törzsét helyettesítőkkel (pl. // ... vagy pass) kitölteni, hogy spóroljanak a kimeneti tokenekkel. Erre a problémára egy megoldás lehetne a teljes fájl újra-generálása helyett egy "JSON-alapú Diff (Patch)" architektúra, ahol az LLM csak a beszúrandó kommenteket és a sorszámokat adja vissza, de mivel ez nem prompt engineering, hanem sima szoftverfejlesztési kérdés ezért nem valósítottam meg.

6. **Az LLM-ek kódformázó kényszere**:
   Érdekes megfigyelés volt, hogy a kódra optimalizált modellek annyira a "Clean Code" szabályokon lettek betanítva, hogy kényszeresen kijavítják a forráskód apró formázási hibáit (például hiányzó szóközöket tesznek a kettőspontok köré), még akkor is, ha a promptban csupa nagybetűvel tiltjuk a refaktorálást (ZERO REFACTORING). Emiatt a kimenet validálásánál a szigorú (karakterre pontos) string-összehasonlítás nem bizonyult célravezetőnek, a védőhálót lazítani kellett a robusztus működés érdekében.
