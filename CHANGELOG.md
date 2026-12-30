# Holbox NAS – změny

# Listopad – prosinec 2026 (21. 11. – 13. 12.) – cloudová záloha, aplikace Immich a Syncthing, DLNA, VMware ESXi, FTP/SFTP, doména Active Directory, odkazy ke sdílení, analyzátor místa a servisní protokol

## 1.73.1 (30.12.2026)

- Oprava – stažení složky jako ZIP (prohlížeč souborů, odkazy ke sdílení, zálohy): už se nepřeruší, když je ve složce soubor s datem před rokem 1980.
- Oprava – soubory s názvem v jiném kódování (nahrané starým FTP programem nebo ze starých Windows): jdou stáhnout, zobrazit, přejmenovat, smazat i obnovit ze snapshotu a složka s nimi jde sdílet odkazem.
- Oprava – odkaz s omezeným počtem stažení: přerušené stahování jde dokončit ze stejné adresy.
- Oprava – schránka pro příjem souborů: celkový limit platí i při nahrávání několika souborů najednou.
- Zabezpečení odkazů ke sdílení: limit pokusů o heslo z jedné adresy už nejde obejít a server bezpečně zahodí nepřečtený zbytek požadavku.
- Odkazy ke sdílení: soubor, který NAS nesmí číst, nebo poškozený požadavek skončí srozumitelnou chybou místo přerušeného spojení.

## 1.73.0 (27.12.2026)

- FTP bez hesla (anonymní přístup): zapíná se zvlášť u každé sdílené složky, ve výchozím stavu je vypnutý. Vybereš, jestli jde jen stahovat, stahovat a nahrávat bez mazání a přepisování, nebo i mazat a přepisovat. Kdo se připojí bez hesla, vidí jen tyto složky, a to jen z místní sítě. Ostatní uživatelé se přihlašují jako dosud.
- Angličtina: nová sdílená složka ISO dostane anglický popis.

## 1.72.7 (25.12.2026)

- Přehled se načítá rychleji: první načtení, když na NASu běží virtuální počítače, i chvíle, kdy se zrovna ukládá nastavení (sdílení, uživatelé, FTP). Dosud na to čekal i několik sekund.

## 1.72.6 (25.12.2026)

- Oprava – dvoufázové ověření: zapnutí už neskončí hláškou „začni znovu – naskenuj QR kód“, i když jsi kód opsal správně.
- Obnova nastavení ze zálohy: u sdílených složek zůstane zapnuté přehrávání v TV (DLNA) a oprávnění uživatelů a skupin z domény. Dosud se obojí ztratilo.
- Odkazy ke sdílení: když je šifrovaná složka zamčená, příjemce uvidí „Soubory teď nejsou dostupné“. Dosud viděl prázdnou složku. Ve správě má takový odkaz štítek „složka je zamčená“.
- Prohlížeč souborů: u zamčené šifrované složky napíše, že je potřeba ji odemknout. Dosud vypadala jako prázdná.
- Plán zapnutí a vypnutí: mezi vypnutím a zapnutím musí být aspoň 10 minut. Jinak by NAS mohl zůstat vypnutý až do dalšího dne.
- Síť: adresu, kterou NAS mít nemůže (třeba 127.0.0.5), Holbox odmítne.
- Šifrovaná složka: po změně hesla okno potvrdí změnu hesla. Dosud psalo, že byla složka vytvořena.
- Nastavení → Systém: karta Vzhled se už nedotýká karet pod sebou.
- Nová složka: když už stejný název existuje, Holbox to napíše srozumitelně.
- Angličtina: dlaždice Aktualizace na Přehledu už neořezává text.

## 1.72.5 (24.12.2026)

- Vytažený a znovu zasunutý disk: přibylo tlačítko „Zpět online“ přímo u disku a vrácení už neskončí anglickou chybou o nečitelné kapacitě.
- Náhradní disk: když zaskočí za vadný, Holbox to napíše. Po návratu původního disku nabídne „Vrátit do zálohy“, aby byl náhradní disk připravený pro další poruchu.
- Nový pool: rozložení se po přidání dalšího disku řídí doporučením. Dosud mohlo zůstat bez ochrany, i když byla doporučená ochrana proti výpadku.
- Nový pool: názvy, které si ZFS nechává pro sebe (mirror, raidz, spare, log…), odmítne srozumitelnou hláškou.
- Sdílené složky: sdílení na odpojeném poolu má štítek „nedostupné – pool není připojený“.
- Zálohy: když na cíli dojde místo, Holbox to napíše srozumitelně. Dvojklik na „Spustit teď“ a na uložení zálohy už nic nepokazí.
- Smazání a odpojení poolu, vymazání disku a vrácení složky ze snapshotu potvrdí krátká zpráva.
- Angličtina: doplněné chybějící překlady v Úložišti.

## 1.72.4 (24.12.2026)

- Sdílené složky: když nové sdílení neprojde (název už existuje, nikdo nemá přístup, špatná adresa NFS), nezůstane po něm na disku prázdná složka.
- NFS: neplatnou adresu počítače nebo sítě Holbox odmítne. Dosud napsal „Sdílení uloženo“, ale sdílení nefungovalo.
- Sdílené složky: sdílení, ke kterému po smazání uživatele nebo skupiny nikdo nemá přístup, má štítek „nikdo nemá přístup“.
- Nová složka: jde do ní hned zapisovat ze Správce souborů, i když není sdílená.
- Dvojklik na Uložit u sdílení a skupiny nebo na „Snapshot teď“ už neskončí chybou.
- Přehled: zamčená kopie šifrované složky v místní záloze už nevyvolá výzvu k odemčení – zamčená má být.
- Historie akcí: u sdílení jen pro vybrané se zapíšou i skupiny.
- Angličtina: při velkém počtu snapshotů už po otevření stránky Snapshoty nepřestane fungovat překlad ostatních stránek.
- Telefon: tlačítka nad seznamy se už nedotýkají karty pod nimi.

## 1.72.3 (23.12.2026)

- Oprava – změna práv ke sdílené složce platí hned i pro počítače, které jsou zrovna připojené (Windows i FTP/SFTP). Když uživateli přístup odebereš, omezíš na čtení nebo sdílení nasměruješ na jinou složku, staré spojení se ukončí. Dosud mohlo až do odpojení používat původní práva a původní složku. Windows se připojí znovu samy, program pro FTP může být potřeba připojit ručně. Ostatních sdílení ve Windows se to netýká.
- Sdílené složky: upozornění na dvě sdílení stejné složky poradí i to, že dosavadní soubory přesuneš v Prohlížeči souborů.

## 1.72.2 (23.12.2026)

- Sdílené složky: když vybereš složku, kterou už sdílí jiné sdílení, Holbox na to upozorní – obě sdílení ukazují stejné soubory a různé přístupy je neoddělí. Poradí i, jak soubory oddělit. Stávající sdílení fungují beze změny.
- Diagnostika ke zprávě autorovi upozorní i na víc sdílení se stejnou složkou.
- Nová složka: Holbox odmítne název, pod kterým už uvnitř je adresář se soubory nebo soubor – nová složka by ho překryla a soubory by nebyly vidět.

## 1.72.1 (23.12.2026)

- Diagnostika ke zprávě autorovi: nová část „Sdílené složky“ – u každé složky cesta, přístup, kvóty a příznaky, upozornění na složku sdílenou uvnitř jiné sdílené složky (kdo vidí nadřazenou, vidí i vnořenou) a přehled, které složky každý uživatel opravdu vidí ve Windows a přes FTP/SFTP. Jména uživatelů a skupin se i tady nahradí (uživatel-1, skupina-1…).
- Vypnutí: text na vypínací stránce zní „Za chvíli můžeš NAS odpojit. Zapneš ho opět tlačítkem.“

## 1.72.0 (21.12.2026)

- Vypnutí a restart: když běží virtuální stroje (Home Assistant, aplikace, vlastní počítače), Holbox je nejdřív sám řádně vypne a na vypínací stránce ukazuje průběh u každého z nich („vypíná se… → vypnuto · 11 s“). Teprve potom se vypne nebo restartuje.
- Aplikace: vypnutý Home Assistant i aplikace mají jednotný stav „VYPNUTO“, stejně jako virtuální počítače.

## 1.71.9 (21.12.2026)

- Disky: Holbox si pamatuje pořadí šuplíků jen u disků, které jsou připojené, patří do některého poolu nebo byly připojené v posledních 90 dnech – staré záznamy (např. z vyzkoušených disků) se samy uklidí. Vyjmutý disk poolu si svou pozici ponechá.

## 1.71.8 (21.12.2026)

- UPS přes síť: po zapnutí NASu už nechodí zbytečné upozornění „Ztraceno spojení s UPS“ (a hned po něm „obnoveno“), když se spojení naváže během prvních minut, než naběhne síť. Skutečná ztráta spojení se hlásí dál, nově po 5 minutách bez spojení.

## 1.71.7 (20.12.2026)

- Virtuální počítač: po návratu ke snapshotu se hned ukáže „Běží“ – dřív zůstával ještě pár minut nápis „Vrací se“, i když počítač už běžel.
- Aplikace: stav na dlaždicích Home Assistanta a aplikací je psaný stejně jako u virtuálních počítačů (BĚŽÍ, ZASTAVENÁ…).

## 1.71.6 (19.12.2026)

- Přehled: když běží víc virtuálních strojů (Home Assistant, Docker aplikace, vlastní počítače), ukáže je dlaždice Aplikace s počtem a názvy – dřív byl vidět jen Home Assistant.

## 1.71.5 (19.12.2026)

- Virtuální počítač: když se při výměně nebo vysunutí ISO zrovna vypíná, změna se tiše uloží pro příští start – dřív se ukázal technický výpis chyby.

## 1.71.4 (19.12.2026)

- Knihovna ISO: nahoře je vidět, na kterém poolu knihovna je a kolik tam zbývá místa; nahrání i stažení z odkazu řekne, kam se soubor uloží.
- Knihovna ISO je teď vždy jedna – tlačítkem **Změnit pool…** se přesune celá i se soubory (zkopírují se, ověří a teprve pak se stará složka smaže; virtuální počítače i sdílená složka ISO se přepojí samy). Matoucí volba „Knihovna i na jiném poolu“ je pryč.
- Knihovna ISO ukazuje adresu sdílené složky jen tehdy, když je opravdu sdílená; jinak nabídne tlačítko Sdílet v síti.
- Výběr poolu u virtuálních počítačů nabízí nahoře (a předvybírá) pool s nejvíc volného místa, ne podle abecedy.

## 1.71.3 (19.12.2026)

- Nový virtuální počítač: volby „Linux“ a „Jiný systém“ jsou sloučené do jedné – **Linux a další systémy** (instalace z ISO nebo z hotového obrazu disku). Nastavení měly stejné; dříve vytvořené počítače fungují beze změny.
- Nový virtuální počítač: rozbalené Pokročilé se už samo nezavírá a rozepsaný formulář se nepřepisuje; USB disky a rámečky s disky NASu se k předání nenabízí (stejně jako u Home Assistanta).
- Rozbalené sekce v Aplikacích (např. Knihovna i na jiném poolu) se po automatickém obnovení stránky už nezavírají.
- USB disky NASu pozná Holbox spolehlivě u jakéhokoli řadiče – i podle toho, že je přes zařízení vidět disk.
- Knihovnu ISO Přehled nehlásí jako nezálohovanou – obrazy jdou znovu stáhnout; do zálohovací úlohy ji jde přidat ručně.

## 1.71.2 (19.12.2026)

- Knihovna ISO: když se stažení z odkazu nepovede, hláška srozumitelně řekne proč (chyba serveru, nedostupný server, došlé místo…), v angličtině je přeložená a jde zavřít křížkem.

## 1.71.1 (19.12.2026)

- Konzole virtuálního počítače: když se při otevření okna nenačte celá (přerušené spojení, změna certifikátu), stránka se sama jednou obnoví a případně poradí, co dělat – dřív zůstala černá.

## 1.71.0 (19.12.2026)

- Nové: vlastní virtuální počítače v Aplikacích – Windows 11, Linux nebo jiný systém, oddělený od NASu (k jeho datům ani systému se nedostane). Průvodce s předvolbami nastaví vše potřebné (pro Windows 11 UEFI, Secure Boot a TPM 2.0, disk a síť bez ovladačů); jde instalovat z ISO, nebo z hotového obrazu disku (.img, třeba router OpenWrt). Síť v domácí síti s vlastní adresou, oddělená (jen internet) nebo žádná; paměť, jádra, velikost disku a USB zařízení jde později změnit.
- Konzole v prohlížeči: obrazovka virtuálního počítače v novém okně (bez dalších programů a bez otevřeného portu do sítě – jen pro přihlášeného správce), Ctrl+Alt+Del, celá obrazovka, přizpůsobení velikosti a „Napsat text“ pro hesla a příkazy.
- Knihovna ISO: instalační obrazy ve složce ISO na poolu – nahrání z prohlížeče (i velké soubory, po výpadku sítě pokračuje), stažení z odkazu s kontrolou SHA256 (zabalené .gz se rozbalí samy) nebo kopírování do sdílené složky ISO. ISO jde v běžícím počítači vyměnit jako CD; vložené ISO nejde smazat.
- Virtuální počítač: spuštění a otevření konzole jedním tlačítkem, vypnutí, restart i vypnutí natvrdo, snapshoty disku (i automaticky denně), návrat ke snapshotu, obnova disku ze zálohy, spouštění se zapnutím NASu, řádné vypnutí při vypnutí NASu nebo výpadku proudu (UPS); u počítače v domácí síti se zobrazí jeho IP adresa.
- Záloha nastavení obsahuje i virtuální počítače (včetně paměti UEFI a TPM – Windows po obnově zůstane aktivovaný); disky se zálohují se svým poolem.

## 1.70.2 (19.12.2026)

- Oprava: když se smazala složka, která už měla zálohu na jiném poolu (třeba na USB disku), NAS pak při každém startu hlásil chybu připojení složek. Verze smazané složky v záloze zůstávají (v Procházet a obnovit je jde dál prohlížet a stáhnout), jen se už nepřipojují samy. Oprava se projeví po příští záloze.
- Záloha: když se smazaná složka založí znovu se stejným názvem, záloha už nehlásí varování „složka byla vrácena ke staršímu stavu“, ale informaci „složka byla založena znovu“ (verze původní složky zůstávají v záloze).
- Oprava: uživatel, který měl kvótu na složce, jež se mezitím smazala, nešel smazat (chyba „zfs userquota“).

## 1.70.1 (16.12.2026)

- Oprava: NAS mohl zamrznout při automatickém odpojování snapshotů – když se jich odpojovalo víc najednou (třeba po kontrole hlídače ransomwaru při velké změně souborů), přestalo odpovídat sdílení přes NFS a zálohy na NAS se zastavily, pomohl jen restart. Snapshoty se teď automaticky neodpojují, odpojí se při smazání podle plánu nebo při vypnutí NASu.

## 1.70.0 (16.12.2026)

- Záchranný list: v Nastavení → Zabezpečení si kdykoli vytiskneš jeden list (PDF) se vším, co je potřeba k obnově dat, když NAS shoří, ztratí se nebo se rozbije – přístup k záloze do cloudu (i s QR kódem a příkazy pro obnovu bez Holboxu), hesla šifrovaných složek a postup obnovy krok za krokem. Vytvoří se jen po zadání hesla správce, NAS ho nikam neukládá a ukáže, když list zastará; přepínačem jde funkce úplně vypnout (zapnout znovu jen s heslem správce).

## 1.69.12 (15.12.2026)

- Aplikace: na dlaždici nainstalované aplikace jsou tlačítka Otevřít a Nastavení (Nastavení otevře stránku správy aplikace), dlaždice v řadě jsou stejně vysoké a paměť je rozdělená po aplikacích (každá svou barvou, zvlášť prostředí pro aplikace) s legendou a údajem, kolik zbývá pro NAS.
- Home Assistant: v nastavení se mezi USB zařízeními už nenabízí USB disky a rámečky s disky – předání by NASu vzalo disk (a protože se předává podle typu zařízení, i všechny stejné rámečky najednou); server takové předání odmítne i sám.

## 1.69.11 (15.12.2026)

- Uživatelé: přístup ke sdíleným složkám je pod sebou – název složky a vedle něj právo (zápis, čtení); stejně u skupin.
- Koš: souhrn v jednom klidném pruhu (V koši, Automatické mazání, Koš je zapnutý pro), u souborů a složek ikony, u data smazání „před X d“ a velikost zarovnaná vpravo.
- Hlídač ransomwaru: nahoře souhrn (kolik složek hlídá, kdy byl poslední poplach), užší výběr citlivosti, hlídané složky ve sloupcích vedle sebe a v předchozích poplaších „před X d“, uživatel tučně a obnovené soubory zeleně.

## 1.69.10 (15.12.2026)

- Úložiště a disky: v rámečku poolu větší a tučnější název, tlačítka (Kontrola dat, Rozšířit…, ⋯) i údaj o zaplnění – lépe se čte.
- Úložiště a disky: barvy rámečků dalších poolů už nejsou zelená a oranžová (ty patří stavu „v pořádku“ a „pozor“), ale tyrkysová, růžová, indigová a mořská – barva poolu se tak nesplete se stavem.
- Složky: přehlednější stránka – každý pool má vlastní záhlaví se zaplněním a volným místem, složky jsou pod ním odsazené s ikonou (bez opakovaného názvu poolu) a u využitého místa je malý pruh: se kvótou ukazuje její zaplnění, bez kvóty podíl na poolu.
- Sdílené složky: složka bez technické cesty a u každé adresy pro připojení popisek systému (Windows, Mac / Linux, NFS) s tlačítkem Kopírovat.
- Sdílené složky: sdílení jsou seskupená podle poolu (záhlaví s počtem sdílení, uvnitř podle abecedy), ve sloupci Složka už se pool neopakuje.
- Uživatelé: iniciály u jména, štítek „hlavní účet“, místo ve složkách bez kvóty shrnuté do jednoho řádku s rozpisem po rozkliknutí a členové skupin jako štítky s iniciálami.
- Snapshoty: nastavení i seznam seskupené podle poolů a složek; u každé složky vidíš, jak je nastavená, kolik má snapshotů a kolik zabírají; v seznamu tři nejnovější a starší po rozkliknutí, u data „před X h“.
- Zálohování: hodnoty jsou hned vedle popisků, u poslední zálohy vidíš, jak je to dávno, úloha s chybou nebo čekající na disk má barevný okraj; záměrně nezálohované složky jsou pod sebou seskupené podle poolu.
- Na stránce Upozornění už prohlížeč nevyplňuje do vyhledávání uložené přihlašovací jméno.

## 1.69.9 (15.12.2026)

- Přehled: nové grafy výkonu – jedou plynule, osa se přizpůsobuje bez cukání, mřížka s hodnotami, síť a disky zrcadlově (stahování a čtení nahoru, odesílání a zápis dolů), pod grafem min · Ø · max a najetí myší ukáže stejný okamžik ve všech čtyřech grafech.
- Šuplíky s disky: sériové číslo je na štítku vidět celé – dlouhé se rozdělí na dva řádky.

## 1.69.8 (15.12.2026)

Na přání uživatelů nový, přehlednější vzhled disků.

- Úložiště a disky, Přehled: každý disk teď vypadá jako skutečný výměnný šuplík v serveru. Barva páčky ukazuje, do kterého poolu disk patří, kontrolky stav a činnost disku a štítek kapacitu, typ a sériové číslo – stejné, jaké je nalepené na disku. Teplota a opotřebení jsou přímo na šuplíku, takže na první pohled vidíš, který disk se blíží konci životnosti atd.
- Systémový disk má vlastní místo: v Úložišti úzký pruh pod pooly se všemi důležitými údaji a tlačítkem SMART, v Přehledu je oddělený čarou od datových disků. Pooly se tak vejdou vedle sebe a systémový disk se nezaměňuje s datovými.

## 1.69.7 (15.12.2026)

- Hlídač ransomwaru: nově založenou sdílenou složku hlídá hned (dřív až zhruba po minutě).
- NFS: po zrušení kvóty uživatele jde přes NFS znovu zapisovat i do souborů a složek, které uživatelé nahráli v době kvóty (dřív k nim měl NFS jen čtení).
- NFS ve složce s kvótou: soubory a složky nahrané přes NFS jdou přepsat i přes Windows sdílení, FTP a SFTP – Holbox jim hned doplní zápis pro ostatní uživatele (počítač s NFS je zakládá jen pro čtení ostatním). Jednou projde i soubory nahrané přes NFS dřív.
- NFS: podsložky vytvořené na stránce Složky jsou přes NFS vidět i s obsahem (dřív se ukazovaly jako prázdné a nešlo do nich zapisovat).

## 1.69.6 (15.12.2026)

- Okno O Holbox NAS: doplněné kvóty přes FTP a SFTP a obnova hlídače ransomwaru, oddíl „Co ještě není hotové“ zrušený.

## 1.69.5 (15.12.2026)

- FTP a SFTP: do složky, kde má některý uživatel kvótu, jde přes FTP a SFTP znovu zapisovat (dřív byla pro všechny jen pro čtení). Uživateli s kvótou se nahrané soubory počítají do kvóty stejně jako ve Windows a po jejím vyčerpání Holbox další soubor odmítne.
- Hlídač ransomwaru: obnova po útoku už nemaže nové soubory, které uživatel nahrál krátce před útokem a ještě nebyly ve snapshotu (platilo pro Windows sdílení i FTP). Odstraní jen vzkazy s výkupným a zašifrované kopie souborů, jejichž originál se vrátil. Ostatní nové soubory nechá na místě a napíše, kolik jich je.

## 1.69.4 (14.12.2026)

- Syncthing: návnady hlídače ransomwaru a koš sdílené složky se nesynchronizují na spárovaná zařízení – Holbox je nastaví jako výchozí ignorované soubory, takže je dostane každá nově přidaná složka (u stávající instalace po aktualizaci Syncthingu v Aplikacích).

## 1.69.3 (13.12.2026)

- Záloha nastavení na poolech: na každém poolu se drží poslední 3 zálohy nastavení (dřív 10), starší se smažou při další záloze.
- Antivirus schránek: při startu Holboxu se už nesrazí dvě aktualizace virové databáze (služba aktualizace se pak hlásila jako chybná v diagnostice).

## 1.69.2 (13.12.2026)

- Hlídač ransomwaru: obnova po útoku smaže zašifrovanou kopii souboru jen tehdy, když se podařilo vrátit originál. Soubory, které vznikly až po posledním snapshotu, tak zůstanou aspoň v zašifrované podobě a nezmizí úplně.
- Obnovení továrního nastavení teď zruší i odkazy ke sdílení (po znovupřipojení poolu by jinak staré odkazy fungovaly), vypne FTP a SFTP a smaže uložené přístupy ke cloudové záloze.
- Výměna disku: upozornění „disk odebrán“, které ZFS pošle po dokončené výměně, už se neukazuje jako chyba, když je pool v pořádku.

## 1.69.1 (13.12.2026)

- Záloha nastavení na poolech: v Nastavení jde ukládání zapnout hned zadáním hesla správce – není třeba se odhlásit a znovu přihlásit (např. po aktualizaci).
- Hlídač ransomwaru: při ukončení planého poplachu jde rovnou smazat i snapshoty poplachu (volba v okně Odblokovat a ukončit poplach, předem zaškrtnutá, pokud se neobnovovaly soubory) – v seznamu snapshotů pak nezůstávají.

## 1.69.0 (13.12.2026)
- **Záloha nastavení na poolech:** Holbox po každé změně nastavení uloží zašifrovanou zálohu nastavení i na všechny datové pooly (skrytá složka, posledních 10 záloh). Když odejde systémový disk nebo Holbox přeinstaluješ, stačí pool importovat – průvodce prvním spuštěním i okno po importu poolu zálohu najdou a nabídnou obnovu (vybereš, co obnovit). Zálohu otevře heslo správce, které platilo v době zálohy. Na kartě Nastavení → Systém → Záloha nastavení na poolech je přehled záloh a ruční obnova.
- **Pool připojený později:** pool z jiného Holboxu nebo s novější zálohou Holbox nepřepíše, dokud se nerozhodneš (Obnovit nastavení / Nepoužít a ukládat sem). Sdílené složky obnovené dřív, než se pool připojil, začnou fungovat hned po jeho importu.
- **Disk s poolem k importu:** když připojíš disk s poolem, který jde importovat, Holbox to ohlásí ve zvonku.
- **Hlídač ransomwaru:** při kopírování starých záloh na NAS (třeba z Dolphinu) mohl vyhlásit planý poplach a zablokovat počítač – staré soubory s koncovkou jako .XXX (např. z DOSu) bral za ransomware. Dokončení kopie (soubor.part → soubor) se teď bere jako nahrání nového souboru i u krátkých jmen bez koncovky a ze seznamu podezřelých koncovek zmizely obecné koncovky dávno zaniklých ransomwarů (.xxx, .aaa, .abc, .ccc, .micro, .stop, .pay…). Skutečné přejmenovávání souborů na .locked, .encrypted apod. hlídač zachytí jako dosud.

## 1.68.5 (11.12.2026)
- **Vzdálený přístup:** po „Zrušit“ přihlašování do Tailscale karta dál ukazovala odkaz pro přihlášení, který ale nic neudělal (Tailscale byl zastavený) – teď ukáže tlačítko Zapnout a s ním nový platný odkaz.

## 1.68.4 (11.12.2026)
- **Výpadek spojení:** místo technické hlášky „Failed to fetch“ správa srozumitelně řekne, že se spojení s NASem přerušilo a ať obnovíš stránku a případně znovu potvrdíš certifikát – stává se po změně adresy NASu nebo po připojení Tailscale, kdy NAS obnoví svůj certifikát.
- **Certifikát správy:** po odpojení Tailscale (nebo když NASu ubude adresa) už NAS zbytečně nevystavuje nový certifikát – prohlížeč tak nehlásí chybu spojení. Nový certifikát vzniká jen při nové adrese nebo názvu NASu.

## 1.68.3 (11.12.2026)
- **První nastavení:** po čisté instalaci se místo průvodce prvním nastavením (založení účtu správce) po pár vteřinách ukázalo přihlášení – a do správy se pak nedalo dostat. Průvodce teď zůstane na obrazovce.
- **První nastavení:** krok založení účtu správce jasně říká, že se zakládá nové jméno a heslo do správy (aspoň 8 znaků) a že to není heslo zadané při instalaci; krátké heslo průvodce odmítne hned.

## 1.68.2 (11.12.2026)
- **Dvoufázové ověření:** nápověda pro ztracený mobil teď uvádí, že přes SSH se jako root přihlásíš jen klíčem (od 1.68.1) – jinak příkaz spusť u monitoru a klávesnice.
- **Antivirus pro schránky:** po startu NASu se občas objevila chyba služby clamav-freshclam-once (dvě služby stahovaly virové databáze současně) – zbytečná druhá služba je vypnutá, databáze se stahují dál jako dosud.

## 1.68.1 (11.12.2026)
- **Zabezpečení SSH:** do systému se přes SSH dá přihlásit už jen klíčem, heslem nikdo – hádání hesel přes SSH tak nemá smysl. Přihlášení do správy Holboxu (jméno, heslo, případně dvoufázové ověření), sdílení, FTP/SFTP Holboxu i zálohy a párování mezi Holboxy fungují beze změny. Kdo heslo pro SSH opravdu potřebuje, může ho povolit v souboru `/etc/ssh/sshd_config.d/00-holbox.conf` – aktualizace jeho úpravu nepřepíše.

## 1.68.0 (10.12.2026)
- **Servisní protokol v PDF:** NAS každý měsíc sám sepíše přehledný protokol – celkové hodnocení a doporučení, systém, pooly a jejich zaplnění za měsíc (s grafem), kontrola dat, disky (SMART), zálohy, snapshoty, upozornění v období, UPS a zabezpečení. Protokol najdeš na stránce Upozornění, můžeš si ho kdykoli vytvořit i hned a nechat poslat e-mailem jako přílohu nebo do Telegramu. Hodí se pro vlastní přehled i pro správce, který NAS stará někomu jinému.
- **Zabezpečení správy:** správa nově posílá zásady zabezpečení obsahu (Content-Security-Policy), Referrer-Policy a Permissions-Policy – prohlížeč spustí jen skripty Holboxu, stránku nejde vložit do cizího webu a adresa NASu neodchází na cizí weby. Výsledky bezpečnostních testů (OWASP ZAP, Lynis, ruční testy) jsou zveřejněné na webu Holboxu.
- **Hlídač ransomwaru:** hromadné nahrání nových souborů (třeba synchronizace mnoha fotek přes Syncthing) těsně před automatickým snapshotem už nespustí planý poplach – o „přepsání“ rozhoduje jen snapshot pořízený před změnou.

## 1.67.3 (10.12.2026)
- **Uspávání disků:** po čisté instalaci už se při prvním startu neobjeví chyba služby hd-idle v logu a diagnostice (dokud uspávání nenastavíš, služba zůstane vypnutá).

## 1.67.0 (7.12.2026)
- **Odkazy ke sdílení:** soubor nebo celou složku pošleš odkazem komukoli – nepotřebuje účet ani program, stačí prohlížeč (Sdílení → Odkazy ke sdílení, nebo tlačítko u souboru ve Správci souborů). Odkaz může mít heslo, platnost (1 den až 1 rok) a nejvyšší počet stažení; složka se stahuje po souborech nebo celá jako ZIP, přerušené stahování jde navázat. Odkaz jde kdykoli vypnout nebo zrušit a Holbox ukáže, kolikrát se stahovalo. Každý odkaz má i QR kód.
- **Schránka pro příjem souborů:** odkaz, přes který ti kdokoli pošle soubory rovnou do vybrané složky NASu – přetáhne je do okna prohlížeče a vidí průběh, rychlost i zbývající čas. Existující soubory se nikdy nepřepíšou (stejné jméno dostane „(2)“), lze nastavit nejvyšší velikost souboru i celé schránky, heslo a platnost. Po dokončení přijde jedno souhrnné upozornění. Na přání se soubory kontrolují **antivirem ClamAV** – soubor s virem se neuloží a přijde upozornění (antivirus se nainstaluje až při zapnutí).
- **Odkazy z internetu:** v síti odkazy fungují hned; z internetu přes vlastní Tailscale Funnel jedním přepínačem (bez otevírání portů na routeru). Přes internet je dostupná jen stránka odkazu, správa NASu ne. Opakované špatné heslo odkaz na chvíli zablokuje.
- **Analyzátor místa:** stránka Využití místa ukáže pool jedním pruhem – data, snapshoty, virtuální disky a volno – a upozorní, když snapshoty drží hodně smazaných dat. Tlačítko **Prozkoumat** u složky projde všechny soubory a ukáže **mapu složek** (proklikem dovnitř), **největší soubory**, **staré velké soubory** (nad 1 GB, dva roky beze změny), **duplicity** (stejný obsah ověřený kontrolním součtem, bez ohledu na jméno) a rozdělení **podle typu** (fotky, video, archivy…). Soubor jde rovnou otevřít ve Správci souborů nebo smazat do Koše; Holbox řekne, kdy se místo opravdu uvolní (koš, snapshoty – „nejpozději za X dní“). Prohledávání běží s nízkou prioritou, NAS mezitím normálně funguje.
- **Vzdálený přístup:** vstupní uzly Tailscale Funnelu se už nezobrazují v seznamu zařízení.

## 1.66.3 (6.12.2026)
- **iSCSI disky:** disk o velikosti 1 GB nešel vytvořit (hláška „velikost 1 GB – 1 PB“) – opraveno; stejně tak zvětšení disku.
- **Aktualizace:** když je nainstalovaná nejnovější verze, tlačítko teď ukazuje „Máš nejnovější verzi“ místo šedého „Aktualizovat na“ se stejnou verzí.

## 1.66.2 (5.12.2026)
- **Doména (Active Directory):** účet správce domény jde při připojení zadat i ve tvaru `FIRMA\jméno` nebo `jméno@firma.cz` – dřív se odmítl s matoucí hláškou „vyplň jméno a heslo“.
- **FTP a SFTP:** port SFTP už nejde nastavit na port, který používá jiná služba NASu (třeba NFS nebo iSCSI) – FTP i SFTP by pak nenaběhly. Holbox rovnou řekne, ať se zvolí jiný.
- **Logy systému:** při každém startu se v deníku zbytečně objevovala chyba nepotřebné služby NFS (blkmapd) – služba je vypnutá.

## 1.66.1 (3.12.2026)
- **Sdílené složky:** doménoví uživatelé a skupiny měli v seznamu sdílení rušivý bílý rámeček – opraveno.

## 1.66.0 (3.12.2026)
- **Doména (Active Directory):** Holbox se dá připojit do firemní domény Active Directory (Pokročilé → Doména). Stačí zadat adresu řadiče domény a účet správce domény; Holbox nejdřív ukáže, co v síti našel, a teprve pak se připojí. Ve sdílených složkách pak jde přidat doménové uživatele a skupiny (hledání podle jména) a nastavit jim čtení i zápis nebo jen čtení. Počítače v doméně se ke složkám přihlásí bez zadávání hesla, ostatní firemním jménem a heslem. Místní uživatelé Holboxu fungují dál. Hlídač ransomwaru i protokol změn vidí doménové uživatele jejich jménem. Odpojení z domény vrátí původní nastavení. FTP a SFTP zůstávají jen pro místní uživatele.

## 1.65.0 (3.12.2026)
- **Vzhled:** v Nastavení → Systém se dá vybrat vzhled správy – kromě tmavého, tyrkysového a světlého i retro vzhledy jako staré monitory: **Hercules jantar**, **Hercules zelený**, **černobílý** a **CGA**. Písmo s pevnou šířkou, ostré rohy a jemné řádkování obrazovky; chyby blikají, aby byly vidět i v jednobarevném vzhledu. Vzhled si pamatuje prohlížeč.

## 1.64.1 (3.12.2026)
- **Hlídač ransomwaru:** útok přes sdílení ve Windows ve složce synchronizované Syncthingem se při velké zátěži mohl připsat Syncthingu místo útočníkovi – teď se vždy zablokuje skutečný uživatel a počítač.
- **Home Assistant:** instalace s diskem 32 GB s nejnovějším Home Assistant OS selhala a po neúspěchu zůstal založený disk, kvůli kterému nešlo instalaci zopakovat – opraveno.
- **Aktualizace:** v angličtině zůstával nadpis „Co je nového“ česky – opraveno.

## 1.64.0 (3.12.2026)
- **FTP a SFTP:** ke sdíleným složkám se dá připojit i programy jako FileZilla, WinSCP nebo Total Commander. Zapíná se na stránce Sdílené složky (karta FTP a SFTP): šifrované FTP (FTPS, port 21), na přání i nešifrované pro staré zařízení, a SFTP (přes SSH, port 2222 – lze změnit). Přihlašují se stejní uživatelé se stejným heslem a oprávněními jako ve Windows; každý vidí jen své složky a zapisuje jen tam, kde má „čtení i zápis“. Pět špatných hesel za 10 minut adresu na půl hodiny zablokuje (FTP i SFTP); počítač zablokovaný hlídačem ransomwaru se nepřipojí a jeho otevřená spojení se ukončí. **Hlídač ransomwaru hlídá i FTP a SFTP** podle stejných pravidel – při útoku zablokuje uživatele i počítač a soubory vrátí ze snapshotu; hromadné změny přes FTP ve složce synchronizované Syncthingem si nesplete se Syncthingem. Koš, snapshoty a návnady hlídače nejsou přes FTP vidět. Přerušené nahrávání jde navázat. Server se nainstaluje až při prvním zapnutí. Uživatelé založení před zapnutím FTP si musí heslo jednou nastavit znovu (karta je vypíše).

## 1.63.13 (2.12.2026)
- **Hledání souboru (Obnovit…, Snapshoty):** dvě hledání spuštěná ve stejnou chvíli (třeba ve dvou oknech prohlížeče) mohla zaseknout přístup ke snapshotům až do restartu NASu – chyba v ZFS při souběžném procházení snapshotů. Holbox teď pustí jen jedno hledání naráz; druhé hned oznámí, že hledání už běží.

## 1.63.12 (2.12.2026)
- **Aplikace ve VMware:** u kontroly sítě aplikací Holbox ve VMware připomene povolit na vSwitchi *Promiscuous mode* a *Forged transmits* – bez nich virtuální stroj aplikace (Home Assistant, Immich, Syncthing) síť nedostane.

## 1.63.11 (2.12.2026)
Další opravy z testu Holboxu na VMware ESXi:
- **Pooly po restartu bez sériových čísel disků:** když disky ve VMware nemají sériové číslo (bez `disk.EnableUUID`) a po restartu se prohodí jejich pořadí, pool se nepřipojil a bylo nutné ho ručně importovat. Holbox teď takové disky pozná podle místa na řadiči disků a pool se připojí sám – i pool vytvořený ve starší verzi (při prvním startu se přepne na stálé názvy disků).
- **Uspávání disků:** virtuální disk VMware se už nenabízí k uspávání jako pevný disk.
- **Aplikace ve virtuálním stroji:** když Holbox běží ve VM bez vnořené virtualizace, Aplikace místo rady „zapni virtualizaci v BIOSu“ poradí, co nastavit ve VMware nebo v Proxmoxu.
- **Průvodce prvním nastavením:** upozornění na `disk.EnableUUID` se ve VMware zobrazí i v kroku Úložiště.
- **Nová verze v menu:** když je dostupná nová verze Holboxu, svítí u Aktualizací v levém menu červený bod (dřív modrý), aby nezapadl.
- **Stránka Aktualizace:** průběh poslední aktualizace a „Co je nového“ jsou hned pod přehledem verzí, nad sekcí Údržba a návrat.

## 1.63.10 (1.12.2026)
Opravy z testu Holboxu jako virtuálního stroje na VMware ESXi:
- **Stav disků ve VMware:** virtuální stroj VMware má disketovou mechaniku, kterou Holbox bral jako disk – kontrola zdraví disků kvůli ní hlásila chybu (průvodce poolem, kontrola po aktualizaci). Disketové mechaniky se už mezi disky nezobrazují a jedno neobvyklé zařízení už kontrolu zdraví neshodí.
- **Import poolu z disků bez sériového čísla:** „Importovat pool“ najde pool i na discích, které nemají sériové číslo (VMware bez nastavení `disk.EnableUUID`). Dřív ho nenašel, i když data na discích byla v pořádku.
- **Upozornění ve VMware:** když disky ve VMware nemají sériové číslo, Úložiště poradí nastavit ve virtuálním stroji `disk.EnableUUID = TRUE` – bez něj se pooly po restartu nemusí samy připojit.

## 1.63.9 (1.12.2026)
- **Holbox ve virtuálním stroji VMware ESXi nebo Hyper-V:** virtuální disky se v Úložišti a průvodci poolem zobrazují jako „virtuální“ (dřív jako HDD) a Holbox u nich nezkouší SMART – disk v mřížce už nenabízí okno se zdravím disku, které ve VM nemá co ukázat. Skutečných disků se změna netýká.

## 1.63.8 (30.11.2026)
- **Sdílení – úklid:** ze Samby zmizely výchozí sekce Debianu pro domovské složky a tiskárny (Holbox je nepoužívá) a tisk přes Sambu je vypnutý. Sdílené složky se nemění.
- **UPS na jiném počítači:** při startu hlídání UPS už v logu systému není chyba o chybějícím souboru `nut-common-tmpfiles.conf`.

## 1.63.7 (30.11.2026)
- **Záloha do cloudu bez internetu:** když NAS nemá spojení s B2 (výpadek internetu, DNS) nebo klíč přestal platit, záloha to pozná do půl minuty a napíše srozumitelně, co se děje. Dřív čekala 3 minuty a skončila technickou hláškou „Command … timed out after 180 seconds“.
- **Klíč NASu pro zálohy přes síť:** popisek na konci klíče je `holbox@<název NASu>` místo starého `archa-nas@…`. Existující klíč se jen přejmenuje – zůstává stejný, na cílových serverech není potřeba nic měnit.

## 1.63.6 (29.11.2026)
- **Instalace Immich – úprava okna:** volby „Nová složka Immich v poolu“ a „Existující složka“ mají popisek na jednom řádku a výběr poolu/složky vedle sebe zarovnaný (dřív se popisek lámal do tří řádků).

## 1.63.5 (29.11.2026)
- **Správce souborů – obnovení po smazání:** po smazání (a jiné rychlé úloze, která doběhne hned) se panely obnoví samy – smazaná složka už nezůstane vidět až do obnovení stránky.
- **Správce souborů – nápověda o koši:** nápověda už netvrdí, že smazané jde vždy do koše. Do koše jde jen tam, kde má sdílená složka koš zapnutý; jinde je smazání trvalé (dialog na to upozorní, v patičce panelu je „bez koše“).

## 1.63.4 (29.11.2026)
Opravy z celkového testu jako uživatel (SMB z počítače, nový uživatel, kvóty, koš, snapshoty, DLNA, simulovaný ransomware):
- **Hlídač ransomwaru – obnova nové složky:** když útok zasáhne složku, která ještě nemá snapshot starší než minutu před útokem (třeba založenou před chvílí), obnova použije poslední snapshot před první podezřelou změnou. Dřív takovou složku vynechala.
- **Hlídač – poctivý výsledek obnovy:** když pro složku není žádný snapshot z doby před útokem, stránka hlídače to napíše (kolik souborů a ve které složce nešlo vrátit, co zkusit dál). Dřív hlásila „Obnoveno: 0 souborů“, jako by bylo hotovo.
- **Hlídač – zasažené složky:** seznam ukazuje i složky, kterých se útok dotkl těsně po poplachu (dřív jen ty do chvíle poplachu).
- **Hlídač – dva poplachy po sobě:** obnova po druhém poplachu už nesahá na změny patřící k předchozímu, už ukončenému poplachu.

## 1.63.3 (29.11.2026)
- **Správce souborů – hned ovládání klávesnicí:** po otevření správce je kurzor rovnou v levém panelu, šipky fungují bez kliknutí do okna. Kurzor klávesnice zůstane v panelu i po zavření dialogu (kopírování, přejmenování…) a po tlačítkách Obnovit, Prohodit a Stejná složka.

## 1.63.2 (29.11.2026)
- **Správce souborů – Nápověda:** tlačítko **Nápověda** v liště správce ukáže přehledně, co správce umí, co naopak nedělá (aby se nic nerozbilo: datasety, snapshoty, koš, zálohy, sdílení a práva zůstávají nedotčené) a všechny klávesy a ovládání myší.
- **Lišta správce na běžném monitoru v jednom řádku:** štítky kláves F5–F8 se na užší obrazovce schovají (zůstávají v nápovědě a v popiscích tlačítek).

## 1.63.1 (29.11.2026)
- **Správce souborů – rychlý pohyb ve velké složce:** šipky, Mezerník, klikání a výběr už nepřekreslují celý panel, mění jen dotčené řádky. Ve složce s tisíci fotkami se kurzor posouvá okamžitě (5 000 souborů: méně než 1 ms na krok).

## 1.63.0 (29.11.2026)
- **Správce souborů – dva panely:** v Prohlížeči souborů je přepínač **Procházet / Správce souborů**. Správce má levý a pravý panel jako Total Commander: vybereš soubory a složky v jednom panelu a **zkopíruješ** nebo **přesuneš** je do složky ve druhém – přímo na NASu, bez cesty přes síť a počítač nemusí být zapnutý. Funguje mezi složkami i mezi pooly.
- **Průběh kopírování:** úloha běží na NASu na pozadí – ukazuje procenta, počet souborů, GB, rychlost a odhad, kolik zbývá; jde zastavit. Když odejdeš na jinou stránku, průběh je vidět v okénku vpravo dole. Na konci je přehled, co se případně nepovedlo (třeba soubor bez oprávnění).
- **Kolize jmen:** když v cíli soubor se stejným jménem už je, vybereš **Přeskočit**, **Ponechat oba** (nový dostane „… (kopie)“) nebo **Přepsat**. Přepis je naráz – rozpracovaný soubor nikdy nepřepíše ten starý.
- **Přejmenovat, Nová složka, Smazat:** smazané jde do **koše** sdílené složky (vrátíš ho na stránce Koš), u složky bez koše dialog upozorní, že je smazání trvalé.
- **Ovládání jako v Commanderu:** Tab přepíná panel, šipky, Mezerník/Insert vybírá, Enter otevře, Backspace o úroveň výš, Ctrl+A vše, F5 kopírovat, F6 přesunout, F7 nová složka, F2 přejmenovat, F8/Delete smazat; přetažení myší do druhého panelu = kopie (se Shiftem přesun). Funguje i na telefonu (panely pod sebou).
- **Bezpečně:** úlohy běží jako uživatel sdílení, ne jako správce systému – smějí jen to, co sdílení. Samostatné složky NASu (datasety), snapshoty, koš a zálohy se ve správci nepřesouvají ani nemažou; zamčené šifrované složky a cíle záloh jsou jen pro čtení; nastavení sdílení ani práva složek se nemění. Nové soubory dostanou stejná práva jako při kopírování přes síť. Hlídač ransomwaru vlastní kopírování správce nepočítá jako útok (jen u těch položek, se kterými úloha pracuje).
- **Rychle:** kopie v rámci jednoho poolu využívá klonování bloků ZFS (stovky MB za zlomek sekundy, bez místa navíc), přesun v rámci jedné složky NASu je okamžitý.

## 1.62.3 (29.11.2026)
- **Nové sdílení – volba snapshotů:** když v okně Nové sdílení zakládáš rovnou novou složku, je tam zaškrtávátko **Automatické snapshoty** (výchozí zapnuté) – stejně jako u Nové složky. Dřív se snapshoty zapnuly vždy.
- **Aktualizace:** tlačítko AKTUALIZOVAT SYS+NAS už neukazuje počet balíčků (Holbox se vždy aktualizuje rovnou na nejnovější verzi; počet balíčků systému je dál na kartě Systém Debian).

## 1.62.2 (29.11.2026)
- **Hlídač ransomwaru – kopírování fotek bez falešného poplachu:** programy, které kopírují nejdřív do dočasného souboru a na konci ho přejmenují (správce souborů v Linuxu „foto.jpg.part“ → „foto.jpg“, prohlížeče, rsync), už nespouští poplach. Nahrání nového souboru se nepočítá; počítá se jen, když se tím přepíše soubor, který na NASu už byl.

## 1.62.1 (29.11.2026)
- **Aplikace – jedna změna naráz:** když se právě instaluje, aktualizuje nebo odebírá jedna aplikace, druhou jde změnit až potom (sdílí jedno prostředí – souběh by si přepisoval nastavení).
- **Paměť virtuálních strojů:** nastavení paměti Home Assistanta počítá i s prostředím pro aplikace (dřív šlo přidělit víc paměti, než počítač má).
- **Pro televize (DLNA):** změna sdílení uložená ve chvíli, kdy se DLNA zrovna nastavovalo, se už neztratí – nastaví se hned potom.
- **Hlídač ransomwaru:** poplach ze sdílení a ze Syncthingu ve stejnou chvíli nevytvoří dva poplachy přes sebe.

## 1.62.0 (29.11.2026)
- **Pro televize (DLNA):** u sdílené složky jde zaškrtnout **Pro televize (DLNA)** – filmy, hudbu a fotky z ní pak najdou televize, Kodi, VLC a další přehrávače v domácí síti, bez nastavování. Jen pro čtení, koš a snapshoty se nezobrazují. Program MiniDLNA se nainstaluje až při prvním zapnutí. Na stránce Sdílené složky je karta se stavem, počty souborů, názvem v televizi a tlačítkem Prohledat znovu.
- **Hlídač ransomwaru i pro Syncthing:** složky, které synchronizuje Syncthing, hlídač sleduje přímo na disku (Syncthing nezapisuje přes sdílení). Když napadený počítač začne přes synchronizaci šifrovat soubory, Holbox Syncthing okamžitě zastaví, udělá snapshot a soubory jde vrátit tlačítkem Obnovit – včetně změn, které stihly dorazit těsně po poplachu. Po ukončení poplachu se Syncthing zase spustí. Návnady jsou i ve složkách Syncthingu.
- **Záloha nastavení i s aplikacemi:** prostředí pro aplikace (Immich, Syncthing) se ukládá do zálohy nastavení; po přeinstalaci NASu a importu poolu se spustí ze svého disku i s nastavením a hesly aplikací. Soubor s hesly aplikací čte jen systém.
- **Oprava – stav hlídače při souběhu:** když do stavu hlídače zapisovalo víc částí najednou (obnova a sledování), soubor se mohl poškodit a poplach pak nešel ukončit. Zápis je teď vždy celý a pod zámkem.

## 1.61.0 (28.11.2026)
- **Na časté dotazy uživatelů doplněné programy Immich a Syncthing:** nové aplikace přímo v Holboxu – Immich pro fotky a videa z mobilů a Syncthing pro synchronizaci složek mezi počítači a mobilem. Instalují se průvodcem na pár kliknutí (s průběhem jako u Home Assistanta), podrobnosti níže.
- **Aplikace jako dlaždice:** stránka Aplikace ukazuje nahoře nainstalované aplikace a pod nimi nabídku. Home Assistant je jedna z dlaždic – kliknutím se otevře jeho stránka beze změny. Dole je přehled paměti: kolik berou aplikace a kolik zbývá NASu.
- **Immich (fotky z mobilů):** jako Google Fotky, ale doma – aplikace v mobilu (Android i iPhone) sama nahrává fotky a videa do složky na NASu, hledání podle obsahu, tváře, mapa. Průvodce se zeptá, kam fotky ukládat (nová složka Immich nebo existující), a můžeš připojit fotky, které už na NASu máš – jen pro čtení.
- **Syncthing (synchronizace složek):** vybrané složky z NASu stejné na počítačích a mobilu, bez cloudu. Přihlašovací údaje do jeho webu vytvoří Holbox sám.
- **Vždy nejnovější verze:** aplikace se instalují a aktualizují na poslední vydanou verzi (Immich podle oficiálních souborů z vydání). Před každou aktualizací Holbox uloží snapshot, takže se jde vrátit.
- **Bezpečně oddělené:** aplikace běží v samostatném prostředí s Dockerem (vlastní virtuální stroj s Debianem 13) – k systému NASu se nedostanou, vidí jen složky, které jim vybereš. Nic z toho není v instalaci předem: stáhne se až s první aplikací (průvodce s průběhem jako u Home Assistanta). Disk prostředí je v poolu, kryjí ho snapshoty a zálohy.
- **Aktualizace:** tlačítko pro aktualizaci systému i NASu je větší dvouřádková dlaždice **AKTUALIZOVAT / SYS+NAS** (s počtem čekajících aktualizací) – dřív „Aktualizovat vše (systém i NAS)“.

## 1.60.0 (28.11.2026)
- **Diagnostika ke zprávě autorovi:** v okně 💬 (nová zpráva i odpověď) jde zaškrtnout **Přiložit diagnostiku** – stav disků a SMART, poolů, služeb, záloh a aktualizací, upozornění za týden a chyby z logů za 24 hodin. Autor tak u problému hned vidí, co se děje, a nemusí se doptávat. Ve výchozím stavu je vypnutá a tlačítko **Co se odešle?** ukáže přesně ten text, který odejde.
- **Citlivé údaje se nahradí už v NASu:** IP a MAC adresy, e-maily, název NASu, jména uživatelů, sériová čísla (zůstanou poslední 4 znaky), klíče, tokeny a hesla. Jména souborů se neposílají (cesty jen po první složku), protokol změn ve sdílení ani záznamy hlídače ransomwaru také ne. Na serveru autora se diagnostika sama smaže po 30 dnech, se zprávou i dřív. Popsáno na stránce soukromí.

## 1.59.1 (28.11.2026)
- **Vyhledávání v horní liště:** pole Hledat… je na počítači v horní liště hned vedle verze (výsledky se rozbalí pod ním), na telefonu zůstává v rozbaleném menu. Na užších obrazovkách se v liště schová nápis HOLBOX NAS (logo a verze zůstanou), aby se vše vešlo na jeden řádek.

## 1.59.0 (28.11.2026)
- **Vyhledávání:** nahoře v menu je pole **Hledat…** (otevře se i klávesou **Ctrl+K** nebo **/**). Najde funkce a nastavení podle slov, která člověk opravdu píše – třeba „heslo“, „pevná ip“, „telegram“, „blikat“ nebo „cena cloud“ – i bez diakritiky a s drobným překlepem. Kliknutím se otevře správná stránka (i záložka Nastavení), posune se k místu a krátce ho zvýrazní, případně rovnou otevře okno (Nový uživatel, Nový pool…).
- **Hledání věcí v NASu:** stejné pole najde i složky, sdílení, uživatele, skupiny, disky (podle pozice, velikosti nebo konce sériového čísla), pooly, úlohy záloh a iSCSI disky – klik otevře jejich úpravu nebo zdraví disku. Poslední řádek předá hledání souboru do **Obnovit…** (soubory, koš, snapshoty a zálohy). Ovládá se i šipkami a Enterem; na telefonu je pole v rozbaleném menu.
- **Záměrně nezálohované složky:** tlačítko pro vrácení se jmenuje **Znovu upozorňovat** (dřív „Zase upozorňovat“).

## 1.58.6 (28.11.2026)
- **Záměrně nezálohované složky:** v Přehledu u složky „nespadá pod žádnou zálohu“ je tlačítko **Nezálohovat** – složka (i její podsložky) se pak už nehlásí. Hodí se pro složky, které jsou samy zálohou jiného stroje, nebo pro data, která jde snadno získat znovu. Seznam je na stránce Zálohování, kde jde tlačítkem **Zase upozorňovat** vrátit; ukládá se i do zálohy nastavení.

## 1.58.5 (28.11.2026)
- **Home Assistant – návrat ke snapshotu s průběhem:** po kliknutí na Vrátit je vidět, co se děje – kroky Řádné vypnutí → Vrácení disku ke snapshotu → Spuštění virtuálního stroje → Start systému → Start Home Assistantu, s ukazatelem a časem (dřív to vypadalo, že se nic neděje). Návrat běží na pozadí, stránku jde i zavřít.

## 1.58.4 (28.11.2026)
- **Smazání zálohy z cloudu:** při smazání úlohy zálohy do cloudu jde zaškrtnout **Smazat i celou zálohu v cloudu** (potvrzení napsáním názvu úlohy). Holbox na pozadí smaže z bucketu všechny soubory zálohy včetně skrytých starých verzí, takže se za ni už nic neplatí; výsledek přijde do zvonečku. Ostatní data v bucketu zůstanou.

## 1.58.3 (28.11.2026)
- **Zálohování:** zatržítko „Úloha zapnutá“ se teď jmenuje **Zálohovat podle plánu (úloha zapnutá)** – je jasnější, že odškrtnutím se jen pozastaví plánované zálohy (ručně jde zálohu spustit dál), nejde o úplnou / rozdílovou zálohu.

## 1.58.2 (28.11.2026)
- **Návnady hlídače ransomwaru skryté:** soubory `_holbox_hlidac.*` se už neukazují v Prohlížeči souborů, při procházení snapshotů a záloh (USB disk, jiný Holbox, cloud), ve staženém ZIPu ani mezi největšími soubory v Co zabírá místo. Do cloudové zálohy se nenahrávají. Hlídač je dál používá – ve sdílených složkách zůstávají.
- **Oprava zálohy do cloudu:** měsíční verze se při promazávání nepočítaly – po 30 dnech by zůstaly jen denní. Teď se drží i měsíční (výchozích 12). Heslo k šifrování leží v paměti NASu jen po dobu zálohy.
- **Zálohy do cloudu v anglickém rozhraní:** chybová hlášení (klíč B2, heslo, bucket…) i v angličtině; obnova z cloudu se zapisuje do Protokolu změn.
- **Procházení zálohy z cloudu:** když okno minule nezůstalo řádně zavřené, otevření verze se samo uklidí a funguje.

## 1.58.1 (28.11.2026)
- **Záloha do cloudu:** návod v okně přesněji popisuje název bucketu v Backblaze (jen písmena, číslice a pomlčky, bez mezer, jedinečný v celém Backblaze, např. holbox-zaloha-novak-2026), Object Lock vypnutý a nastavení Lifecycle. Mezery v názvu bucketu se při psaní samy změní na pomlčky. V okně je celý postup krok za krokem – co v Backblaze vyplnit a zaškrtnout u bucketu i u klíče (Private, Object Lock vypnutý, Lifecycle „jen poslední verze“, klíč jen k bucketu s Read and Write).

## 1.58.0 (28.11.2026)
- **Záloha do cloudu (Backblaze B2):** nová dlaždice **Cloud** na stránce Zálohování. Data se šifrují už v Holboxu (Backblaze ani nikdo jiný je bez hesla nepřečte), první záloha nahraje všechno, každá další jen změny – a každá verze je přitom úplná. Ponechává denní verze (výchozí 30 dní) a měsíční (12 měsíců), volitelně limit rychlosti nahrávání.
- **Kolik to stojí:** karta zálohy ukazuje, kolik záloha v B2 zabírá (včetně skrytých starých verzí, které B2 účtuje), odhad ceny za měsíc (prvních 10 GB zdarma, cena za TB jde upravit), graf vývoje a volitelné upozornění při překročení měsíční částky. Holbox sám nastaví bucket na nejlevnější variantu (smazané soubory se neúčtují) – když to klíč nedovolí, ukáže návod. Staré verze promazává tak, aby v cloudu zůstalo nejvýš 2 % nevyužitého místa.
- **Obnova z cloudu:** Procházet a obnovit… – vybereš verzi, procházíš složky, soubor nebo složku vrátíš na původní místo (nic se nepřepíše) nebo stáhneš do počítače (složku jako ZIP).
- **Záchranný list:** po založení zálohy si stáhneš list s heslem k šifrování a klíči. S ním obnovíš zálohu i na novém NASu po požáru nebo krádeži – „Navázat na existující zálohu“ Holbox v bucketu sám najde.

## 1.57.2 (28.11.2026)
- **Zvětšení poolu výměnou disků:** nabízí velikosti disků, které se opravdu prodávají (SSD i HDD, od 240 GB), a předvybere zhruba dvojnásobek současného disku (např. 480 GB → 960 GB, 256 GB → 500 GB). Nahoře rychlé srovnání přibližně 2×, 4× a 8× větších disků i s výsledným místem – kliknutím se vybere. Doplněna poznámka, že jde jen o odhad a vyměnit jde za jakýkoli stejně velký nebo větší disk.

## 1.57.1 (28.11.2026)
- **Využití místa:** tlačítka **Prozkoumat** jsou ve vlastním sloupci uprostřed řádku, pěkně pod sebou – nezávisle na délce názvu složky.

## 1.57.0 (28.11.2026)
- **Co zabírá místo:** na stránce Využití místa je u každé složky tlačítko **Prozkoumat**. Holbox na pozadí projde všechny soubory ve složce a ukáže, které podsložky zabírají nejvíc místa (s pruhy a počtem souborů), dá se v nich proklikat hlouběji a vidět jsou i největší soubory ve složce i v celé složce. Výsledek zůstane uložený a jde kdykoli prohledat znovu.
- **Zvětšení poolu výměnou disků:** v menu ⋯ u poolu je **Zvětšit výměnou disků…**. Po výběru velikosti nových disků spočítá, kolik místa pool získá, které disky a v jakém pořadí vyměnit (u každého tlačítko Vyměnit…) a jak postupovat. Když už mají disky po výměně nevyužité místo, Holbox to ukáže u poolu a jedním tlačítkem ho využije.
- **Oprava – pool se po výměně disků za větší nezvětšil sám:** když byl při výměně vypnutý autoexpand (např. u importovaného poolu), Holbox po dopočítání dat pool nezvětšil – příkaz dostal cestu k oddílu místo k celému disku a navíc běžel dřív, než se starý disk odpojil. Teď použije celý disk a zkusí to i za 30 s.

## 1.56.7 (27.11.2026)
- **Najdi disk:** v okně zdraví disku (klik na šuplík) je tlačítko **Najdi disk**. Disk se minutu čte po vteřinách, takže jeho kontrolka ve skříni pravidelně bliká (1 s svítí, 1 s ne) a poznáš, který fyzický disk to je – třeba před výměnou. Data se nemění, blikání jde i zastavit.

## 1.56.6 (27.11.2026)
- **Zámek pozic disků:** na stránce Úložiště je u karty Disky v NASu zámek – červený **Zamčeno** / zelený **Odemčeno**. Zamčené disky nejde omylem přetáhnout na jinou pozici ani změnit popis jejich pozice ve skříni (šipky ◀ ▶ i tužka zmizí). Výměna vadného disku do stejné šachty funguje i se zámkem. Zámek se ukládá i do zálohy nastavení.

## 1.56.5 (26.11.2026)
- **Upozornění po kontrole dat:** opravena čeština ve zprávě o vynulování starých chyb disků („stará počítadla“). Vynulování chyb po chvilkovém odpojení disku a samooprava poškozených dat znovu ověřeny na zkušebním NASu (odpojení a návrat disku, poškozená data, ruční kontrola).

## 1.56.4 (25.11.2026)
- **Staré chyby disků zmizí po čisté kontrole dat:** když se USB disk na chvíli odpojí (uvolněný kabel), ZFS si zapamatuje chyby čtení/zápisu a pool svítil varováním, dokud uživatel neklikl na Vymazat chyby. Teď když ruční nebo automatická kontrola dat proběhne bez chyb a nic nemusela opravovat, Holbox počítadla chyb sám vynuluje a v upozornění řekne, u kterých disků. Vrátí-li se chyby na stejném disku do měsíce, varuje hned.

## 1.56.3 (23.11.2026)
- **SSD v USB rámečku nepatří mezi pevné disky:** některé USB rámečky hlásí, že SSD „spí“, a Holbox ho pak ukázal v kartě Uspávání pevných disků jako mechanický disk. Teď se řídí i údajem jádra, že se disk netočí.
- **Typ disku na štítku v mřížce šuplíku** (SSD / HDD / NVMe) – na stránce Úložiště i v Přehledu.
- **Karta TRIM:** počet disků, na kterých úplný TRIM ještě neproběhl, se ukazoval špatně (vždy nula) – opraveno.

## 1.56.2 (23.11.2026)
Opravy po důkladném testu pohledem uživatele (složka, uživatel, síť, koš, snapshoty, obnova, zálohy, kvóty, hlídač ransomwaru).
- **Smazání sdílené složky:** dřív skončilo hláškou „dataset je sdílený – nejdřív zruš sdílení“ a uživatel musel jinam. Teď okno rovnou řekne, které sdílení se zruší, a smaže obojí. Okno ukazuje srozumitelný název (Pool 1 / Rodina) místo technického.
- **Typ disku i v šuplících:** u velikosti disku je SSD / HDD / NVMe.
- **Karta TRIM:** když úplný TRIM ještě neproběhl na všech discích poolu (např. po zapnutí TRIMu přes USB adaptér), řekne u kolika. Na telefonu se řádek poolu nevešel na šířku – opraveno.
- **Čísla česky:** „2 položky“, „1 soubor“, „3 disky“ místo „2 položek“, „1 souborů“ v Koši, na Úložišti, při obnově ze zálohy a v hlídači ransomwaru; anglicky „1 item“.

## 1.56.1 (23.11.2026)
- **TRIM přes ověřený USB adaptér hned v poolu:** ZFS zjišťuje podporu TRIMu jen při otevření disku, takže disky v poolu po úspěšné zkoušce adaptéru dál ukazovaly „TRIM nepodporován“. Holbox teď pool v takovém případě za chodu znovu otevře. Po startu NASu se TRIM ověřeným adaptérům zapíná už při zapojení disku, ještě než se pooly připojí.

## 1.56.0 (23.11.2026)
- **TRIM pro SSD:** na stránce Úložiště je nová karta TRIM pro SSD. Holbox u poolů se SSD zapne průběžný TRIM a jednou za měsíc spustí úplný TRIM (zmeškaný doběhne po zapnutí NASu). SSD tak dlouhodobě neztrácí rychlost zápisu a méně se opotřebovává. Pooly jen z mechanických disků se nemění. TRIM jde vypnout a úplný TRIM spustit i ručně tlačítkem.
- **Typ disku HDD / SSD / NVMe:** v seznamu disků je nový sloupec Typ. Typ se zjišťuje ze SMART (otáčky), ne z údaje jádra, který USB rámečky u SSD často hlásí špatně. Správný typ používá i průvodce vytvořením poolu.
- **TRIM přes USB adaptér:** mnoho USB adaptérů TRIM v základním nastavení nepropustí. Karta je ukáže a na prázdném SSD disku v adaptéru umí bezpečně vyzkoušet, jestli ho adaptér překládá správně (zapíše a smaže 3 MiB a zkontroluje, že okolní data zůstala). Když zkouška projde, TRIM se zapne všem diskům v adaptérech stejného typu, i těm v poolech.

## 1.55.8 (23.11.2026)
- **SMART – ověření nečitelných sektorů spolehlivěji:** kontrola po hodině se mohla trefit přesně do dalšího krátkého „bliknutí“ SSD (0 → 1 → 0 → 1) a poslat zbytečné upozornění. Ověření teď proběhne zhruba po 70 minutách, počet přečte několikrát po minutě a nic nehlásí, když disk mezitím sám ohlásil, že sektor zmizel. Skutečně trvalé nečitelné sektory se hlásí dál.

## 1.55.7 (22.11.2026)
- **Disky – nečitelné sektory nejdřív žlutě:** když se na disku objeví nečitelný sektor, stránka Disky a Přehled ukážou první hodinu jen **POZOR** („ověřuje se“), a teprve když sektor vydrží, **CHYBA**. Odpovídá to upozornění z 1.55.5 – krátkodobé plané poplachy, které některá SSD občas mají, už disk nebarví načerveno.

## 1.55.6 (22.11.2026)
- **Velikosti v GB a TB po 1000** – disky, pooly, složky, kvóty, zálohy, iSCSI disky i upozornění počítají jako výrobci disků a Proxmox (1 GB = 1 000 000 000 bajtů). Disk prodávaný jako 480 GB tak ukazuje 480 GB místo 447 GB. Paměť RAM se dál počítá po 1024 (jak je zvykem u pamětí). Nové iSCSI disky a disk pro Home Assistant mají zadanou velikost v těchto GB; stávající disky se nemění.

## 1.55.5 (21.11.2026)
- **SMART – méně planých poplachů:** nečitelné (čekající) sektory se nehlásí hned, ale až když na disku vydrží i po hodině. Některá SSD mívají při údržbě na pozadí počet na chvíli 0 → 1 → 0, což dřív poslalo zbytečné upozornění. Ostatní hlášky SMART (přemapované sektory, neopravitelné sektory, neúspěšný test, teplota) chodí dál hned.

## 1.55.4 (21.11.2026)
- Stažené soubory mají název Holbox: záloha nastavení `holbox-nastaveni_<název>_<datum>.tar.gz` (dřív `archa-nas-config_…`), certifikát pro prohlížeč a záchranné kódy dvoufázového přihlášení. Starší zálohy nastavení jde obnovit dál.

# Listopad 2026 (17.–20. 11.) – obnova ze záloh, hlídač ransomwaru a průvodce Obnovit…

## 1.55.3 (20.11.2026)
- **Přehled:** dlaždice (Zálohy, Snapshoty, Hlídač ransomwaru, Koš, Aktualizace, Home Assistant, UPS, Upozornění) mají místo emoji čárové ikony v barevném čtverečku – barva ikony odpovídá stavu (v pořádku / pozor / problém).

## 1.55.2 (20.11.2026)
- **Drobnosti ve vzhledu:**
  - **Obnovit…:** místo barevných emoji jednotné čárové ikony jako ve zbytku správy (dlaždice i výsledky hledání).
  - **Přehled na telefonu:** grafy výkonu (CPU, paměť, síť, disky) jsou sbalené pod tlačítkem „Výkon“ a rozbalí se klepnutím – Přehled je kratší, volba se pamatuje. Na počítači beze změny.
  - **Prázdné stavy** (zatím žádný pool, záloha, sdílení, skupina, snapshot, upozornění, zpráva, iSCSI disk, prázdný koš) mají malou ilustraci místo holého textu.

## 1.55.1 (20.11.2026)
- **Další kontrola celého rozhraní** (všechny stránky a okna česky i anglicky, na počítači i na telefonu) a funkční testy úložiště, záloh, hlídače ransomwaru a návratu verze:
  - Aktualizace v angličtině: „Last checked“ místo zavádějícího „Last scrub“ u poslední kontroly aktualizací.
  - Sdílené složky: tlačítko „Zrušit sdílení“ (anglicky „Stop sharing“ místo matoucího „Cancel“).
  - Zálohování na telefonu: zdroj a cíl úlohy pod sebou se šipkou dolů.
  - Několik nových anglických textů z 1.55.0 se zobrazovalo česky; štítek zálohovacího disku v angličtině „plugged in / unplugged“ (dřív matoucí „connected“).

## 1.55.0 (20.11.2026)
- **Kontrola celého Holboxu – bezpečnost a spolehlivost:**
  - **Zálohy na USB disk:** pomocník s právy správce systému znovu ověří cíl každé zálohy, než disk připojí nebo z něj obnovuje – cíl nikdy nesmí být systémový disk.
  - **Záloha a obnova nastavení** jsou nově jen po zadání hesla správce (soubor obsahuje otisky hesel a klíče NASu).
  - **Odhlášení** zneplatní přihlášení i v případě, že by si někdo zkopíroval cookie prohlížeče.
  - **Hlídač ransomwaru** zakládá návnady bezpečněji (práva se nastavují přímo na vytvořeném souboru).
  - Správa už nemůže zamrznout při přihlášení záchranným kódem ve stejnou chvíli, kdy odchází upozornění.
  - Úpravy sdílení, uživatelů a skupin z více oken najednou se už navzájem nepřepíšou.
- **Upozornění na Telegram a e-mailem v angličtině:** s anglickým rozhraním chodí zprávy i e-maily anglicky.
- **Návrat verze a restart:**
  - Návrat verze po nepovedené aktualizaci má vždy uložený balíček předchozí verze.
  - Restart v okně údržby ani tlačítko Restart nepřeruší probíhající obnovu disku ze zálohy ani obnovu po poplachu. Přerušená obnova disku (např. výpadek proudu) po startu vrátí původní disk.
  - Stavy systému se při problému s bootovacím poolem nesmažou.
- **Rozhraní:**
  - Přihlašovací obrazovka se sama neresetuje (kód 2FA nezmizí uprostřed psaní).
  - Zavření okna Procházet a obnovit klávesou Esc nebo klikem vedle odpojí disk se zálohou stejně jako tlačítko Zavřít; po hledání v Obnovit… se připojený disk zase odpojí.
  - Nové sdílení s novou složkou jde po chybě uložit znovu a průvodce nezakládá uživatele dvakrát.
  - Na telefonu se tlačítka v oknech zalamují.
  - Okno SMART bez údajů už nehlásí „v pořádku“.
  - Doplněné anglické překlady.
- **Drobnosti:**
  - Obnova nastavení zvládne zálohu bez hesel pro sdílení a přeskočí poškozené zálohovací úlohy.
  - Nový uživatel se při chybě nezaloží napůl.
  - Dvě místní zálohy do stejného cíle už nejdou nastavit.
  - Neplatné údaje ve formuláři vrátí srozumitelnou chybu.

## 1.54.8 (19.11.2026)
- **Co je nového – celá historie:** stránka Aktualizace ukazuje celý seznam změn až po první verzi z 28. 10. 2026 (dřív jen jeho začátek).

## 1.54.7 (19.11.2026)
- **Aktualizace – nové rozložení:** nahoře vedle sebe Holbox NAS, Systém Debian a Jádro a ZFS, pod nimi Údržba a návrat a dole vedle sebe konzolové okno s průběhem aktualizace a Co je nového – vše důležité je vidět bez dlouhého rolování.

## 1.54.6 (19.11.2026)
- **Aktualizace – přehlednější stránka:** Údržba a návrat (automatický restart, návrat verze, návrat celého systému) jsou hned pod hlavními kartami, „Co je nového“ je vedle karty Jádro a ZFS a průběh poslední aktualizace se rozbalí jen tehdy, když aktualizace běží.
- **Co je nového:** při anglickém jazyce se ukazuje anglicky; historie změn je rozdělená do kapitol podle období, texty jsou učesané a vnořené body se zobrazují správně.

## 1.54.5 (19.11.2026)
- **Sdílené složky – kdo má přístup:** místo textu ikony – hlavní účet NASu červená postava, ostatní uživatelé modrá postava, skupiny fialová ikona skupiny a počítače s přístupem přes NFS ikona počítače s adresou.

## 1.54.4 (19.11.2026)
- **Sdílené složky – NFS:** u sdílení přes NFS se ve sloupci Přístup místo zavádějícího „všichni uživatelé“ ukazuje, které počítače smějí přistupovat (např. „počítač s adresou …“, „počítače v síti …“). NFS uživatele nerozlišuje, přístup povoluje podle adresy.

## 1.54.3 (19.11.2026)
- **Druhý test pohledem nového uživatele – úpravy:**
  - **Průvodce poolem** už nepředvybírá USB disk ani disk výrazně menší než ostatní (dřív se malý USB disk dostal do poolu a z velkých disků se pak využila jen jeho velikost). Napíše, že se hodí spíš na zálohy; zaškrtnout ho jde ručně.
  - **Nové sdílení umí rovnou založit novou složku** („➕ Nová složka v …“, i s automatickými snapshoty) – dřív nabízelo jen existující, ještě nesdílené složky.
  - **Stránka Složky** místo odborných sloupců (komprese, úspora, cesta) ukazuje, pod jakým názvem je složka sdílená a jestli má automatické snapshoty.
  - **Tovární nastavení** smaže i souhrn koše (Přehled po resetu ukazoval staré soubory v koši).
- **Hlídač ransomwaru:** nový nadpis v nápovědě „Z čeho nemusíš mít strach“.

## 1.54.2 (19.11.2026)
- **Hlídač ransomwaru:** v Předchozích poplaších se ukazuje 5 posledních, ostatní po kliknutí na „Zobrazit všechny“.

## 1.54.1 (19.11.2026)
- **Hlídač ransomwaru:** v Předchozích poplaších se ukazuje 10 posledních, ostatní po kliknutí na „Zobrazit všechny“.

## 1.54.0 (19.11.2026)
- **Obnovit… (nové, Ochrana dat):** jeden průvodce pro všechny obnovy – „Co chceš vrátit?“: smazaný nebo přepsaný soubor, celou složku do stavu z určitého dne, disk Home Assistanta nebo iSCSI disk, nastavení NASu, systém nebo verzi Holboxu.
- **Najít soubor:** napíšeš část názvu a Holbox soubor najde v koši, ve snapshotech i v zálohách na USB disku. Ukáže jen odlišné verze (smazané soubory nahoře) a vrátí je tlačítkem Obnovit – nic se nepřepíše. Na stránce Snapshoty hledá jen ve snapshotech. Zálohu na odpojeném disku nabídne k připojení.
- **Úspornější hlídač ransomwaru:** u složek bez Protokolu změn se do deníku zapisují jen zápisy, přejmenování a mazání. Prohlížení a přehrávání už deník nezaplňuje, takže Protokol změn ostatních složek si drží delší historii.

## 1.53.2 (19.11.2026)
- **Upozornění po kontrole dat:** když se pool hned po kontrole dat odpojil (třeba USB disk se zálohou), přišlo mylné „kontrola dat dokončena – nalezeny chyby“. Když výsledek není k dispozici, napíše se teď jen „kontrola dat dokončena“.

## 1.53.1 (19.11.2026)
- **Hlídač ransomwaru – opravy po revizi:** útočník se zablokuje hned na začátku zásahu (snapshoty až potom) a selhání jednoho kroku nezastaví ostatní. Obnovené soubory a složky mají správného vlastníka a práva (dřív mohly patřit správci systému a nešlo do nich zapisovat). Složka přejmenovaná útokem se vrátí celá. Obnovu nejde omylem spustit podruhé a přerušená obnova (restart) nebrání odblokování. Zkušební poplach už nevypíná hlídání, pomalý útok se počítá od skutečného začátku, ze složek vyjmutých z hlídání zmizí návnady a obnova nezapisuje do zamčené složky.
- **Drobnosti:** prohlížeč souborů neukazuje návnady hlídače; tovární nastavení smaže i stav hlídače (blokace); odblokování nepovolí uživatele, kterého správce zakázal už dřív; stránka hlídače se při poplachu zbytečně nepřekresluje.

## 1.53.0 (19.11.2026)
- **Hlídač ransomwaru (nové, Ochrana dat):** hlídá sdílené složky a ransomware pozná podle skrytých návnad (poplach do 1–2 sekund), vzkazů s výkupným, typických koncovek (.locked, .encrypted…) a laviny přepsaných souborů. Při poplachu udělá snapshot všech složek, zablokuje napadený počítač i uživatele, podrží poslední snapshot před útokem a pošle upozornění (zvoneček, Telegram, e-mail, červený pruh na všech stránkách). Ukáže zasažené složky a soubory a jedním tlačítkem je vrátí ze snapshotu před útokem. Běžné kopírování, přesuny ani úklid poplach nespustí. Citlivost, výjimky, zkušební poplach a prohledání složek najdeš na stránce Hlídač ransomwaru, stav i na Přehledu.

## 1.52.21 (19.11.2026)
- **Klidnější Přehled:** karta se složkami se ukáže jen při problému se zálohou (záloha selhala, dlouho neproběhla nebo složka nespadá pod žádnou nastavenou zálohu). Když je vše v pořádku nebo zálohy nejsou nastavené, stačí dlaždice Zálohy a jedna věta nahoře.

## 1.52.20 (19.11.2026)
- **Nová složka rovnou sdílená a chráněná:** při vytváření složky jsou zaškrtnuté volby **Sdílet v síti** a **Automatické snapshoty** – složku hned uvidíš ve Windows a smazané soubory půjde vrátit. Komprese je schovaná v Pokročilých.
- **Přístup do složek přímo u uživatele:** v Uživatelé → Upravit u každé sdílené složky vybereš bez přístupu / jen čtení / čtení i zápis. Přepnutí sdílení na „Jen vybraní“ ponechá dosavadním uživatelům přístup (dřív ho naráz ztratili všichni).
- **Záloha na USB disk bez odbíhání:** nový USB disk připravíš přímo v okně zálohy tlačítkem **Připravit pro zálohy…**; po záloze se disk sám odpojí (i ten čerstvě připravený). Záložní disky se nenabízejí jako zdroj a v Ochraně dat se neukazují.
- **Méně matoucích hlášek:** zmizelo varování o účtu „nas“ bez hesla, když existují jiní uživatelé; Přehled upozorní, když data nemají žádnou zálohu; prázdný Koš poradí Snapshoty.
- **Drobnosti:** stránka se při přechodu posune nahoru, nové sdílení nabídne ještě nesdílenou složku a pojmenuje se podle ní, průvodce má jasnější tlačítka a v Automatických snapshotech se neukazuje kořen poolu s podsložkami.

## 1.52.19 (19.11.2026)
- **Přehled – Ochrana dat:** pro každou složku jeden řádek – kdy proběhl poslední snapshot a kdy poslední záloha mimo tento disk. Složky bez zálohy nebo se selhanou či dlouho neproběhlou zálohou jsou nahoře a mají tlačítko rovnou na nápravu.
- **Obnova ze zálohy na USB disk:** u zálohy na disk se ZFS je nové tlačítko **Procházet a obnovit…** – vybereš složku a verzi a soubor nebo složku tlačítkem **Obnovit** vrátíš rovnou na původní místo (nic se nepřepíše, při shodě názvu vznikne „… (obnoveno ze zálohy …)“), případně si ji stáhneš. Odpojitelný disk se sám připojí a po zavření okna zase odpojí.
- **Jednotné názvy obnovy:** všude „Procházet a obnovit…“, u snapshotu „Vrátit celou složku…“, v Nastavení „Obnovit nastavení ze zálohy…“.

## 1.52.18 (19.11.2026)
- **Obnova disku ze zálohy:** disk Home Assistanta (Aplikace → Snapshoty disku) i iSCSI disk teď jde vrátit ze zálohy na USB disku nebo jiném poolu tlačítkem **Obnovit ze zálohy…**. Vybereš verzi, NAS virtuální stroj vypne, současný disk nesmaže, ale odloží (smažeš ho, až obnovu ověříš), nakopíruje zálohu zpět a stroj znovu spustí. Nabídne i starší verze odložené po návratu ke snapshotu.
- **Zálohy od jiného Holboxu:** odložené starší verze („…před návratem“) jdou smazat v okně Procházet a obnovit.
- **Návod „Když se něco pokazí“:** na holbox.cz (vadný disk, systémový disk, celý počítač, smazané soubory, aktualizace, šifrované složky), odkaz na něj je v Nastavení → Záloha nastavení.
- **Otevřená stránka po aktualizaci:** obnoví se hned, jak se na kartu vrátíš (dřív až za 20 s).

## 1.52.17 (18.11.2026)
- **Snapshoty:** snapshot, na který navazuje záloha („zaloha-…“), už nejde omylem smazat – smaže ho zálohování samo. Dřív by se další záloha musela poslat celá znovu.
- **Složky:** složku, kterou zálohuje některá úloha, nejde smazat, dokud se úloha nesmaže nebo nezmění – jinak by záloha každou noc hlásila chybu.
- **Uživatelé:** smazání uživatele skončilo chybou, když některá sdílená složka měla oprávnění nastavená jen přes skupiny. Heslo uživatele nesmí obsahovat konec řádku (sdílení by ho uložilo jinak).
- **Plánované vypnutí:** počká i na zálohu, kterou NAS právě přijímá z jiného Holboxu.

## 1.52.16 (18.11.2026)
- **Oznámení od autora:** důležité zprávy od autora Holboxu (třeba „tuhle aktualizaci zatím neinstaluj“) se ukážou jako pruhy pod horní lištou – česky nebo anglicky podle jazyka správy, s datem – a kopie přijde do zvonečku. Když jich mezitím přišlo víc, ukážou se všechny pod sebou. Každé schová tlačítko **Rozumím** (při více oznámeních i **Rozumím všem**), a to na tomto NASu ve všech prohlížečích. Oznámení, které autor stáhne, zmizí i ze zvonečku. NAS si oznámení stahuje ze stejného serveru jako aktualizace a zobrazí ho jen s platným podpisem – žádná data navíc se neposílají.

## 1.52.15 (18.11.2026)
- **Secure Boot – modrá obrazovka MOK už nezmizí:** obrazovka pro potvrzení klíče modulu ZFS čekala na stisk klávesy jen 10 sekund; kdo zrovna nebyl u počítače, propásl ji a NAS naběhl bez ZFS. Teď čeká, dokud klávesu nestiskneš (platí pro první start po instalaci i pro přípravu klíče z Přehledu).

## 1.52.14 (18.11.2026)
- **Poškozený blok na disku se nejdřív sám ověří:** když disk vrátí data, která neodpovídají kontrolnímu součtu, ZFS je opraví z ostatních disků a Holbox místo varování sám spustí kontrolu dat (a pokud chybu opravila teprve ona, ještě jednu ověřovací). Když je ověření čisté, sám vynuluje počítadla chyb a dá vědět „opraveno a ověřeno“. Varuje až tehdy, když se chyba na stejném disku do měsíce zopakuje nebo ověření čisté není. Chyby čtení či zápisu, nedostupný disk a neopravitelná data hlásí dál hned.
- **Konec kontroly dat:** když kontrola něco opravila, oznámení to napíše („opraveno 4K, data v pořádku“) místo „bez chyb“.

## 1.52.13 (18.11.2026)
- **Import poolu se stejným názvem:** pool z jiného Holboxu (oba s výchozím názvem POOL1) importovaný pod novým názvem se připojil přímo přes stávající pool – zakryl jeho data a sdílené složky by zapisovaly do cizího poolu. Teď dostane složku podle nového názvu; kdyby se některá jeho podsložka připojila přes jiný pool, import se zruší s vysvětlením.
- **Návrat po první aktualizaci:** po instalaci z ISO nebyla původní verze uložená pro případný návrat – kdyby první aktualizace nenaběhla, NAS by se neměl kam vrátit. Instalace z příštího ISO ji uloží rovnou a kontrola po aktualizaci si ji jinak stáhne z aktualizačního serveru.
- **Zálohy disků virtuálních strojů:** záloha na jiný pool, USB disk nebo jiný Holbox teď obsahuje i disky virtuálních strojů (Home Assistant) a iSCSI disky. Na cíli se uloží jen jako data. Na disk NTFS a přes rsync to nejde (zálohují se po souborech) – záznam zálohy to uvede. Spárovaný Holbox musí mít také tuto verzi.
- **Záloha po „Vrátit ke snapshotu“:** návrat složky nebo disku Home Assistanta ke staršímu snapshotu smazal i snapshot, na který navazovala záloha, a každá další záloha pak končila chybou „nemá společnou zálohu“. Teď záloha sama začne znovu a předchozí verze na cíli nesmaže – odloží je vedle jako „…-pred-navratem-…“ (mohou obsahovat i to, co návrat zahodil) a pošle upozornění.
- **Záloha celého poolu a zálohy od jiného Holboxu:** místní záloha celého poolu už nedělá snapshoty ve složkách, kam ukládá zálohy jiný Holbox. Dřív se v okně Procházet u přijatých záloh objevovaly verze navíc a při každém příjmu se zbytečně mazaly.
- **Obnova ze snapshotu:** potřetí a další obnova stejného souboru nebo složky už neskončí chybou – kopie dostane další číslo, např. „… (obnoveno … 2)“.

## 1.52.12 (18.11.2026)
- **Prohlížeč souborů:** složka nebo soubor s omezenými právy (třeba zkopírované z jiného počítače) už neukáže chybu 500 – správa napíše, že k nim nemá přístup. Platí i pro náhled, stažení, snapshoty a procházení přijatých záloh.
- **Zálohy na jiný Holbox:** stejnou složku nejde na stejný Holbox zálohovat dvakrát, ani pod jiným názvem cílové složky (dřív to hlídalo jen okno zálohy).

## 1.52.11 (17.11.2026)
- **Angličtina:** doplněné a opravené anglické texty u záloh na jiný Holbox (chybové hlášky párování a dvojí zálohy, mazání disků nalezeného poolu).

## 1.52.10 (17.11.2026)
- **Upozornění na úspěšnou zálohu:** když je u zálohy zaškrtnuté „Upozornit i na úspěšnou zálohu“, zpráva teď přijde i do Telegramu a e-mailem. Dřív se poslala jen tehdy, když byl kanál nastavený na všechna upozornění – při výchozím nastavení (jen chyby) byla vidět jen ve zvonečku.
- **Spárování stejného Holboxu přes jinou adresu:** nové spárování (třeba místo Tailscale přes domácí síť) jen přepne cestu a stávající zálohy pokračují do stejné složky. Dřív vzniklo druhé spárování a nová záloha skončila chybou „cíl už existuje“. Na stejný Holbox už nejde zálohovat stejnou složku dvakrát – ani ve dvou úlohách, ani jako celý pool a zároveň zvlášť jeho složku (data by na cíli byla dvakrát). Okno zálohy to ukáže hned při výběru a takové složky v seznamu označí.
- **Využití místa:** drobné servisní složky (kolem 100 kB – třeba složky pro zálohy od jiného Holboxu) a prázdné složky se v přehledu nevypisují, započítají se do „metadata ZFS“. Zálohy od jiných Holboxů mají vlastní skupinu (fialově) se srozumitelným názvem, např. „Holbox …: POOL1 / Fotky“, a štítek, zda přicházejí přes LAN, nebo přes Tailscale.

## 1.52.9 (17.11.2026)
- **Spárované Holboxy – nová grafika:** u každého Holboxu je popisek „tento NAS“, „posílá zálohy“ nebo „přijímá zálohy“. Během zálohy běží po čáře mezi nimi datové balíčky a oba Holboxy se rozsvítí – nově i na Holboxu, který zálohu přijímá (ukáže „přijímá se…“).

## 1.52.8 (17.11.2026)
- **Párování přes Tailscale:** okno Posílat zálohy na jiný Holbox nabízí jen ostatní Holboxy v Tailscale – ne Holbox, ze kterého se posílá, ani telefony a jiná zařízení. Holbox, který právě čeká na spárování (je na něm zvoleno „přijímat“), je první a rovnou vybraný.

## 1.52.7 (17.11.2026)
- **Kudy jdou zálohy na jiný Holbox:** na čáře mezi spárovanými Holboxy je vidět, zda zálohy jdou přes Tailscale, nebo přes domácí síť (LAN). Na přijímajícím Holboxu se to ukáže po první záloze s touto verzí.

## 1.52.6 (17.11.2026)
- **Procházení záloh od jiného Holboxu:** složka, která je na zálohovaném Holboxu samostatnou složkou (třeba Fotky v poolu), se při procházení ukazovala prázdná. Kliknutím se teď rovnou otevře její záloha ze stejného dne.

## 1.52.5 (17.11.2026)
- **Přehlednější zálohování:** nahoře na stránce Zálohování jsou tři dlaždice podle cíle: USB disk, disk pro Windows, nebo jiný Holbox. Záloha na jiný Holbox má vlastního průvodce: na každém z obou Holboxů zvolíš, zda zálohy posílá, nebo přijímá, spojíš je kódem (přes domácí síť nebo Tailscale) a hned vybereš, co a kdy zálohovat – první záloha se rovnou spustí. Adresu, uživatele ani cílovou složku už není třeba vyplňovat. Záloha na jiný server přes SSH nebo rsync je v části Pokročilé.
- **Procházet a obnovit zálohy od jiného Holboxu:** na Holboxu, který zálohy přijímá, má každý spárovaný Holbox tlačítko Procházet a obnovit. Vybereš složku a verzi (datum), projdeš soubory a stáhneš jednotlivé soubory nebo celou složku jako ZIP. Záloha se otevře jen pro čtení. Dřív přijaté zálohy procházet vůbec nešlo.
- **Nalezený pool k importu:** disky starého poolu (z dřívějška nebo z jiného NASu) jsou v Úložišti pohromadě ve vlastním rámečku s tlačítky Importovat… a Vymazat disky…, místo aby byly pomíchané mezi volnými disky.

## 1.52.4 (17.11.2026)
- **Vytažený nebo vadný disk je vidět:** v Úložišti a discích zůstane na jeho místě červený šuplík „CHYBÍ“ (s pozicí a sériovým číslem) a v rámečku poolu upozornění, který disk chybí. Dřív vytažený disk ze stránky prostě zmizel.
- **Vyměnit… přímo v šuplíku:** u chybějícího nebo vadného disku je tlačítko Vyměnit… rovnou v šuplíku a výměnu jde spustit i z okna disku (klik na šuplík → Vyměnit disk…). Dřív bylo jen v Podrobnostech poolu.

## 1.52.3 (17.11.2026)
- **Výměna disků za větší:** když postupně vyměníš všechny disky poolu (RAIDZ nebo zrcadla) za větší, pool se po výměně posledního sám zvětší. Dřív zůstal na původní velikosti. Platí i pro stávající pooly.

# Listopad 2026 (8.–16. 11.) – Time Machine, šifrované složky, vzdálený přístup a záloha na jiný Holbox

## 1.52.1 (16.11.2026)
- **Spolehlivější výběr jádra při startu:** položky v nabídce GRUB mají nově stálé označení podle disku (výrobce a sériové číslo). Dřív obsahovaly název zařízení, který se po přepojení disků může změnit – NAS pak mohl místo ověřeného jádra spustit nejnovější.
- **Záloha nastavení:** obsahuje i časové pásmo; při obnově ho jde vybrat mezi obnovovanými částmi.

## 1.52.0 (15.11.2026)
- **Časové pásmo:** průvodce prvním spuštěním nabídne časové pásmo podle prohlížeče (na výběr jsou všechna pásma světa) a v **Nastavení → Systém** jde kdykoli změnit. Dřív měla každá instalace české pásmo – přitom se podle něj řídí snapshoty, plán zapnutí a vypnutí i noční údržba. Karta ukazuje i čas NASu a zda je synchronizovaný.

## 1.51.1 (15.11.2026)
- **Logo:** plotny v nápisu H◉LB◉X se točí i tehdy, když má počítač vypnuté animace (jen pomaleji a kontrolka nebliká).

## 1.51.0 (15.11.2026)
- **Nový aktualizační server a web:** NAS se při této aktualizaci sám přepne na nový aktualizační server. Web projektu je nově na holbox.cz.
- **Secure Boot:** heslo pro zápis klíče (MOK) je nově **holbox**. Když žádost o klíč připravila starší verze, okno ukáže heslo, které platí pro ni.
- **Příkazy v konzoli:** `holbox-nas-rollback`, `holbox-nas-2fa-off`, `holbox-nas-factory-reset` (dosavadní názvy fungují dál).
- **Záloha na disk pro Windows (NTFS):** složka na disku se jmenuje **Holbox-zaloha**; stávající složka se při další záloze přejmenuje sama.
- **Drobnosti:** stahované soubory (záchranný list, historie, log) mají v názvu holbox-nas, průvodce prvním spuštěním nabízí název serveru holbox a v okně ⓘ je QR kód pro podporu.

## 1.50.0 (15.11.2026)
- **Tři vzhledy:** tlačítko v horní liště přepíná **tmavý** (výchozí, modrý) → **tyrkysový** (tmavý s tyrkysovými barvami a logem) → **světlý**. Grafy v Přehledu se barvou přizpůsobí vzhledu.

## 1.49.16 (15.11.2026)
- **UPS – žádné zbytečné poplachy:** „Ztraceno spojení s UPS“ přijde až tehdy, když se spojení nepodaří obnovit 5 minut. Krátký výpadek – např. restart serveru UPS po aktualizaci (Proxmox, Synology) nebo přepojení kabelu – proběhne potichu. „Spojení s UPS obnoveno“ se ozve jen po předchozím varování.

## 1.49.15 (14.11.2026)
- **Grafy v Přehledu:** vyšší a hladší grafy s výplní, časová osa (posledních 5 minut), barevná legenda s hodnotami u sítě a disků a **hodnota při najetí myší** (čas a údaje). **RAM** teď ukazuje, kolik paměti skutečně používají programy, a zvlášť (světleji) mezipaměť ZFS, kterou systém uvolní sám – dřív číslo „82 %“ zbytečně strašilo.

## 1.49.14 (14.11.2026)
- **Náhledy videí – průběh instalace:** okno 🎬 Náhledy videí při zapínání a vypínání ukazuje kroky (Příprava → Stahování → Instalace → Hotovo), průběh v procentech a počet stažených a nainstalovaných balíčků. Okno jde zavřít, instalace pokračuje na pozadí.

## 1.49.13 (14.11.2026)
- **Fotky HEIC v Prohlížeči souborů:** fotky z iPhonu (HEIC/HEIF) mají v dlaždicích náhled a po kliknutí se ukážou ve velkém (převedené do JPEG, protože prohlížeče HEIC většinou neumějí); Stáhnout dál stáhne originál. Funguje i pro „HEIC“ z exportu Fotek Google, které jsou ve skutečnosti JPEG. Fotky na výšku se otočí správně.
- **Náhledy videí na přání:** tlačítko **🎬 Náhledy videí** v Prohlížeči souborů doinstaluje program pro náhledy (asi 175 MB) a u videí se pak v dlaždicích ukáže snímek z videa. Jde kdykoli zase vypnout (program se odebere). Bez zapnutí se nic neinstaluje.

## 1.49.12 (14.11.2026)
- **Pozastavený pool už nezamrazí celý NAS:** když se disk odpojí (vytažený kabel, výpadek USB rozbočovače) a ZFS pool pozastaví, Holbox akce, které by na něm zamrzly (Kontrola dat, Smazat, Odpojit, Rozšířit, nové složky…), hned odmítne s návodem: zapoj disk a klikni na Vymazat chyby. Dřív každé takové kliknutí trvale obsadilo část webu, po několika kliknutích web přestal odpovídat (HTTP 504) a nešlo ani restartovat.
- **Zamrzlé příkazy:** příkazy, které zamrznou v jádře, Holbox po časovém limitu opustí a vrátí chybu – dřív na ně čekal donekonečna.
- **Vynucený restart:** okno Restart / vypnutí při pozastaveném poolu upozorní a nabídne **Vynucený restart** (okamžitý restart, potvrzení napsáním „restart“) – běžný restart by mohl při odpojování poolu zamrznout.

## 1.49.11 (14.11.2026)
- **Z jednoho disku RAIDZ – nápověda:** okno **Rozšířit…** u poolu z jednoho disku nabízí sbalený postup „Chceš RAIDZ?“. Pool z jednoho disku na RAIDZ převést nejde – postup: nový pool z nových disků, zkopírovat data, starý pool smazat a uvolněný disk přidat do RAIDZ. Stejný postup je v nápovědě stránky Úložiště a disky, česky i anglicky.
- **Varování:** při přidání chráněné skupiny disků (zrcadlo, RAIDZ) do poolu, který obsahuje nechráněný disk, Holbox upozorní, že výpadek toho disku by znamenal ztrátu celého poolu včetně nové skupiny.

## 1.49.10 (14.11.2026)
- **Hlášky ZFS česky:** doplněno přes 35 dalších hlášek ze stavu poolu a importu (např. „Některý disk byl odebrán nebo odpojen…“ u degradovaného pole, import poolu z jiného počítače, starší formát poolu, šifrování, kompatibilita) podle ZFS 2.3. V angličtině se dál ukazuje původní text ZFS.

## 1.49.9 (14.11.2026)
- **Home Assistant po přeinstalaci:** karta po nové instalaci ukazovala „Vypínám Home Assistant…“, přestože Home Assistant běžel – pamatovala si poslední kliknutí na „Vypnout“ ze staré instalace. Odinstalace i nová instalace teď tento záznam smažou a karta vypínání neukáže, pokud se Home Assistant spustil až po něm.

## 1.49.8 (14.11.2026)
- **Home Assistant – start po nové instalaci:** když se předtím stará instalace opakovaně nedokázala spustit (např. po smazání poolu), systém další spuštění na několik minut blokoval a nová instalace skončila hláškou, že se Home Assistanta nepodařilo spustit (pomohlo až ruční „Spustit“ o chvíli později). Holbox teď tuto blokaci sám zruší před spuštěním, po instalaci, při návratu ke snapshotu i při odinstalaci.

## 1.49.7 (14.11.2026)
- **Home Assistant bez disku:** když se předtím zkoušel spustit Home Assistant, jehož disk chybí, karta dál ukazovala neúspěšný start s tlačítkem „Zkusit znovu spustit“ a hlášku o chybějícím disku i „Odebrat a nainstalovat znovu“ schovala. Chybějící disk má teď přednost.

## 1.49.6 (14.11.2026)
- **Home Assistant po smazání poolu:** když zmizí disk Home Assistanta (pool byl smazán nebo odpojen), karta to ukáže („CHYBÍ DISK“) a místo nefunkčního „Spustit“ nabídne **Odebrat a nainstalovat znovu**. Pokud je pool jen odpojený, poradí ho připojit zpátky. Tlačítko „Vytvořit snapshot“ se v takovém stavu neukazuje.
- **Angličtina:** text v instalaci Home Assistanta zní „Free space … on Pool 1“ (dřív v něm zůstalo české „na“).

## 1.49.5 (14.11.2026)
- **Název nového poolu:** název, který zadáš v průvodci vytvořením poolu (např. „NAS“), se rovnou zobrazuje i v Holboxu. Dřív se ukázal automatický název „Pool 1“ a vlastní název se musel nastavit znovu tlačítkem ✎. Výchozí názvy (pool1, pool2…) se dál zobrazují jako „Pool 1“, „Pool 2“.

## 1.49.4 (14.11.2026)
- **Odpojení a smazání poolu:** když má některý počítač otevřenou sdílenou složku z poolu (třeba okno Průzkumníka nebo Dolphinu), Holbox ho před odpojením nebo smazáním poolu sám odpojí. Dřív akce skončila hláškou „něco ho používá“ a složku bylo nutné nejdřív zavřít na všech počítačích. Zároveň se uvolní snapshoty, které si Windows otevřely kvůli „Předchozím verzím“ (dřív blokovaly pool i několik minut). Běžící Home Assistant nebo iSCSI disk na poolu odpojení dál zastaví – ty je potřeba nejdřív vypnout v Aplikacích.

## 1.49.3 (13.11.2026)
- **HTTPS přes Tailscale:** adresa NASu v Tailscale se do certifikátu NASu doplní hned po připojení (dřív až při hodinové kontrole – do té doby prohlížeč varoval). Na kartě Vzdálený přístup je připomínka, že i telefon nebo počítač připojený přes Tailscale potřebuje nainstalovaný certifikát NASu.
- **Zálohy:** záloha poolu, do kterého ukládá zálohy jiný (spárovaný) Holbox, už tyto cizí zálohy neposílá dál – zálohuje se jen vlastní obsah.
- **Web:** stránka Ochrana soukromí popisuje vzdálený přístup (Tailscale) a zálohu na jiný Holbox.

## 1.49.2 (13.11.2026) – úklid kódu webu
- **Vnitřní úprava bez změny funkcí:** program webové správy v prohlížeči (dřív jeden soubor s více než 4 100 řádky) je rozdělený do 10 menších souborů podle oblastí (Přehled, Úložiště, Složky a sdílení, Uživatelé, Systém, Nastavení, Zálohy…). Vzhled ani chování se nemění – další úpravy půjdou dělat bezpečněji.
- **Po aktualizaci:** prohlížeč si všechny soubory webu stáhne znovu (bez Ctrl+F5).

## 1.49.1 (13.11.2026)
- **Jednodušší menu:** iSCSI disky, UPS, Historie akcí a Logy systému jsou ve skupině **Pokročilé** dole v menu. Ve výchozím stavu je sbalená, rozbalení se pamatuje a stránka z této skupiny (např. otevřená přes odkaz z upozornění nebo z Přehledu) ji rozbalí sama. Když UPS hlásí problém (běh na baterii, výměna baterie), svítí u Pokročilé oranžová tečka.
- **Oprava:** „Odhlásit“ v postranním menu na telefonu (od 1.46.0) neodhlásilo, jen přepnulo na Přehled.

## 1.49.0 (13.11.2026) – šifrované složky
- **Šifrované složky:** ve Složky → Nová složka stačí zaškrtnout „Šifrovat“ a zadat heslo. Data jsou na discích zašifrovaná (šifrování ZFS, AES-256) – bez hesla je nikdo nepřečte: ani při krádeži NASu, ani z vyřazeného nebo reklamovaného disku, ani ze zálohy uložené jinde.
- **Záchranný list:** po vytvoření Holbox nabídne záchranný list s heslem (soubor vznikne v prohlížeči, na NAS se neukládá). Zapomenuté heslo obnovit nejde.
- **Zamknout / Odemknout:** zamčená složka je odpojená – nejde číst ani sdílet. Po restartu NASu ji odemkneš heslem na stránce Složky (Přehled i upozornění připomenou, že čeká), nebo si zapneš **automatické odemykání po startu** (heslo se pak uloží v systému NASu – je to pohodlné, ale chrání jen při krádeži samotných datových disků).
- **Změna hesla:** bez přepisování dat.
- **Zálohy zůstávají zašifrované:** záloha šifrované složky na USB disk nebo na jiný Holbox se posílá zašifrovaná – cíl ji uloží, ale bez hesla ji nepřečte.
- **Pojistky:** sdílení zamčené složky se vypne (zápis by jinak skončil v nadřazené složce, která je navíc proti zápisu zamčená); procházení snapshotů zamčené složky nabídne její odemčení.

## 1.48.2 (13.11.2026)
- **Úložiště a disky:** nad šuplíky, které jdou přesouvat, je zase kurzor „ruka na uchopení“ (od 1.48.0 vypadaly jen jako klikací). Kliknutí dál otevře zdraví disku (SMART), přetažením se mění pořadí šuplíků.

## 1.48.1 (13.11.2026)
- **Přehled – Disky:** systémový disk je vždy až za všemi datovými disky (např. 1–35), oddělený mezerou o šířce jednoho šuplíku – dřív byl odsazený úplně doprava.

## 1.48.0 (13.11.2026) – přehlednější Úložiště a disky
- **Jeden pool = jeden rámeček:** pool se už neukazuje dvakrát (nahoře se šuplíky a dole znovu jako karta). V rámečku poolu jsou šuplíky disků, zaplnění, stav, poslední kontrola dat i tlačítka (Kontrola dat, Rozšířit…, další akce v menu ⋯ – Vymazat chyby, Odpojit pool, Smazat pool).
- **Podrobnosti:** rozložení, kapacita, poslední a automatická kontrola, chyby dat a tabulka zařízení s výměnou a odebráním disku jsou pod „Podrobnosti“. Když má pool problém (porucha disku, chyby, degradovaný stav), rámeček se zvýrazní červeně a podrobnosti se otevřou samy.
- **Šuplík disku:** kliknutím se otevře zdraví disku (SMART). Tlačítko SMART a stav se na šuplíku ukazují jen při problému – při 36 discích už to není 36 stejných zelených tlačítek.
- **Kratší stránka:** s mnoha pooly je stránka zhruba o 70 % kratší.

## 1.47.1 (12.11.2026)
- **Záloha na jiný Holbox – přehlednější karta:** dvě poloviny „Odsud jinam“ a „Odjinud sem“. U každého spárovaného Holboxu je obrázek „tento NAS → druhý Holbox“ se stavem zálohy (OK / chyba / běží – čára se rozběhne), počtem úloh a časem poslední zálohy, u přijatých záloh i velikost. Když ještě nic spárované není, karta ukáže tři kroky, jak začít; čekající párování se ukáže i s kódem.

## 1.47.0 (12.11.2026) – vzdálený přístup a záloha na jiný Holbox
- **Vzdálený přístup (Nastavení → Síť):** jedním tlačítkem se nainstaluje Tailscale a NAS se přihlásí do tvého (bezplatného) účtu Tailscale – odkazem nebo QR kódem. Správu NASu pak otevřeš odkudkoli z telefonu nebo počítače se stejným účtem. Spojení je šifrované a na routeru se nic nenastavuje ani neotevírá. Jde kdykoli vypnout nebo NAS z Tailscale odhlásit.
- **Záloha na jiný Holbox (Zálohování):** dva Holboxy se spárují jednorázovým kódem (platí 15 minut). Na přijímajícím Holboxu ukáže volba „Přijímat zálohy z jiného Holboxu“ adresu a kód, na druhém volba „Spárovat s jiným Holboxem“ rovnou nabídne zálohu. Posílají se jen změny od minula a na druhém Holboxu zůstávají starší verze.
- **Bezpečnost párování:** spárovaný Holbox smí do přijímajícího jen ukládat zálohy, a to jen do své vyhrazené složky – nic jiného číst ani měnit nemůže. Párování jde na obou stranách kdykoli zrušit; uložené zálohy zůstanou.
- **Kód:** po síti se neposílá (oba Holboxy se jím jen navzájem ověří) a po 5 chybných pokusech přestane platit.

## 1.46.0 (12.11.2026) – kompaktnější Přehled
- **Karty poolů vedle sebe:** menší kruh využití a hodnoty hned u popisků (Volno, Využito, Zabezpečení) – s více pooly je Přehled zhruba o polovinu kratší.
- **Disky při větším počtu (víc než 8):** v Přehledu malé šuplíky jen s číslem pozice, velikostí a stavem; podrobnosti v bublině po najetí myší, plný detail dál v Úložiště a disky.
- **Dlaždice Snapshoty:** místo počtu sdílených složek ukazuje, u kolika složek běží automatické snapshoty – nebo „automatické vypnuté – zapnout →“.
- **Telefon:** dlaždice Přehledu jsou po dvou vedle sebe (dřív po třech a texty se nevešly); horní lišta se vejde na displej – nápis HOLBOX NAS a verze se schovají, Odhlásit je dole v menu.

## 1.45.1 (12.11.2026)
- **Přehled:** zelené (oranžové, červené) kolečko stavu se při delším textu upozornění smáčklo do oválu – teď zůstává vždy kulaté.

## 1.45.0 (12.11.2026) – doladění vzhledu
- **Nové ikony v menu:** jednotná sada jednoduchých obrysových ikon (ve stejném stylu jako ikony v horní liště) místo směsi emoji a znaků, které na každém systému vypadaly jinak. Totéž platí pro odznaky koše, protokolu a skupin.
- **Kratší volby v dialozích:** zaškrtávací políčka (Time Machine, Koš, Protokol změn, odpojení disku po záloze, automatické snapshoty v průvodci) mají krátký název a pod ním vysvětlení menším písmem.
- **Méně zbytečných polí:** „NFS povoleno pro“ se ukazuje jen se zapnutým NFS.
- **Lepší čitelnost:** šedé popisky mají vyšší kontrast (hlavně ve světlém režimu).
- **Telefon:** tabulky (sdílení, uživatelé, snapshoty, zálohy…) se na úzkém displeji zobrazují jako karty s popisky – bez posouvání do strany.

## 1.44.0 (12.11.2026) – Time Machine
- **Záloha Macu přes Time Machine:** u sdílené složky stačí zaškrtnout „Záloha Macu (Time Machine)“. Mac pak NAS sám najde v Nastavení systému → Obecné → Time Machine → Přidat zálohovací disk a zálohuje na něj automaticky. Volitelně jde nastavit, kolik místa smějí zálohy zabrat (jinak celé volné místo poolu); staré zálohy pak Mac maže sám.
- **Přihlášení Macu:** Mac se přihlásí jako uživatel NASu (podle oprávnění složky) – veřejná složka ani složka jen pro čtení pro Time Machine použít nejde. Koš a protokol změn se u zálohovací složky nezapínají (zálohy Macu tvoří tisíce malých dílů).
- **Lepší podpora Macu:** jakmile má Time Machine zapnutý aspoň jedna složka, zapne se na všech sdílených složkách lepší podpora Macu (rychlejší procházení, metadata Macu). Bez Time Machine zůstává nastavení sdílení beze změny.
- **Vyhledání v síti:** nově se instaluje služba Avahi, přes kterou Mac NAS v síti najde.

## 1.43.0 (12.11.2026) – úklidové vydání
- **Vnitřní úpravy pro stabilitu, bez nových funkcí:** program webové správy je rozdělený do menších částí podle oblastí (úložiště, sdílení, uživatelé, zálohy, systém, upozornění…). Chování ani vzhled se nemění – další funkce půjde přidávat bezpečněji, bez rizika, že úprava jedné části rozbije jinou.
- **Kontrola před vydáním:** každá verze se před vydáním automaticky kontroluje, zda správa nepoužívá příkaz, který pojistka oprávnění nezná (taková chyba v 1.42.0 vedla k automatickému návratu na předchozí verzi), a zda se načtou všechny stránky správy.
- **Úklid:** odstraněno pár nepoužívaných zbytků kódu.

## 1.42.8 (10.11.2026)
- **Ukládání nastavení:** když dvě akce mění nastavení současně (např. uložení Telegramu a přejmenování poolu), uloží se obě změny – dřív mohla pozdější z nich tu první přepsat.
- **Dvoufázové ověření:** stejný kód z aplikace nejde použít dvakrát ani při dvou současných přihlášeních; kód zadaný při továrním nastavení se také započítá jako použitý.
- **iSCSI při startu:** když na NASu chybějí programy pro iSCSI (např. po obnově nastavení na čisté instalaci), start je už neinstaluje (čekání na instalaci balíčků mohlo start zdržet až o 20 minut). Přijde upozornění a programy se doinstalují při uložení na stránce iSCSI disky.
- **Stavy systému:** výpis stavů už nesmaže stav, který se právě vytváří (velmi krátké okno při souběhu).

## 1.42.7 (10.11.2026) – bezpečnostní pojistky
- **Import poolu:** přes web jde jen bez automatického připojení složek – podstrčený disk s poolem, jehož složka by se připojila třeba přes systémovou složku, se nikdy sám nepřipojí (web pak přípojná místa zkontroluje).
- **Zálohy na USB / druhý pool:** před připojením složek cílového poolu se zkontrolují přípojná místa; kdyby některé překrylo systém, složky se nepřipojí a v záznamu zálohy bude důvod.
- **Práva a obnova:** nastavení práv složky, převod na „soubory patří autorovi“, obnova ze snapshotu i koš pracují jen ve skutečně připojených složkách – nepřipojenou složku v nadřazeném sdílení nejde odkazem podstrčit jinam.
- **Odinstalace:** odinstalace balíčku uklidí i plán zapnutí a vypnutí (časovač vypnutí, budík zapnutí v hodinách desky) a uspávání disků, které Holbox nastavil.

## 1.42.6 (10.11.2026)
- **Okna se navzájem nepřepisují:** dialog, který se načítá déle (SMART, Restart / vypnutí, O Holbox NAS, Zprávy autorovi, Import poolu), už nepřepíše jiné okno, které mezitím otevřeš.
- **Průvodce prvním spuštěním:** když se dokončení nepovede (např. při výpadku spojení), ukáže se chyba a tlačítko „Dokončit“ jde stisknout znovu – dřív zůstalo zašedlé až do obnovení stránky.
- **Koš – hromadná obnova a mazání:** když se v půlce velké akce něco pokazí, hotová část se započítá a u zbytku se ukáže důvod (dřív se akce tvářila, že neproběhla vůbec, a položky zůstaly označené).
- **Automatická obnova stránky:** kliknutí na odkaz během ní se předá přímo novému prvku (funguje i pro okno Secure Boot).
- **Překlady:** pool nebo složka pojmenovaná stejně jako text rozhraní (např. „Zálohy“) už nezablokuje anglický překlad toho textu; šuplíky disků se v angličtině zarovnávají podle přeložených popisků.

## 1.42.5 (8.11.2026)
- **Home Assistant – mazání snapshotů:** u každého ručního i automatického snapshotu disku Home Assistanta je tlačítko „Smazat“ (s potvrzením, běžící Home Assistant to neovlivní). Když jsou automatické snapshoty vypnuté, staré se samy nemažou – karta proto nabídne „Smazat staré automatické“.
- **Snapshoty záloh:** snapshot, který patří úloze zálohování, je v seznamu označený jako „záloha“ (dřív se ukazoval jako ruční) a smazat ho nejde – spravuje ho zálohování.

## 1.42.4 (8.11.2026)
- **Oprava – výchozí síť pro NFS:** nové sdílení, obnova nastavení a sdílení pro zálohy Home Assistanta dostávaly jako povolené klienty NFS pevně zadanou síť z vývoje. NAS v jiné domácí síti pak přes NFS nebyl dostupný. Teď se použije síť, ve které NAS skutečně je.
- **Ukázkové adresy:** v polích nastavení sítě a záloh jsou obecné.

## 1.42.3 (8.11.2026)
- **Stavy systému hlídají místo na zaváděcím oddílu:** malý zaváděcí oddíl (1,2 GB) drží jádra všech uložených stavů. Když je zaplněný ze 70 % a víc, nejstarší stavy se smažou (dva nejnovější zůstanou vždy) – aktualizace jádra pak nemůže skončit na „plném disku“.
- **Rychlejší Přehled:** údaje, které se mění zřídka (počet snapshotů, stav aktualizací, verze ZFS, Secure Boot), se nečtou při každé obnově (každé 2 s), ale jen jednou za čas; seznam poolů se čte jednou místo dvakrát.
- **SMART u spících a vyměněných disků:** údaje se pamatují podle sériového čísla (nový disk na stejném místě nedostane údaje starého); spící disk neukazuje „běží test“ a test na něm jde spustit.
- **Prohlížeč souborů:** nespadne, když některý pool není připojený.
- **Sdílené složky:** „Data“ a „data“ už nemohou existovat vedle sebe (Windows nerozlišují velikost písmen a sdílení by je slilo).
- **Náhradní disk:** zapojený náhradní disk se v Přehledu ani v Úložišti neukazuje jako chyba; disk, za který zaskočil, zůstává ve své skupině (dřív se ukázal „mimo pool“).
- **Angličtina:** ON/OFF místo ZAPNUTO/VYPNUTO, graf Využití místa a hodiny v SMART v anglickém formátu.
- **Vytvořit pool:** tlačítko nejde odeslat dvakrát.

## 1.42.2 (8.11.2026)
- **Oprava – prázdné Logy systému na NASu se systémem na ZFS:** složka se systémovými záznamy je tam samostatná část disku, která se při startu připojuje o chvilku později. Systémový deník se ale na disk přepnul dřív a zapisoval do místa, které připojená část vzápětí překryla – v Logy systému pak záznamy chyběly. Deník se teď přepne až po připojení; aktualizace to rovnou napraví a skryté záznamy přesune tam, kde je uvidíš.

## 1.42.1 (8.11.2026)
- **Oprava 1.42.0:** kontrola zdraví volných disků v průvodci poolem (nově bez probouzení spících disků) narazila na pojistku povolených příkazů a stránka hlásila chybu. Automatická kontrola po aktualizaci to správně odhalila a vrátila předchozí verzi. Tato verze obsahuje všechny opravy z 1.42.0.

## 1.42.0 (8.11.2026) – opravy po revizi celého projektu
**Data a bezpečnost**
- **Nedostupný pool:** pool, kterému chybějí všechny disky (UNAVAIL / FAULTED), už neshodí správu – stránky fungují dál a přijde upozornění na nedostupný pool.
- **Výměna vytaženého disku:** vadný disk, který už je fyzicky vytažený (i po restartu NASu), teď jde vyměnit přes web – dřív to skončilo chybou „neznámé zařízení“.
- **Smazání poolu:** sdílené složky poolu se odstraní až po úspěšném smazání – při chybě zůstane nastavení sdílení zachované. Kvóty smazaného poolu se uklidí.
- **Systémové pooly:** rpool a bpool jsou chráněné vždy, i když nejsou připojené (např. při záchranném startu).
- **Bezpečný zápis nastavení:** konzolový příkaz holbox-nas-2fa-off a instalace balíčku zapisují nastavení bezpečně (nenechají se svést podvrženými odkazy).
- **Dvoufázové ověření:** zapnutí vyžaduje heslo správce (stejně jako vypnutí).

**Funkce**
- **Kvóty:** složka, která mezitím zmizela (smazaná, odpojený pool), už neblokuje ukládání kvót ostatním.
- **Obnova nastavení ze zálohy:** zachová oprávnění skupin ve sdílených složkách (např. „Rodina“).
- **Uspávání disků:** čtečky karet a USB flash disky bez SMART se už nepovažují za pevné disky; zapojení disku nastaví jen tento disk a ostatní spící disky neprobudí; disky se sledují podle stálého označení a uspávání se zbytečně nerestartuje. Průvodce poolem kontroluje jen volné disky a spící nebudí.

**Rozhraní**
- **Rychlé přepínání stránek:** po rychlém přepnutí se už nikde (Úložiště, Soubory, Aktualizace, Nastavení, Logy) nevykreslí stará stránka přes novou.
- **Heslo správce:** jeho změna už nevymaže pole v Nastavení sítě.
- **Náhled souboru:** šipky už nepřepínají jiné dialogy.
- **Automatická obnova stránky:** počká, když zrovna klikáš nebo vybíráš (rozbalený výběr se nezavře, kliknutí na tlačítko se neztratí).

## 1.41.9 (8.11.2026)
- **Odborné názvy rozložení se v češtině nepřekládají:** Mirror (místo Zrcadlo), 2× Mirror, Stripe, Spare (náhradní disk) – stejně jako RAIDZ1/2/3. Popisy („přežije výpadek 1 disku“, „bez ochrany“) zůstávají česky.
- **Vlastní názvy poolů a složek se v angličtině nepřekládají:** dřív se z názvu jako „Test – 2× zrcadlo“ v anglické verzi přeložila jen část.

## 1.41.8 (8.11.2026)
- **Oprava – po kliknutí na dlaždici (nebo položku menu) se někdy znovu ukázal Přehled:** stránka se přepnula, ale opožděná automatická obnova Přehledu ho vykreslila přes právě otevřenou stránku a bylo potřeba kliknout znovu. Načítání, které začalo na předchozí stránce, se teď po přepnutí zahodí – platí pro všechny stránky, které se samy obnovují (Přehled, Úložiště, Zálohy, Aplikace…).

## 1.41.7 (8.11.2026)
- **Oprava – kliknutí na dlaždici v Přehledu se občas „ztratilo“** (Koš, Aplikace, Zálohy…): Přehled se každých pár sekund obnovuje a dlaždici pod myší vyměnil za novou, takže prohlížeč kliknutí nezapočítal. Obnova teď přepisuje jen části, které se opravdu změnily, a kdyby se odkaz vyměnil přímo během kliknutí, stránka se na jeho kartu přepne i tak.

## 1.41.6 (8.11.2026)
- **Přehled:** štítky se systémem, jádrem, ZFS a službami jsou zarovnané k pravému okraji, nadpis Přehled zůstává vlevo.

## 1.41.5 (8.11.2026)
- **Přehled:** systém, jádro, ZFS a stav služeb (automatické snapshoty, NFS, SMB, hlídání ZFS) jsou jako štítky v řádku vedle nadpisu Přehled (celé verze po najetí myší; zelená tečka = běží, červená = neběží). Rozbalovací sekce „Systém a služby“ dole a podnadpis „stav NASu v reálném čase“ odpadly.

## 1.41.4 (8.11.2026)
- **Přehled:** grafy výkonu (CPU, RAM, síť, disky) jsou v horní kartě vedle stavu „Vše v pořádku“ a údajů Název / IP adresa / Doba běhu – vidíš je hned bez posouvání. Na užší obrazovce se srovnají do řádku pod stavem. Samostatná sekce Výkon dole odpadla.

## 1.41.3 (8.11.2026)
- **Přehled – disky na kartě poolu:** pod každým poolem jsou malé šuplíky s číslem pozice, seskupené podle skupin (RAIDZ, zrcadlo, náhradní, bez ochrany), barevné podle stavu (zelená OK, oranžová pozor, červená chyba, modrá náhradní) a s LED aktivity; po najetí myší se ukáže pozice, velikost, sériové číslo a stav.
- **Teplota 0 °C:** disky, které teplotu neznají a hlásí 0 °C (virtuální a některé síťové či USB disky), už „0 °C“ nezobrazují – teplota se u nich neukazuje vůbec (šuplík, tabulka disků, dialog SMART, Přehled).

## 1.41.2 (8.11.2026)
- **Úložiště a disky:** šuplíky disků jsou v jedné řadě – stejně vysoké (podle nejvyššího, bez prázdného místa) a s horní i spodní hranou v jedné linii napříč pooly, „Mimo pool“ i SYSTEM. Platí i po zúžení okna.

## 1.41.1 (8.11.2026)
- **Úložiště a disky:** disky mimo pool a systémový disk jsou na pravé straně okna, spodní hrany všech rámečků (pooly, Mimo pool, SYSTEM) jsou v jedné linii a všechny šuplíky disků mají stejnou velikost (tlačítko SMART vždy dole).

## 1.41.0 (8.11.2026)
- **Uspávání pevných disků:** na stránce Úložiště a disky je nová karta „Uspávání pevných disků“ s volbou po 10 / 30 / 60 minutách nečinnosti, nebo nikdy. Týká se jen mechanických disků (HDD) – pozná je podle otáček ze SMART, ne podle příznaku, který USB rámečky hlásí i u SSD a flash disků. Karta se objeví, jen když má NAS nějaký HDD. Systémový disk se neuspává. Nastavení platí po startu i pro disk zapojený později, a to i pro disky, které uspávání neumějí nastavit samy (některé USB převodníky, SAS).
- **Opotřebení disků ve všech přehledech SMART:** v tabulce disků řádek „opotřebení 13 % · 8 725 h (364 dní)“ s barevnou lištou, na šuplíku krátce „opotřebení 13 %“. U HDD, které opotřebení nehlásí, se ukazuje „provoz 62 % z 60 000 h“ (orientační životnost podle třídy disku); vadné sektory lištu zbarví a ukáže se ⚠.
- **Starší SSD:** opotřebení se teď čte i ze starších disků Micron a Samsung a WD/SanDisk – dřív u nich chybělo.

## 1.40.3 (8.11.2026)
- **Široký monitor:** správa vyplní celou šířku obrazovky (dřív byl obsah omezený na 1 400 px a vpravo zůstával prázdný pruh). Na velmi širokých obrazovkách je rozumný strop 2 200 px.

## 1.40.2 (8.11.2026)
- **Logy systému bez šumu:** pravidelné kontroly (plán záloh každých 5 minut, okno údržby, kontrola aktualizací, automatické snapshoty, zapojení USB disku) už při každém běhu nezapisují „Starting… / Finished…“. Varování, chyby a vlastní hlášky těchto kontrol se zapisují dál.

## 1.40.1 (8.11.2026)
- **Oprava – pomalá obnova z koše:** při obnově nebo smazání se pro každý soubor znovu načítal seznam disků ZFS. Obnova složky s 2 300 soubory trvala přes minutu a okno ukázalo chybu HTTP 504, přestože se soubory nakonec obnovily. Teď to trvá zlomek sekundy.
- **Velké akce v koši:** obnovy a mazání běží po dávkách 500 souborů a okno ukazuje průběh (pruh a „Obnovuji 1500 / 2325…“) – bez časového limitu.

## 1.40.0 (8.11.2026)
- **Koš – smazané složky vcelku:** když někdo přes síť smaže celou složku, ukáže se v koši jako **jeden řádek se složkou** (📁 název, počet souborů, velikost) místo stovek jednotlivých souborů. Tlačítkem **Obnovit složku** se vrátí celá i s podsložkami na původní místo; šipkou ▸ jde rozbalit a obnovit nebo smazat i jednotlivé soubory. Zaškrtnutí složky vybere všechny její soubory.
- **Poznámka:** prázdné podsložky se do koše neukládají – vrátí se jen složky, ve kterých byly soubory.

## 1.39.9 (8.11.2026)
- **Vytažený disk česky:** stav poolu SUSPENDED se ukazuje jako **Pozastavený** (červeně v horní liště i u poolu) a anglická hláška ZFS o vadných zařízeních je česky: disk přestal odpovídat – zapoj ho zpět a klikni na Vymazat chyby.
- **Upozornění při změně stavu poolu** (zvoneček, Telegram, e-mail) radí podle stavu: pozastavený pool, nefunkční pool, nebo pool bez plné ochrany.
- **Stavová LED:** u disků v pozastaveném nebo nefunkčním poolu svítí červeně (ZFS je přitom hlásí jako ONLINE).

## 1.39.8 (8.11.2026)
- **Úložiště a disky:** teplota na šuplíku je jen informace (už se na ni nedá kliknout) – podrobnosti o zdraví disku otevírá jen tlačítko **SMART**.

## 1.39.7 (8.11.2026)
- **Úložiště a disky:** na každém disku se SMART je tlačítko **SMART** (zelené = v pořádku, oranžové = pozor, červené = chyba), které otevře podrobnosti o zdraví disku. U disků bez SMART (USB flash disk, virtuální disk) se neukazuje. Teplota zůstává a otevírá totéž.
- **Popisek pozice:** text „POZICE 1…“ je na šuplíku o kousek níž, aby nezasahoval do LED.

## 1.39.6 (8.11.2026)
- **LED disků jako na starém PC:** každý šuplík má vedle stavové LED (zelená / oranžová / červená / modrá – svítí klidně) oranžovou **LED disku**, která je v klidu tmavá a při čtení nebo zápisu nepravidelně problikává – čím víc dat, tím hustěji. Na Přehledu i v Úložišti.

# Listopad 2026 (1.–7. 11.) – UPS, iSCSI, Secure Boot, zálohy pro Windows a první veřejné ISO

## 1.39.5 (7.11.2026)
- **Oprava koše:** soubory smazané v podsložce, která je samostatnou Složkou uvnitř sdílené složky, se do koše nedostaly a smazaly se natrvalo (nešlo je přesunout na jiný souborový systém). Teď má každá taková Složka vlastní koš a soubor se do něj přesune hned, i velký a bez kopírování. Koš na webu ukazuje vše dohromady s původní cestou; obnova, trvalé smazání i vysypání fungují i pro tyto soubory. Platí i pro Složky vnořené ve Složkách a pro nově přidané uživatele.
- **Oprava práv:** nová Složka vytvořená uvnitř sdílené složky patřila správci systému, takže do ní přes síť nešlo zapisovat. Teď dostane stejná práva jako sdílená složka.

## 1.39.4 (7.11.2026)
- **Aktualizace – srozumitelnější návrat:** dlaždice se jmenují **Návrat verze Holbox NAS** (jen program, bez restartu) a **Návrat celého systému** (Debian + Holbox + nastavení, s restartem); nad nimi je jedna věta, kdy použít kterou. Popisy uložených stavů jsou v angličtině celé anglicky.

## 1.39.3 (7.11.2026)
- **Aktualizace:** Automatický restart (okno údržby), Návrat zpět a Stavy systému jsou ve třech dlaždicích s ikonou a krátkým popisem (stejně jako v Nastavení) – vidět je vždy jen vybraná karta, takže stránka je kratší a přehlednější. Poslední otevřená dlaždice se pamatuje.

## 1.39.2 (7.11.2026)
- **Kvóty:** v Uživatelé → Upravit (kvóta ve sdílených složkách) i ve Složkách se kvóta zadává jako číslo a vedle se vybere jednotka **MB / GB / TB** (výchozí GB) – dřív to byl volný text „100G“, u kterého nebylo jasné, co napsat. Samotné číslo bez jednotky se teď bere jako GB (dřív jako bajty).

## 1.39.1 (7.11.2026)
- **Tovární nastavení (Nastavení → Systém):** vrátí NAS do stavu po instalaci – smaže účet správce, uživatele, sdílené složky, zálohovací úlohy, upozornění, UPS, plán zapnutí a vypnutí, iSCSI a Home Assistanta (jeho disk zůstane). **Síť a název NASu zůstanou**, data v poolech také – pooly se jen odpojí a průvodce prvním spuštěním je nabídne k připojení. Volitelně jde smazat i všechna data na discích.
- **Průběh:** okno vede třemi kroky (záloha nastavení → co se stane → potvrzení heslem, kódem 2FA a slovem OBNOVIT) a průběh ukazuje po krocích. Průvodce prvním spuštěním pak může 30 minut dokončit jen prohlížeč, ze kterého se obnova spustila.
- **Konzole:** příkaz `holbox-nas-factory-reset` (i s volbou `--wipe`) pro případ zapomenutého hesla správce.
- **Nastavení ve třech záložkách:** stránka Nastavení má tři záložky s ikonami – **Síť**, **Zabezpečení** (heslo, 2FA, HTTPS) a **Systém** (záloha nastavení, statistika, tovární nastavení); pamatuje si poslední otevřenou.

## 1.38.2 (7.11.2026)
- **Výměna disku:** v nabídce nového disku jsou disky menší než měněný disk zašedlé („menší, nejde použít“); když žádný vhodný není, okno to řekne. Tlačítko Vyměnit po kliknutí počká na výsledek – dřív šlo omylem odeslat víckrát za sebou.
- **Srozumitelné chyby ZFS:** místo anglických hlášek s dlouhými názvy disků (např. „… device is too small“, „… is in use“) NAS česky nebo anglicky ukáže, co se stalo a co udělat (malý disk, disk se právě používá, na disku jsou zbytky jiného poolu, výměna už běží…).

## 1.38.1 (7.11.2026)
- **Prohlížeč souborů:** složka, do které se ukládá místní záloha, má štítek „záloha Dokumenty“. Uvnitř zálohy je nahoře pruh s informacemi: čeho je to kopie, kdy proběhla poslední záloha, jak soubor obnovit (stažením / ZIP) a že se do složky nemá nic ukládat.

## 1.38.0 (7.11.2026)
- **Přidat zrcadlo (ochrana):** nová volba v Úložiště a disky → Rozšířit pool…: k poolu s jedním diskem (nebo k jednomu ze samostatných disků) přidáš druhý disk jako zrcadlo. NAS na něj zkopíruje všechna data a pool pak přežije výpadek disku – bez přeinstalace a bez přesouvání dat. Stejně tak jde do existujícího zrcadla přidat další kopii.
- **Kontroly v okně:** okno hlídá velikost (nový disk musí být aspoň stejně velký), upozorní na nevyužité místo u většího disku a na další samostatné disky v poolu, které chráněné nebudou. U poolu bez ochrany je zrcadlo předvybrané.
- **Nápověda:** na stránce Úložiště a disky přibyl postup „Pool s jedním diskem → zrcadlo“.

## 1.37.7 (7.11.2026)
- **Úložiště a disky:** disk bez teploty (USB flash disk, virtuální disk) má stejně vysoký šuplík jako disky s teplotou – pooly vedle sebe jsou zarovnané.

## 1.37.6 (7.11.2026)
- **Přehled:** disky mají stejný vzhled jako v Úložiště a disky (šuplík se sériovým číslem a poolem).
- **LED disku:** v klidu tepe stejně na Přehledu i v Úložišti a při obnovení stránky už nepřeskakuje; při čtení či zápisu bliká rychle.

## 1.37.5 (7.11.2026)
- **Úložiště a disky + Přehled:** zelená LED disku v klidu zase pomalu „dýchá“ (dřív svítila nehybně a blikala jen při čtení či zápisu).

## 1.37.4 (7.11.2026)
- **Logy systému:** po aktualizaci se do logu každé 2 s zapisovala chybová hláška služby aktualizací (dotaz na stav skončené aktualizace) – opraveno, log zůstává čistý.
- **Zapnutí a vypnutí:** měsíční kontrola dat, která připadne na dobu vypnutí, proběhne po zapnutí (když je pool déle než 35 dní bez kontroly). Zálohy a snapshoty se po zapnutí doháněly už dřív – stránka to teď uvádí.
- **Složky a Snapshoty:** cíl zálohy má odznak „záloha Dokumenty“; snapshoty záloh mají typ „záloha“ (dřív „jiný“).
- **Drobnosti:** „2 složky“ místo „2 složek“ v Prohlížeči souborů, „jen poslední“ místo „posledních 1“ u záloh, mezera mezi kartami v Koši.

## 1.37.3 (7.11.2026)
- **Využití místa:** virtuální stroj Home Assistant a iSCSI disky se už nepočítají do „metadata ZFS“ – mají vlastní řádek („virtuál Home Assistant“, „iSCSI disk …“). Cíl místní zálohy se ukazuje jako „záloha Dokumenty“ místo technického názvu.

## 1.37.2 (7.11.2026)
- **Úložiště a disky – přehlednější šuplíky:** u každého poolu je pruh zaplnění, na kartě disku teplota (kliknutí otevře SMART) a pod poolem údaj, kdy proběhla kontrola dat (oranžově, když už dlouho ne).
- **Rozložení:** pooly, volné disky a systémový disk jsou vedle sebe bez prázdných míst; tabulka disků je sbalená pod „Podrobnosti o discích“ (otevře se sama, když disk čeká na akci).

## 1.37.1 (7.11.2026)
- **Zapnutí a vypnutí:** drobná úprava textu rad pro BIOS.

## 1.37.0 (7.11.2026)
- **Zapnutí a vypnutí podle plánu (nová stránka v menu Systém):** NAS se může sám vypínat a zapínat podle rozvrhu – třeba přes noc nebo o víkendu. Vypnutí počká na dokončení zálohy nebo aktualizace (nejvýš 2 hodiny), zapnutí zařídí budík na základní desce.
- **Zkouška zapnutí:** NAS zjistí, zda deska budík má, a jedním tlačítkem vyzkouší, jestli se z vypnutí opravdu sám zapne. Když ne, poradí, co nastavit v BIOSu.
- **Záloha nastavení:** plán se ukládá i do zálohy nastavení a po přeinstalaci se obnoví.

## 1.36.1 (7.11.2026)
- **Anonymní statistika:** NAS se ohlašuje **4× denně** (zhruba po 6 hodinách) místo jednou – autor tak přesněji vidí, kolik NASů právě běží. Každý NAS se za den počítá jen jednou. Stránka Ochrana soukromí je upravená.

## 1.36.0 (6.11.2026)
- **Anonymní statistika používání:** NAS jednou denně ohlásí, že běží, a svou verzi (náhodné číslo instalace, bez osobních údajů a souborů; přibližnou oblast zjistí server, IP adresa se neukládá). Vypnutí: **Nastavení → Anonymní statistika**. Podrobnosti na stránce Ochrana soukromí.
- **Instalační ISO:** ke stažení na holbox.cz.

## 1.35.9 (6.11.2026)
- **Bezpečnost koše (revize):** koš se prochází a vysypává bez následování symbolických odkazů – podstrčená složka koše (např. odkaz na kořen systému vytvořený přes NFS) už nevede k mazání ani zobrazení souborů mimo koš.
- **Koš jen tam, kde je zapnutý:** koš pracuje **jen u sdílení se zapnutým košem** – vlastní složka `.recycle` ve sdílení s vypnutým košem (třeba po přenosu z jiného NASu) se už nikdy automaticky nemaže.
- **Protokol změn:** názvy souborů se znakem „|“ se zobrazují správně.
- **Zprávy autorovi:** „Smazat všechny moje zprávy“ nesmaže místně konverzaci založenou ve stejnou chvíli; server zpráv je odolnější.

## 1.35.8 (6.11.2026)
- **❤️ Podpořit vývoj (okno ⓘ):** vedle Revolutu i **QR Platba** pro české banky (částku si plátce zvolí sám).

## 1.35.7 (6.11.2026)
- **Okno ⓘ O Holbox NAS:** sekce **❤️ Podpořit vývoj** – odkaz na Revolut a QR kód pro mobil.

## 1.35.6 (6.11.2026)
- **Zprávy autorovi – dvě možnosti u konverzace:** **Skrýt ze seznamu** (jen v NASu – u autora zůstane a nová odpověď ji zase ukáže) a **🗑 Smazat i z databáze autora (GDPR)** (natrvalo všude).
- **Smazat vše:** v Doručených zprávách je nové tlačítko **🔒 Smazat všechny moje zprávy z databáze autora (GDPR)** – smaže všechny konverzace včetně skrytých, bez psaní žádosti e-mailem. Autorovi jde i potom kdykoli znovu napsat.

## 1.35.5 (6.11.2026)
- **Okno ⓘ O Holbox NAS:** ukazuje **číslo NASu** – stačí ho uvést, když píšeš autorovi e-mailem (např. žádost o výmaz zpráv).

## 1.35.4 (6.11.2026)
- **Zprávy autorovi:** u tlačítka **🗑 Smazat konverzaci** a v jeho potvrzení je vysvětleno, že se konverzace smaže i z databáze autora (právo na výmaz podle GDPR).

## 1.35.3 (6.11.2026)
- **Zprávy autorovi – smazání konverzace:** v konverzaci je tlačítko **Smazat konverzaci** – smaže ji natrvalo na serveru Holbox NAS i v NASu (dřív se jen odebrala ze seznamu).
- **Web:** nová stránka **Ochrana soukromí** (odkaz v patičce, česky i anglicky).

## 1.35.2 (6.11.2026)
- **Zprávy autorovi:** okno je stručnější (bez technických poznámek o ukládání a kontrole odpovědí).

## 1.35.1 (6.11.2026)
- **Zprávy autorovi v horní liště:** nové tlačítko 💬 s počtem nepřečtených odpovědí; okno má dvě záložky – **Napsat autorovi** a **Doručené zprávy** (s novou odpovědí se otevře rovnou na Doručených). Upozornění „Odpověď od autora“ ve zvonečku jde rozkliknout a otevře konverzaci.
- **Odpovědi rychleji:** dokud NAS čeká na odpověď (zpráva z posledních 7 dní bez odpovědi), ptá se každou minutu, jinak jednou za hodinu; vždy také při otevření okna.

## 1.35.0 (6.11.2026)
- **💬 Napsat autorovi (okno ⓘ O Holbox NAS):** nápad, chyba nebo dotaz jde přímo autorovi – bez nastavování e-mailu. Volitelně lze přiložit kontakt a základní údaje o systému (předem vidíš, co se přiloží).
- **Odpověď přijde do NASu:** NAS se jednou za hodinu sám zeptá, zda autor odpověděl (žádné otevřené porty) – upozornění přijde do zvonečku (a na Telegram či e-mail, pokud jsou zapnuté); v **Moje zprávy** je celá konverzace a jde na ni odpovědět.
- **Ukládání zpráv:** zprávy se ukládají na serveru Holbox NAS (Cloudflare, holbox.cz) s náhodným číslem NASu; IP adresa se neukládá a po 12 měsících se zprávy mažou.

## 1.34.3 (6.11.2026)
- **Licence:** Holbox NAS je svobodný software pod licencí **GNU GPL verze 3 nebo novější** (GPL-3.0-or-later), © 2026 Ondrej Holba. Text licence je součástí balíčku, zdrojové soubory mají licenční hlavičky a v okně ⓘ O Holbox NAS je nová sekce Licence. Název a logo Holbox NAS licence nezahrnuje.

## 1.34.2 (6.11.2026)
- **Hodinová kontrola nových verzí:** když se seznam balíčků nepodaří stáhnout (krátký výpadek sítě, aktualizační server se zrovna aktualizuje), zkusí to po minutě ještě dvakrát a teprve pak to vzdá. Důvod chyby se zapíše do Logů systému (dřív se zahodil).

## 1.34.1 (6.11.2026)
- **Nastavení → Síť:** prohlížeč (Chrome, Edge…) už do pole **DNS 2** nevkládá uložené přihlašovací jméno. Formulář pro změnu hesla správce má teď správně označená pole (uživatel / současné / nové heslo), takže správce hesel vyplní jméno tam, kam patří, a pole sítě se automaticky nevyplňují. Uložit takovou „DNS“ nešlo ani dřív – server ji odmítl.

## 1.34.0 (6.11.2026)
- **Koš ve sdílených složkách (nová položka menu Ochrana dat → Koš):** soubory smazané přes síť (SMB) se nemažou hned, ale přesunou se do koše. Na stránce Koš je vidět název, původní umístění, sdílená složka, **kdo smazal** a kdy. Soubor jde obnovit **na původní místo** (chybějící složky se vytvoří, stejnojmenný soubor se nepřepíše – obnovený se uloží jako „… (obnoveno datum)“), vybrané soubory trvale smazat, vysypat celý koš nebo jednu složku; nechybí hledání a filtry.
- **Automatické mazání:** po **30 dnech** se z koše maže automaticky (nastavitelné 7 / 14 / 30 / 90 dní, kontrola každou hodinu).
- **Zapnutí:** u **nových sdílených složek je koš zapnutý automaticky**, u stávajících se zapne v Sdílené složky → Upravit → Koš. Uživatelé ve Windows koš nevidí, obnovuje správce na webu. Dočasné soubory (Office ~$…, .tmp, Thumbs.db…) do koše nejdou.
- **Přehled:** dlaždice Koš (počet souborů, místo, za kolik dní se maže).

## 1.33.0 (6.11.2026)
- **Uchovávání logů (stránka Logy systému):** starší záznamy se mažou automaticky podle toho, co nastane dřív (doba, nebo místo). Výchozí: **logy systému 3 měsíce / nejvýš 1 GB**, **protokol změn ve sdílení 6 měsíců / nejvýš 500 MB**. Dobu jde změnit (1, 3, 6 nebo 12 měsíců); karta ukazuje i to, kolik logy zabírají.
- **Oddělený deník:** protokol změn ve sdílení má **vlastní deník** – u hodně používané složky už nevytlačí systémové logy.
- **Při instalaci:** jednou se restartuje sdílení souborů (připojené počítače se na pár sekund odpojí a samy se připojí znovu).

## 1.32.0 (6.11.2026)
- **Protokol změn ve sdílení:** u sdílené složky jde zapnout (Sdílené složky → Upravit → Protokol změn). Na stránce **Logy systému** (zdroj „Sdílení – protokol změn“) je pak vidět, kdo – uživatel NASu, počítač a IP adresa – vytvořil, uložil, změnil, přejmenoval či přesunul nebo smazal soubor či složku. Čtení souborů se nezaznamenává.
- **Odznak:** sdílená složka se zapnutým protokolem má v seznamu odznak 📝 protokol (kliknutím přejdeš rovnou do Logů).
- **Kdy to má smysl:** když má každý vlastní účet NASu; při společném účtu je vidět jen počítač a IP adresa. Ve výchozím stavu je protokol vypnutý.

## 1.31.0 (6.11.2026)
- **Nová stránka Logy systému (menu Systém, pod Historií akcí):** záznamy služeb NASu bez nutnosti SSH – Holbox NAS, úložiště (ZFS, SMART, snapshoty), zálohy, sdílení SMB/NFS, iSCSI, UPS, aplikace, přístup (SSH, webový server), síť, aktualizace a jádro (disky, USB, síť).
- **Filtry:** podle závažnosti (vše / varování a chyby / jen chyby) a období (hodina až 30 dní, od posledního startu, **předchozí start** – co se dělo před pádem nebo restartem), hledání textu, živé sledování a stažení jako textový soubor.
- **Soubory logů:** aktualizace Holbox NAS, automatické bezpečnostní aktualizace, instalace balíčků, sdílení souborů, chyby webového serveru, změny sítě, obnova nastavení.
- **Bezpečnost:** logy jsou jen ke čtení a z pevného seznamu zdrojů – web je nemůže měnit ani číst jiné soubory.

## 1.30.5 (5.11.2026)
- **Angličtina:** upozornění ve zvonečku (disky, pooly, zálohy, UPS, aktualizace, jádro, Home Assistant, přihlášení…) se v anglickém režimu zobrazují anglicky – i ta, která už ve zvonečku jsou.
- **Historie akcí:** export do CSV je v angličtině anglicky (hlavičky i akce) a obsahuje celou historii.

## 1.30.4 (5.11.2026)
- **Systém na ZFS – výchozí start:** položky zavaděče GRUB obsahují název disku, který se mezi starty může změnit. Uložený výchozí / příští start se teď při každém přegenerování nabídky přepíše na aktuální položku – jinak by GRUB spustil nejnovější jádro místo ověřeného.
- **Zálohy na USB pool už nebudí disky:** NAS dřív každých 5 minut prohledával všechny disky, zda není zapojený disk se zálohou; teď se podívá jen, jestli systém disk s tímto poolem zná (bez čtení disků).
- **Záloha na NTFS s odpojením:** disk se po záloze jen odpojí (bezpečné vysunutí), už se nevyřazuje ze systému – když zůstane zapojený, další záloha proběhne normálně.
- **Historie akcí v angličtině:** záznamy se v anglickém režimu zobrazují anglicky.
- **Instalační ISO (při příštím sestavení):** balíčky pro **iSCSI a UPS** jsou přímo na ISO – fungují i na NASu bez internetu (Home Assistant se stahuje až při instalaci aplikace); každá instalace dostane vlastní název podle síťové karty, takže se dva NASy v jedné síti nepletou.

## 1.30.3 (5.11.2026)
- **Stavy systému (systém na ZFS):** pojistka „při nepovedeném startu spustit předchozí stav“ se nastaví jen po skutečné instalaci balíčků od posledního startu. Dřív se nastavovala před každým restartem – při výpadku proudu během obyčejného restartu se tak systém mohl tiše vrátit o dny zpět (uživatelé, nastavení).
- **Předchozí stav:** v GRUB se spouští s nejnovějším jádrem, které v něm má modul ZFS (dřív mohl skončit ve smyčce restartů).
- **Přesun systému na ZFS (první start po instalaci):** když se nepovede, další start už nespadne do nouzového režimu a přesun jde zopakovat; soubor, který zmizí během kopírování, už není chyba.
- **Import poolu:** pool se importuje bez připojení, a když má složky s přípojným bodem v systémových složkách, import se zruší – podstrčený disk tak nemůže překrýt systémové soubory.
- **Přihlášení:** změna hesla, zapnutí či vypnutí 2FA a obnova účtu ze zálohy odhlásí všechna ostatní zařízení (i ukradené přihlášení).
- **Obnova ze snapshotu:** obnova i převod práv složky běží uzavřené uvnitř složky – symbolický odkaz podstrčený uživatelem sdílení nevede mimo ni; chybějící nadřazené složky patří uživatelům, ne správci systému.
- **Zálohy:** první záloha, která selže v půlce (vytažený disk, plný disk), se při dalším běhu sama dokončí (dřív hlásila „cíl nemá společnou zálohu“ až do ručního smazání); nepřipojené složky záloha na NTFS či přes rsync přeskočí místo chyby.
- **UPS:** při slabé baterii se NAS vypne zhruba do minuty (Home Assistant dostane na vypnutí kratší čas); plánované vypnutí po N minutách funguje beze změny.
- **Aktualizační server:** staré balíčky se mažou až po 24 h a seznamy se při chybě spojení nahrávají znovu.
- **Instalační ISO (při příštím sestavení):** instalátor se zeptá, než smaže LVM nebo RAID na vybraném disku; upřesněný text o hesle správce systému (přes SSH jen klíčem).

## 1.30.2 (5.11.2026)
- **Bezpečnost – názvy poolů:** pool nejde pojmenovat jako systémovou složku (`etc`, `usr`, `var`, `root`…) – připojil by se přes ni a uživatelé sdílení by k ní získali práva. Platí i pro nový název při importu.
- **Bezpečnost – cíle záloh:** cíl místní zálohy musí ležet uvnitř zvoleného cílového poolu; cílová cesta rsync nesmí být kořen serveru (ani „/.“).
- **Bezpečnost – názvy sdílení:** sdílení nejde pojmenovat `global`, `homes` ani `printers` (vyhrazené názvy); přísnější kontrola adres klientů NFS.
- **Spolehlivost nastavení:** dva souběžné zápisy už nemohou poškodit soubor nastavení (dřív teoreticky hrozila ztráta účtu správce); nepřihlášený návštěvník už nemění uložený jazyk.
- **Obnova nastavení ze zálohy:** přeskočí neúplné úlohy záloh (dřív mohly shodit stránku Zálohování).
- **Odpojitelný USB pool:** po záloze se odpojí jen tehdy, když si ho úloha připojila sama nebo ho nic nepoužívá – pool, který sis připojil kvůli obnově, zůstane.
- **Snapshoty:** chyba u jedné složky (např. držený snapshot) už nezastaví snapshoty ostatních složek.
- **Home Assistant:** po snapshotu disku se souborový systém virtuálního stroje vždy rozmrazí, i když agent na zmrazení neodpověděl včas.
- **Stavová pilulka:** v hlavičce („Vše OK“) se ukazuje na všech stránkách, ne jen na Přehledu a v Úložišti.
- **Angličtina:** doplněno přes 200 chybějících překladů (nápovědy, potvrzení, 2FA, zálohy, aktualizace…) a opraveno komolení slov; v angličtině tlačítko **Stop scrub** kontrolu dat zastaví (dřív ji spustilo znovu).
- **Stránka Aktualizace:** seznam změn si pamatuje 10 minut (dřív ho stahovala každých 1,5 s); adresa serveru je skrytá i v chybě ruční kontroly.
- **Balíček a ISO:** doplněná závislost pro hlídání ZFS; NAS se starou adresou aktualizačního serveru se přepne na novou; instalační ISO (při příštím sestavení) zapne síť i při instalaci bez kabelu.

## 1.30.1 (4.11.2026)
- **Aktualizace:** místo adresy aktualizačního serveru se ukazuje jen jeho stav – **DOSTUPNÝ** (zeleně) / **NEDOSTUPNÝ** (červeně). Adresa je skrytá i ve výpisu průběhu aktualizace.
- **Oprava:** od přechodu na nový aktualizační server (1.29.2) se na stránce Aktualizace neukazoval seznam změn (server odmítal dotaz).

## 1.30.0 (4.11.2026)
- **Záloha na externí disk s NTFS (nový typ cíle „Externí disk s NTFS – čitelný ve Windows“):** disk otevřeš v jakémkoli počítači s Windows. Na disku je složka `Holbox-zaloha/<úloha>/` a v ní jedna složka pro každou verzi; nezměněné soubory se znovu nekopírují (pevné odkazy – místo zabírají jen jednou) a starší verze nad nastavený počet se mažou. Disk se připojuje jen na dobu zálohy. Soubory s názvem, který Windows nedovolí (`: * ? " < > |`, tečka nebo mezera na konci), NAS vypíše. Disk bez NTFS jde naformátovat přímo v dialogu (po opsání názvu disku).
- **USB disk se zálohou se odpojuje sám:** nová volba **Po záloze disk odpojit** (pool na USB i disk NTFS) – před zálohou NAS pool sám naimportuje, po záloze ho odpojí a dá vědět „disk můžeš odpojit“. Když disk v čase zálohy chybí, úloha počká a spustí se, jakmile ho zapojíš (po 3 dnech přijde jedno upozornění).
- **Zálohovat hned po zapojení disku:** nová volba navíc k plánu.
- **Stav disku:** u úloh se ukazuje, zda je disk zapojený, a stav „čeká na disk“.
- **Trvale připojený pool:** záloha na něj funguje beze změny.

## 1.29.3 (4.11.2026)
- **Obnova Home Assistanta ze zálohy na nové instalaci:** doinstalace programů pro virtualizaci teď počká, až doběhne jiná kontrola balíčků (dřív hned selhala na zamčeném seznamu balíčků a Home Assistant se pak opakovaně nespustil).
- **Chybějící programy:** když programy pro virtualizaci chybějí, NAS je při spuštění aplikace sám doinstaluje – stačí **Zkusit znovu spustit**.
- **iSCSI a UPS:** stejné čekání i při doinstalaci programů pro iSCSI a UPS.
- **Instalační ISO:** dokončení instalace (přesun na ZFS, síť, uvítání s adresou) proběhne dřív, než instalátor vyzve k vyjmutí flash disku; v závěrečném okně je doporučení k Secure Bootu.

## 1.29.2 (4.11.2026)
- **Nový aktualizační server:** aktualizace se stahují z nového aktualizačního serveru (Cloudflare) – rychle odkudkoli, i mimo domácí síť. Balíčky jsou podepsané stejným klíčem jako dosud.

## 1.29.1 (4.11.2026)
- **Nové logo:** ve správě, v e-mailech, na úvodní obrazovce a v nabídce GRUB.

## 1.29.0 (4.11.2026)
- **Secure Boot:** Holbox NAS funguje i na PC se zapnutým Secure Bootem (většina nových počítačů). Modul ZFS je podepsaný vlastním klíčem NASu; UEFI ho musí jednou přijmout – potvrzuje se na modré obrazovce při startu (Enroll MOK → Continue → Yes → heslo `holbox` → Reboot).
  - **Instalace z ISO:** při prvním startu NAS klíč sám připraví, ukáže návod a restartuje se do potvrzovací obrazovky; po potvrzení dokončí přesun systému na ZFS.
  - **Přehled:** když Secure Boot blokuje modul ZFS (propásnutá obrazovka nebo Secure Boot zapnutý později), hlášení otevře okno s návodem a tlačítkem **Připravit klíč a restartovat**.
  - **Kontrola jádra při startu:** v takovém případě už jádro nevyřadí ani nerestartuje do jiného – problém není v jádře.

## 1.28.6 (3.11.2026)
- **Jednotné názvy:** stránka **Upozornění** (dřív Notifikace – stejně jako zvoneček), **Prohlížeč souborů** (dřív File Browser), u disku **Přepnout offline / Zpět online** (dřív Odpojit / Připojit zpět – „Odpojit“ teď znamená jen odpojení poolu).
- **2FA:** soubor se záchrannými kódy je v jazyce rozhraní.

## 1.28.5 (3.11.2026)
Opravy po kontrole celého systému:
- **Bezpečnost:** správa už nedovolí sdílet, mazat, vracet ani zálohovat systémové části disku (systém na ZFS – rpool/bpool), jen datové pooly. Obnova ze snapshotu nikdy nevytvoří soubor se zvláštními právy ke spouštění a převod vlastníků nenásleduje symbolické odkazy. Přísnější kontrola vstupů; obnova aplikace ze zálohy ověřuje paměť, jádra a port. Zkušební UPS jde zapnout jen na zkušebním NASu.
- **UPS:** sdílení UPS s dalšími zařízeními teď opravdu přijímá spojení ze sítě (dřív jen z NASu samotného). Neplatné nastavení ohlásí chybu místo tichého vypnutí hlídání. Heslo nesmí obsahovat znak #. Uložení nastavení během výpadku proudu už nezruší plánované vypnutí.
- **iSCSI:** po importu poolu pod jiným názvem jdou iSCSI disky s ním; obnova nastavení nevytvoří zdvojené cíle; zakázal se starý obnovovací nástroj, který mohl cíle smazat; disky se při vypínání uvolní i po chybě jednoho z nich.
- **Obnova nastavení:** sdílené složky si zachovají oprávnění pro skupiny (dřív se ztratila a složka byla nepřístupná); správně se pozná nepovedená kvóta.
- **Aktualizace:** kontrola po aktualizaci zkouší i stránky Aktualizace, Restart, Historie akcí, Import poolu a další; při návratu na starší verzi nezkouší stránky, které ta ještě nemá. Aktualizace balíčku se už nezasekne na doinstalaci programů pro UPS či iSCSI.
- **Disky:** Vymazat disk zvládne i disk se starým LVM nebo softwarovým RAIDem; Připojit zpět (simulace poruchy) funguje i u poolu na oddílech.
- **Rozhraní:** chyba při vypnutí NASu se ukáže správně; opravené tvary „3 úlohy“ a „z disku“; doplněné anglické texty (stavy systému, síťový most pro Home Assistanta, obnova snapshotu Home Assistanta, import poolu, průvodce) a opravené překlady, které rozbíjely jiná slova.
- **Srozumitelnější texty:** místo „hlídka“ teď „kontrola po aktualizaci“ (průběh aktualizace, okno O Holbox NAS).
- **Angličtina:** doplněná chybějící mezera ve varování o tenkých iSCSI discích („117 GB free“).

## 1.28.3 (3.11.2026)
- **Angličtina:** varování, že tenké iSCSI disky můžou přerůst volné místo v poolu, je teď celé anglicky.

## 1.28.2 (3.11.2026)
- **Angličtina:** doplněný překlad karty Jádro a ZFS (Aktualizace), varování o tenkých iSCSI discích a nápověd u kvót.

## 1.28.1 (3.11.2026)
- **Angličtina:** doplněný překlad popisků šuplíků disků („Bay 1“ místo „Pozice 1“) a volby vypnutí na stránce UPS („after 3 min on battery“).

## 1.28.0 (3.11.2026)
- **iSCSI disky pro Windows (nová stránka v Sdílení):** síťový disk, který se ve Windows tváří jako vlastní disk (písmeno jednotky, NTFS) – pro hry, zálohovací programy nebo virtuální stroje.
- **Tenké přidělení (výchozí):** Windows vidí celou velikost, ale v poolu se zabírá jen to, co je na disku skutečně uložené; smazané soubory místo vrátí (TRIM). Na výběr je i plné přidělení (celá velikost se zarezervuje). Stránka ukazuje skutečně zabrané místo a varuje, když by tenké disky mohly přerůst volné místo v poolu.
- **Jeden disk = jeden počítač:** připojit se smí jen nastavený počítač (název počítače s Windows nebo celý IQN) s heslem CHAP – dva počítače na jednom disku by data rozbily.
- **Návod pro Windows:** krok za krokem (Iniciátor iSCSI, CHAP, Správa disků) s adresou, cílem a heslem ke zkopírování.
- **Správa disku:** disk jde **zvětšit**, změnit u něj počítač, vytvořit nové heslo CHAP, vypnout a smazat. Programy pro iSCSI se doinstalují při vytvoření prvního disku.
- **Pool a záloha nastavení:** pool se zapnutými iSCSI disky nejde odpojit ani smazat. Po importu poolu se jeho iSCSI disky samy zapnou; nastavení je v záloze nastavení (stejné IQN → Windows se po přeinstalaci NASu připojí bez změn).

## 1.27.1 (3.11.2026)
- **Výměna disku ve stejné šachtě:** v Úložišti → *Vyměnit…* je nové zaškrtávací políčko „Nový disk je ve stejné šachtě jako starý“. Nový disk převezme místo v pořadí šuplíků i popis pozice ve skříni (ukazuje se i v upozorněních). Funguje i u mrtvého disku, který už systém nevidí. Když políčko nezaškrtneš, má nový disk vlastní místo jako dosud.

## 1.27.0 (3.11.2026)
- **UPS (nová stránka v Systému):** NAS hlídá záložní zdroj a při výpadku proudu se včas **řádně vypne** – nejdřív Home Assistant, pak NAS.
- **Připojení:** **UPS na USB** (Eaton, APC, CyberPower, Tripp Lite, Powercom… i levné UPS s protokolem Megatec/Voltronic) – NAS ji sám najde; **UPS se síťovou kartou** (SNMP, např. Eaton Network-M2, APC NMC); nebo **UPS hlídaná jiným zařízením** (Synology, TrueNAS, Proxmox, jiný Holbox NAS – server NUT). Potřebné programy se doinstalují až při zapnutí.
- **Kdy vypnout:** po nastavené době na baterii (výchozí 3 min) nebo při slabé baterii (podle UPS, nebo podle vlastní hranice v %). Krátké výpadky NAS jen ohlásí.
- **Vypnutí výstupu UPS:** po vypnutí NASu → po návratu proudu se UPS zapne a s ní i NAS (v BIOSu je potřeba zapnout „po obnovení napájení“ – návod je na stránce).
- **Upozornění (zvoneček, Telegram, e-mail):** výpadek proudu, návrat proudu, slabá baterie, vypínání, ztráta spojení s UPS, opotřebovaná baterie, NAS znovu běží po výpadku.
- **Přehled:** dlaždice UPS (na síti / na baterii, nabití, výdrž) a při výpadku odpočet do vypnutí.
- **Sdílení UPS s dalšími zařízeními:** NAS jako server NUT – vypnou se i PC, Proxmox nebo Synology; seznam připojených zařízení. Rychlý test baterie a vypnutí pípání (pokud to UPS umí).
- **Záloha nastavení:** UPS je součástí zálohy a obnovy nastavení.

## 1.26.2 (2.11.2026)
- **Výměna síťové karty už NAS neodřízne od sítě:** kabelová karta, kterou NAS ještě nemá nastavenou (typicky nová USB síťová karta), dostane adresu z DHCP. NAS je dostupný a v Nastavení → Síť jde novou kartu nastavit (např. vrátit pevnou IP adresu). Dřív zůstal bez síťové adresy a opravit to šlo jen na konzoli.
- **Oprava – pevná IP adresa bez DNS:** po instalaci z ISO se statickou adresou NAS nepřeložil žádné jméno, takže nešly aktualizace systému ani instalace Home Assistanta. Jako DNS se teď použije brána; aktualizace to doplní i na už nainstalovaných NASech.
- **Oprava – obnova Home Assistanta na nové instalaci:** když záloha neobsahuje paměť UEFI virtuálního stroje, stroj dřív nenaběhl; teď dostane čistou paměť a nastartuje ze svého disku.

## 1.26.1 (2.11.2026)
- **Oprava – Odpojit pool a Smazat pool:** na poolu, kde běží virtuální stroj (Home Assistant), dřív odpojování začalo a zaseklo se – ZFS čekalo, až virtuální stroj uvolní svůj disk, a další pokus hlásil „pool export in progress“. Teď NAS nic nezačne a napíše, že je potřeba nejdřív vypnout virtuální stroj v Aplikacích.

## 1.26.0 (1.11.2026)
- **Pořadí šuplíků disků jde měnit:** v Úložišti disk chytíš myší a přetáhneš na jiné místo, na telefonu použiješ šipky ◀ ▶ pod šuplíkem. Přesouvá se v rámci své skupiny (RAIDZ, zrcadlo, náhradní, mimo pool). Stejné pořadí a čísla pozic ukazuje i Přehled.
- **Jen zobrazení:** mění se jen zobrazení – na ZFS ani na data to nemá vliv. Pořadí se pamatuje podle sériového čísla (platí i po přepojení kabelů) a je součástí zálohy nastavení (Názvy poolů, pozice disků a jazyk).

## 1.25.12 (1.11.2026)
- **Oprava:** kontrola zdraví disků (průvodce vytvořením poolu) padala s chybou 500, když byl v NASu skutečný disk mimo systém (u virtuálních disků se chyba neprojevila). Chybu odhalila nová kontrola po aktualizaci ve verzi 1.25.11 a aktualizaci proto sama vrátila.

## 1.25.11 (1.11.2026)
- **Kontrola po aktualizaci zkouší i stránky správy po přihlášení:** Přehled, Úložiště, Disky, Složky, Sdílení, Uživatelé, Snapshoty, Zálohování, Aplikace, Síť, Notifikace… Když nová verze sice naběhne, ale některá stránka hlásí chybu, NAS se sám vrátí na předchozí verzi. Dřív se kontrolovala jen úvodní stránka.
- **Bezpečné přihlášení kontroly:** kontrola se k NASu přihlašuje jednorázovým klíčem, který platí jen pár minut, jen z NASu samotného a jen pro čtení.
- **Konzole:** běžící verzi jde ověřit i ručně příkazem v konzoli.

# Říjen 2026 (28.–31. 10.) – první verze: pooly, sdílení, snapshoty, Home Assistant, dvoufázové přihlášení a bezpečné aktualizace

## 1.25.10 (31.10.2026)
- **Název nového poolu:** nový pool dostal název „Pool 4“ místo „Pool 2“, protože systémové pooly (rpool, bpool) si z doby před verzí 1.25.2 držely názvy Pool 2 a Pool 3. Názvy systémových poolů se teď mažou a nikdy se nepřidělují.

## 1.25.9 (31.10.2026)
- **Odebrání disku z poolu (Úložiště → u disku *Odebrat…*):** tam, kde to ZFS dovolí: **náhradní disk**, disk **ze zrcadla** (zůstane aspoň jeden zdravý; upozorní, když zrcadlo přijde o ochranu) a **samostatný disk ve stripe** – ZFS z něj data přestěhuje na ostatní disky (jen když pool neobsahuje RAIDZ a data se vejdou; průběh se ukazuje v Úložišti). Disk v RAIDZ ani poslední disk poolu odebrat nejde, jen vyměnit.
- **Systémové pooly:** správa nesahá na systémové pooly (rpool, bpool) ani u ostatních příkazů.

## 1.25.8 (31.10.2026)
- **Přeskupený Přehled:** dlaždice jen pro služby v jedné řadě (Zálohy, Snapshoty, Aktualizace, Home Assistant, Notifikace); **Úložiště** jako jedna sekce – vlevo pooly (zaplnění, volno, ochrana), vpravo disky (šuplíky, počet, chyby, nejvyšší teplota) a odkaz na Využití místa. Zmizely zdvojené dlaždice Místo a Disky.

## 1.25.7 (31.10.2026)
- **Postranní menu ve skupinách:** skupiny s nadpisy podle toho, jak se NAS nastavuje: **Přehled · Úložiště** (Úložiště a disky, Složky, Využití místa) **· Sdílení** (Sdílené složky, Uživatelé, File Browser) **· Ochrana dat** (Snapshoty, Zálohování) **· Aplikace · Systém** (Notifikace, Aktualizace, Historie akcí, Nastavení).

## 1.25.6 (31.10.2026)
- **Pool bez ochrany:** pool z jediného disku nebo stripe má v Úložišti oranžový štítek **bez ochrany** a na Přehledu nenápadný řádek „Pool … nemá ochranu – výpadek disku = ztráta dat“. U poolů se zrcadlem nebo RAIDZ se nic neukazuje.

## 1.25.5 (31.10.2026)
- **Síť:** pevná adresa bez vyplněného DNS teď jako DNS použije bránu (router). Dřív NAS nepřeložil žádné jméno – neprošly aktualizace Debianu ani upozornění na Telegram a e-mail.

## 1.25.4 (31.10.2026)
- **Instalace z ISO:** na konci instalace se ukáže okno *Instalace Holbox NAS je hotová* – vyjmi flash disk, NAS se ještě 2× restartuje kvůli přesunu systému na ZFS. První start (přesun na ZFS) proběhne celý v úvodní obrazovce Holbox NAS s textem pod logem („Připravuji systém na ZFS…“, „Hotovo – restartuji…“), bez výpisů v terminálu.
- **Grafická nabídka GRUB:** funguje i se systémem na ZFS.
- **Obnova Home Assistanta ze zálohy:** zapíše i povolení pro síťový most; bez mostu ukáže stránka Aplikace tlačítko *Připravit síť (most)* a spuštění hlásí srozumitelnou chybu místo pádu.

## 1.25.3 (31.10.2026)
- **Oprava 1.25.2:** stránky s pooly (Úložiště, Přehled, Využití místa, Složky, Uživatelé…) hlásily chybu „nepovolený příkaz“. Systémové pooly se teď rozpoznávají jiným způsobem.

## 1.25.2 (31.10.2026)
- **Systém na ZFS:** systémové pooly **rpool** a **bpool** se už neukazují mezi datovými pooly (Úložiště, Přehled, Využití místa, Složky) – nedá se s nimi omylem nic udělat. Názvy rpool a bpool nejdou použít pro nový ani importovaný pool.

## 1.25.1 (31.10.2026)
- **Záloha nastavení obsahuje i aplikace (Home Assistant):** nastavení virtuálního stroje (RAM, CPU, MAC adresa, port) a jeho paměť UEFI. Disk Home Assistanta je v poolu.
- **Obnova aplikací:** obnova ze zálohy má novou část **Aplikace** – po přeinstalaci NASu a importu poolu se Home Assistant znovu zaregistruje, doinstalují se programy pro virtualizaci a spustí se ze svého původního disku (se všemi daty a nastavením). Bez síťového mostu ho připraví a v Aplikacích pak stačí most vytvořit a Home Assistanta spustit.

## 1.25.0 (31.10.2026)
- **Systém na ZFS (nové instalační ISO):** instalace rozdělí disk tak, že se systém při prvním startu sám přestěhuje do ZFS – `rpool` (systém) a `bpool` (zavaděč, jádra) – a restartuje se. V GRUBu zůstává *záchranný start* z dočasného instalačního systému.
- **Stavy systému (jen systém na ZFS):** před každou instalací balíčků (Holbox NAS i Debian, včetně automatických bezpečnostních aktualizací) se uloží stav celého systému – zabere jen změněná data, drží se posledních 10. Při startu jsou v nabídce *Holbox NAS – předchozí stavy systému*.
- **Automatický návrat celého systému:** před restartem po aktualizaci je výchozím startem stav před aktualizací a nový systém se zkusí jen jednou. Když nenaběhne (pád, nebo zatuhnutí a vypnutí), další start použije předchozí stav, NAS v něm zůstane a dá vědět do zvonečku.
- **Karta Stavy systému (Aktualizace):** seznam stavů, *Uložit stav teď*, *Vrátit systém do tohoto stavu* (restart, stav se ponechá). Data v poolech se nikdy nevracejí.
- **Oprava – zkušební start nového jádra:** výchozí jádro se z nastavení GRUBu četlo špatně a naplánovaný jednorázový start se mohl smazat.
- **Stávající instalace na ext4:** fungují beze změny (stavy systému přinese až instalace z nového ISO).

## 1.24.0 (31.10.2026)
- **Kontrola po aktualizaci:** před každou aktualizací si NAS uloží běžící verzi Holbox NAS. Po instalaci ověří, že nová verze naběhla (služby, web přímo i přes HTTPS). Když do 2 minut nenaběhne, **sám se vrátí na předchozí verzi** a dá vědět do zvonečku, na Telegram a e-mailem. Nepovedená verze se pak k návratu nenabízí.
- **Nová karta Návrat zpět (Aktualizace):** uložené verze (poslední 3) s tlačítkem *Vrátit na tuto verzi*, výsledek poslední aktualizace a **zálohy nastavení před aktualizací** (posledních 5, vznikají automaticky, ke stažení).
- **Konzole NASu:** příkaz `holbox-nas-rollback` (předchozí verze), `holbox-nas-rollback 1.23.1` nebo `holbox-nas-rollback list` – když nejde otevřít web.
- **Co se vrací:** jen program Holbox NAS; data v poolech ani nastavení se nemění. Jádro a ZFS dál hlídá zkušební start nového jádra.

## 1.23.1 (31.10.2026)
- **Okno ⓘ O Holbox NAS:** aktualizovaný přehled toho, co je hotové (nově Přehled, Instalace, skupiny a kvóty, e-mail, české hlášky ZFS) a co ještě ne (ochrana poolu bez zrcadla, zálohy mimo dům, UPS, návrat systému, iSCSI, aplikace Docker, zveřejnění).

## 1.23.0 (31.10.2026)
- **Skupiny uživatelů (Uživatelé → + Nová skupina):** např. *Rodiče*, *Děti*. U sdílené složky (Jen vybraní) nastavíš oprávnění pro celou skupinu – nový člen ho dostane automaticky. Má-li uživatel přístup sám i přes skupinu, platí vyšší oprávnění. Přejmenování skupiny se promítne do oprávnění.
- **Kvóty na uživatele:** u uživatele (Upravit) nastavíš, kolik smí zabrat v každé sdílené složce (např. `100G`). Na stránce Uživatelé je u každého vidět využito / kvóta s barevným pruhem. Po vyčerpání kvóty Windows hlásí „málo místa na disku“, ostatní zapisují dál.
- **Vlastník souborů:** složka s první kvótou přejde na režim „soubory patří autorovi“ (kvóta ZFS počítá podle vlastníka); práva se jednorázově převedou na pozadí a ostatní uživatelé mají k souborům přístup dál přes společnou skupinu. Složky bez kvót fungují beze změny.
- **Dialog uživatele:** uživatel v něm vidí a nastavuje i své skupiny; smazání uživatele ho odebere ze skupin a zruší jeho kvóty.
- **Záloha nastavení:** skupiny a kvóty jsou v záloze nastavení (část Uživatelé pro sdílení).

## 1.22.4 (31.10.2026)
- **Hlášky ZFS česky:** v Úložišti se česky zobrazuje stav poolu a doporučený postup (např. poškozená data, chybějící, vadný nebo odpojený disk, probíhající dopočítávání disku, nové funkce ZFS), poslední kontrola dat s českým datem („kontrola dat (scrub) 31.10.2026 14:17 – opraveno nic, trvala 00:00:27, chyb: 0“) a chyby dat. Česky je i import poolu a upozornění na dokončenou kontrolu (Telegram, e-mail). V angličtině zůstává původní text ZFS.

## 1.22.3 (31.10.2026)
- **Přehled:** dlaždice **Notifikace** ukazuje zvlášť **Telegram** a **E-mail** – každý se zelenou tečkou a štítkem ZAP, nebo šedě VYP; pod nimi počet nepřečtených upozornění.

## 1.22.2 (31.10.2026)
- **Notifikace → Telegram:** sjednoceno s e-mailem – hlavní tlačítko **Uložit a poslat zkušební zprávu**, samotné *Uložit* je méně výrazné vedle něj.

## 1.22.1 (31.10.2026)
- **Notifikace → E-mail:** hlavní (modré) tlačítko je teď **Uložit a poslat zkušební e-mail**, samotné *Uložit* je méně výrazné vedle něj (jen pro pozdější změny bez zkušebního e-mailu).

## 1.22.0 (31.10.2026)
- **Upozornění e-mailem (Notifikace → nová karta *E-mail*):** Gmail, Seznam.cz nebo vlastní SMTP server; posílá se totéž co do Telegramu (volba Jen chyby / Chyby a varování / Vše) a opakování do 10 minut se nesčítá do dalších e-mailů.
- **Průvodce heslem aplikace Google:** tlačítko i QR kód vedou rovnou na *Hesla aplikací* (myaccount.google.com/apppasswords), návod ve 3 krocích, tlačítko *Vložit* ze schránky a kontrola, že heslo má 16 písmen (mezery nevadí). Když Google stránku nenabízí, je k dispozici odkaz na zapnutí dvoufázového ověření.
- **E-maily v HTML:** ve stejném stylu jako upozornění z Proxmoxu – modrý pruh s logem Holbox NAS a názvem NASu, nadpis v barvě závažnosti, čas a tlačítko *Otevřít správu NASu*.
- **Srozumitelné chyby:** *Uložit a poslat zkušební e-mail* hlásí srozumitelné chyby (např. když Gmail nepřijme běžné heslo místo hesla aplikace).
- **Záloha nastavení a Přehled:** e-mail je i v záloze nastavení (nová část při obnově) a na Přehledu (dlaždice Notifikace).

## 1.21.0 (31.10.2026)
- **Pozice disku ve skříni:** v Úložišti (tabulka Disky v NASu → sloupec *Pozice ve skříni*) si ke každému disku napíšeš, kde fyzicky je (např. „horní šachta vlevo“). Pamatuje se podle sériového čísla, takže platí i po přepojení kabelů.
- **Kde se pozice ukazuje:** v šuplících (Úložiště i Přehled), ve stromu poolu a hlavně v **upozorněních při poruše** (zvoneček a Telegram), např. „Pool 1: disk sdb · WD-WCC4E1234567 · horní šachta vlevo – vadný“. I když disk úplně odumře a systém ho přestane vidět, ZFS ho pozná podle názvu a pozice se ukáže.
- **Záloha nastavení:** pozice disků se ukládají i do zálohy nastavení (část Názvy poolů, pozice disků a jazyk).

## 1.20.3 (31.10.2026)
- **Stránka Aktualizace:** **Průběh** je hned pod kartami Holbox NAS / Systém Debian, **Co je nového** je vedle karty **Jádro a ZFS** (posouvá se uvnitř) a okno údržby až pod nimi.
- **Co je nového:** **tučné** texty se už zobrazují správně (dřív s hvězdičkami).

## 1.20.2 (31.10.2026)
- **Přepínač světlého a tmavého režimu:** má novou, větší ikonu – v tmavém režimu **slunce**, ve světlém **měsíc** (dřív znak ◐, který se zobrazoval jen jako malá tečka).
- **Okno ⓘ O Holbox NAS:** název oblasti je u každého bodu tučně (např. **Úložiště ZFS:**).

## 1.20.1 (31.10.2026)
- **Nové tlačítko ⓘ O Holbox NAS v horní liště (vedle zvonečku):** na čem NAS běží (Debian, jádro, ZFS, Samba, Python… – verze přímo z NASu), v čem je vytvořený, **co umí** a **co ještě není hotové**. Přehled se doplňuje s každou novou funkcí. Dlaždice O Holbox NAS v Nastavení zmizela.

## 1.20.0 (31.10.2026)
- **Dvoufázové ověření (2FA):** v **Nastavení → Dvoufázové ověření** naskenuješ QR kód do aplikace Google Authenticator (nebo Microsoft Authenticator, Aegis, 2FAS…) a při přihlášení pak kromě hesla zadáváš 6místný kód z mobilu. K dispozici je volba **Důvěřovat tomuto zařízení 30 dní** a 10 jednorázových **záchranných kódů** pro případ ztráty mobilu (přihlášení záchranným kódem ohlásí zvoneček); vypnout jde z konzole NASu příkazem `holbox-nas-2fa-off`.
- **Ochrana proti hádání hesla:** po 5 neúspěšných pokusech (heslo i kód) během 15 minut se přihlašování z dané adresy na 15 minut zablokuje a přijde upozornění do zvonečku a na Telegram (dřív jen na 1 minutu a bez upozornění).
- **Historie a záloha:** Historie akcí zapisuje i kroky dvoufázového ověření; záloha nastavení přenáší 2FA spolu s účtem správce.

## 1.19.0 (31.10.2026)
- **HTTPS bez varování prohlížeče:** NAS má vlastní certifikační autoritu. V **Nastavení → HTTPS certifikát** si stáhneš její certifikát, nainstaluješ ho do počítače či mobilu (návod pro Windows, macOS, iPhone, Android, Firefox a Linux) a přepneš NAS na nový certifikát – prohlížeč pak už nehlásí „Nezabezpečeno“.
- **Omezená autorita:** smí podepsat jen adresy v domácí síti (soukromé IP adresy, název NASu, .local/.lan/.home.arpa/.internal) – ani při odcizení klíče tak nemůže podvrhnout jiné weby.
- **Automatická obnova certifikátu:** certifikát webu se obnovuje sám (kontrola každou hodinu) – po změně názvu nebo IP adresy NASu a 30 dní před koncem platnosti.
- **Záloha nastavení:** obsahuje i autoritu – po přeinstalaci a obnově jí tvá zařízení dál věří.
- **Nové a stávající instalace:** nová instalace dostane certifikát od autority rovnou; stávající NAS zůstane na starém certifikátu, dokud ho v Nastavení nepřepneš.

## 1.18.7 (31.10.2026)
- **Oprava:** stránka Snapshoty ukazovala i snapshoty disku Home Assistanta (virtuální disk, ne složka) a **Procházet / obnovit** u nich končilo chybou HTTP 500. Tyto snapshoty se teď spravují jen na stránce Aplikace (tam je i bezpečný návrat, který Home Assistanta nejdřív vypne).

## 1.18.6 (30.10.2026)
- **Přehled:** dlaždice **Home Assistant** (v barvě Home Assistanta) se ukazuje, jen když Home Assistant běží (nebo právě startuje či se vypíná); vypnutý Home Assistant v přehledu nepřekáží. Když se ho nepodaří spustit, upozorní na to souhrn nahoře.

## 1.18.5 (30.10.2026)
- **Oprava:** po srovnání hodin NASu (1.18.4) mohl na stránce Aplikace zůstat viset průběh starého restartu Home Assistanta. Záznamy o akcích „z budoucnosti“ nebo starší než 15 minut se ignorují.

## 1.18.4 (30.10.2026)
- **Home Assistant:** NAS sám pozná, na jakém portu běží jeho webové rozhraní (8123, 80, 443…) – po změně portu v Home Assistantu se průběh restartu už nezasekne a tlačítko Otevřít vede na správnou adresu.
- **Upozornění po instalaci:** „Home Assistant se po instalaci připravuje“ zmizí, jakmile Home Assistant odpovídá.
- **Přesný čas:** NAS nově synchronizuje hodiny přes internet – instalace z ISO to neuměla a hodiny se mohly rozcházet (zálohy, snapshoty i okno údržby by běžely v jiný čas).
- **Časové údaje ve webu:** doba běhu, „před X min“ i odpočty počítají s hodinami NASu, i když má počítač s prohlížečem jiný čas.

## 1.18.3 (30.10.2026)
- **Home Assistant:** po kliknutí na **Restartovat / Vypnout / Spustit** se místo tlačítek ukáže průběh po krocích (řádné vypnutí → spuštění virtuálního stroje → start systému → start Home Assistanta) s ukazatelem a časem; tlačítka mezitím nejdou stisknout. Hotovo je, až webové rozhraní Home Assistanta opravdu odpovídá.
- **Změna paměti, jader nebo USB:** po uložení se NAS zeptá, zda Home Assistanta hned restartovat; dokud změna neplatí, ukazuje se upozornění s tlačítkem **Restartovat teď**.

## 1.18.2 (30.10.2026)
- **Oprava:** během instalace Home Assistanta ukazovala stránka Aplikace tlačítko Spustit – po kliknutí se virtuální stroj (ještě bez disku) dokola pokoušel naběhnout a zvoneček se plnil upozorněními. Teď se do konce instalace ukazuje jen průběh a spustit nejde; pád virtuálního stroje hlásí zvoneček nejvýš jednou za 30 minut a po 5 neúspěšných pokusech za 10 minut to NAS vzdá.

## 1.18.1 (30.10.2026)
- **Paměť pro virtuální stroj:** když běží virtuální stroj (Home Assistant), NAS automaticky omezí mezipaměť ZFS, aby virtuální stroj i NAS měly dost paměti (RAM − paměť virtuálního stroje − 1,5 GB). Po odinstalaci se vrátí výchozí stav.

## 1.18.0 (30.10.2026)
- **Nová stránka Aplikace s Home Assistantem:** instalace na pár kliknutí – NAS nejdřív zkontroluje podporu virtualizace v procesoru, paměť, místo a síť; jedním tlačítkem připraví síťový most (Home Assistant dostane vlastní IP adresu, NAS si nechá svou; s 90sekundovou pojistkou), stáhne oficiální Home Assistant OS (ověří kontrolní součet), vytvoří disk na poolu a spustí ho. Průběh instalace se ukazuje krok za krokem.
- **Běžící Home Assistant:** adresa a tlačítko Otevřít, procesor, paměť, disk, USB zařízení (klíčenky Zigbee/Z-Wave), restart / vypnutí (řádně přes agenta v Home Assistantu), nastavení paměti, jader, USB a automatického spouštění, odinstalace.
- **Snapshoty disku Home Assistanta:** každou noc ve 3:15 (uchovávají se 7 dní) i ručně, návrat celého systému jedním kliknutím; **složka pro zálohy Home Assistanta** na NASu (účet a údaje pro „Síťové úložiště“ v Home Assistantu připraví NAS sám).
- **Přehled:** dlaždice Home Assistant a upozornění, když se ho nepodaří spustit; upozornění na pád virtuálního stroje ve zvonečku.
- **Oprava:** disky virtuálních strojů se už neukazují mezi fyzickými disky NASu.

## 1.17.0 (30.10.2026)
- **Nový Přehled:** nahoře jeden souhrn – „Vše v pořádku“, nebo seznam toho, co vyžaduje pozornost (vadný disk, SMART, pool, neúspěšná záloha, zablokovaný restart, nová verze…); každá položka vede na správnou stránku. Pod ním dlaždice **Místo, Disky (i nejvyšší teplota), Zálohy, Snapshoty, Aktualizace, Notifikace**, pak pooly, šuplíky disků, výkon (CPU, RAM, síť, disky – kompaktní grafy) a sbalitelná sekce „Systém a služby“. Funguje i na mobilu.

## 1.16.1 (30.10.2026)
- **Žádné uspávání:** NAS se už nikdy sám neuspí – ani po **zavření víka**, ani tlačítkem uspání (důležité, když NAS běží na přenosném počítači).
- **Konzole bez chybových hlášek firmwaru:** na monitoru NASu se hlášky firmwaru/BIOSu typu „ACPI Error“ nezobrazují, ukazují se jen kritické; všechny dál zůstávají v systémovém deníku.

## 1.16.0 (30.10.2026)
- **Rozšířit pool… (Úložiště, u každého poolu):** tři způsoby – **přidat disk do RAIDZ** (ZFS 2.3, po jednom disku, stejná ochrana, průběh u poolu), **přidat skupinu disků** (zrcadlo / RAIDZ – místo se sečte) a **přidat náhradní disk**. Okno ukáže, kolik místa přibude, a varuje před nástrahami: větší disk se využije jen do velikosti nejmenšího, nová skupina může mít slabší ochranu a disk bez ochrany do chráněného poolu nepustí. Přidané disky z poolu odebrat nejde.
- **Skutečná ochrana:** pool složený z různých skupin (např. RAIDZ1 + zrcadlo) ukazuje skutečnou ochranu („přežije výpadek 1 disku v každé skupině“).

## 1.15.2 (30.10.2026)
- **Záloha nastavení (Nastavení → Záloha nastavení):** obsahuje a umí obnovit i **Telegram** (bot, chat, co posílat) a **okno údržby** (automatický restart). Náhled obnovy je ukazuje; po přeinstalaci NASu tak jde vrátit celé nastavení najednou.

## 1.15.1 (30.10.2026)
- **Kontrola nových verzí:** NAS každou hodinu sám na pozadí zkontroluje nové verze Holbox NAS i systému Debian (nic neinstaluje). Stránka Aktualizace tak ukazuje čerstvý stav a o nové verzi Holbox NAS dá vědět zvoneček (jednou pro každou verzi; do Telegramu jen při volbě „Vše“).

## 1.15.0 (30.10.2026)
- **Jen jeden kanál aktualizací:** stabilní a testovací verze se už nerozlišují, všechny NASy dostávají stejnou, nejnovější verzi. Volba kanálu ze stránky Aktualizace zmizela; NAS dřív přepnutý na testovací kanál se při této aktualizaci přepne sám.
- **Simulace poruchy:** tlačítko „Odpojit (simulace poruchy)“ v Úložišti je jen na zkušebním NASu.

## 1.14.1 (30.10.2026)
- **Oprava:** přepnutí kanálu aktualizací (stabilní / testovací) nebo „Zkontrolovat aktualizace“ selhalo s hláškou, že nejde získat zámek seznamu balíčků, když zrovna běžela automatická kontrola systému (typicky chvíli po startu). NAS teď počká, až doběhne (až 2,5 min), a když se seznam verzí přesto nenačte, řekne to – dřív chybu při přepnutí kanálu zamlčel a nabízel starou verzi.

## 1.14.0 (30.10.2026)
- **Notifikace jen přes Telegram:** ntfy je odstraněno. Stránka Notifikace má nový vzhled: tři kroky (bot → chat → upozornění) se stavem u každého, přepínač zapnutí, volba, co posílat, v podobě dlaždic a **náhled zpráv** tak, jak přijdou do Telegramu (podle zvolené úrovně). Hotové kroky jsou sbalené, „Změnit“ je rozbalí.

## 1.13.2 (30.10.2026)
- **Vymazání disku se starými oddíly:** disk se starými oddíly (např. z Windows nebo jiného Linuxu) nebyl „volný“, tlačítko Vytvořit pool zůstalo šedé a disk nešlo uvolnit. V Úložiště a disky je u něj teď **Vymazat…** (pro potvrzení je třeba napsat název disku, např. sdb); připojený nebo systémový disk smazat nejde.

## 1.13.1 (30.10.2026)
- **Oprava:** když se nenačte modul ZFS (typicky na PC se zapnutým **Secure Bootem**, který nepodepsaný modul zablokuje), stránka Přehled hlásila jen „HTTP 500“. Teď se zobrazí a na Přehledu je jasné upozornění, co s tím (vypnout Secure Boot v UEFI/BIOSu a restartovat).

## 1.13.0 (29.10.2026)
- **Nová stránka Notifikace v postranní liště:** ntfy (přesunuto z Nastavení) a nově **Telegram** – vlastní bot přes @BotFather (QR kód), vložit token, napsat botovi a kliknout na „Najít můj chat“ – NAS si chat doplní sám; zkušební zpráva, volba, co posílat. Upozornění chodí do všech zapnutých kanálů (na pozadí, s opakováním).

## 1.12.1 (29.10.2026)
- **Oprava:** na NASu nainstalovaném z ISO nešlo odeslat upozornění do mobilu (chyba ověření certifikátu) – chyběl seznam důvěryhodných certifikačních autorit. Ten je teď povinnou součástí Holbox NAS i instalačního ISO.

## 1.12.0 (29.10.2026)
- **Upozornění do mobilu (ntfy) – Nastavení → Upozornění do mobilu:** upozornění ze zvonečku (vadný disk, SMART, pool, zálohy, jádro/ZFS…) přijdou i do telefonu přes bezplatnou aplikaci ntfy, bez registrace a bez e-mailu. QR kódy pro stažení aplikace (Android / iPhone) a QR kód pro odběr kanálu tohoto NASu; náhodný tajný kanál (jde vygenerovat nový), volba, co posílat (jen chyby / chyby a varování / vše), zkušební zpráva. Výchozí je veřejný server ntfy.sh (nezávislý na čemkoli doma), volitelně vlastní server ntfy s tokenem. Odesílá se na pozadí s opakováním, výpadek internetu NAS nezdrží.

## 1.11.1 (29.10.2026)
- **Nápověda:** rozbalená nápověda (např. „Co znamenají údaje o discích“) se už sama nezavře při automatickém obnovení stránky.

## 1.11.0 (29.10.2026)
- **Pravidelné SMART testy a hlídání disků:** krátký test každou středu ve 2:00, dlouhý první sobotu v měsíci ve 3:00 (mimo kontrolu dat a TRIM). Hlídá celkový stav disku, přemapované / nečitelné / neopravitelné sektory, nové chyby přenosu (kabel), teplotu (65 °C) a výsledky testů – problémy hlásí zvoneček. Spící disky nebudí.
- **Úložiště → tabulka disků:** sloupec **SMART** (OK / POZOR / CHYBA / běžící test + barevně teplota) a po kliknutí podrobnosti: teplota, hodiny provozu, sektory, chyby přenosu, poslední test, u HDD **třída disku a provoz vůči orientační životnosti**, u SSD **opotřebení** (NVMe i SATA); tlačítka pro ruční krátký / dlouhý test. Funguje pro HDD, SATA/SAS SSD i NVMe; virtuální disky bez SMART se zobrazí jako „–“ bez chyby.

## 1.10.9 (29.10.2026)
- **Konzole bez zbytečných chybových hlášek:** při instalaci aktualizace ani při startu se už na konzoli NASu nevypisuje chyba nepotřebné systémové součásti (je vypnutá) a instalace načítá nastavení služeb jen jednou.

## 1.10.8 (29.10.2026)
- **Aktualizace:** tlačítko „Aktualizovat vše“ se mění podle stavu – zelené „✓ Vše aktuální“, nebo oranžové s počtem čekajících aktualizací. Text pod ním vysvětluje automatické aktualizace a okno údržby.

## 1.10.7 (29.10.2026)
- **Automatický restart v okně údržby (Aktualizace → Automatický restart):** bezpečnostní aktualizace se instalují samy a NAS se po novém jádře nebo systémových aktualizacích restartuje sám – výchozí je neděle 4:00, dny a čas jdou nastavit a funkci lze vypnout. Restartuje jen tehdy, když je to potřeba a bezpečné: funkční jádro se ZFS, pooly v pořádku, neběží kontrola dat, záloha, aktualizace ani sestavování modulu, nikdo nemá na sdílení otevřené soubory, NAS běží aspoň hodinu a nejvýš jednou za 20 h. Jinak čeká (okno trvá 3 h). Po restartu přijde potvrzení do zvonečku.
- **Nové jádro se jen vyzkouší:** výchozí v GRUB je vždy ověřené jádro se ZFS; nové se spustí na jeden start a výchozím se stane, až naběhne s funkčním ZFS. Když spadne (po pádu se samo restartuje), NAS naběhne zpět na ověřené jádro a vadné už nezkouší. Platí pro automatický restart i tlačítko ⏻.
- **Oprava:** tlačítka „Zkusit znovu sestavit modul ZFS“ a „Restartovat NAS…“ na stránce Aktualizace nereagovala.

## 1.10.6 (29.10.2026)
- **Pooly se připojí vždy – i po výpadku proudu:** když nové jádro nemá modul ZFS a nejde ho sestavit, NAS nastaví GRUB tak, aby dál startoval poslední funkční jádro (a to se automatickým čištěním nesmaže). Jakmile se modul sestaví, přepne se na nové jádro sám. Restart je v takovém stavu bezpečný a povolený; zablokovaný je jen tehdy, když modul ZFS nemá žádné jádro.
- **Pojistka při startu:** před připojením poolů NAS ověří modul ZFS; když chybí, sestaví ho hned při startu. Když nejde ani to, po startu se jednou restartuje do funkčního jádra. NAS se nikdy nezasekne – v nejhorším případě naběhne bez poolů, web funguje a zvoneček řekne proč. Data na discích zůstávají v pořádku.
- **Sestavení modulu:** opakuje se po každé aktualizaci a po každém startu; poradí si i s modulem, který systém vede jako nainstalovaný, ale jeho soubor chybí.

## 1.10.5 (29.10.2026)
- **Restart a vypnutí NASu (tlačítko ⏻ v horní liště):** před akcí NAS zkontroluje stav. Když nové jádro nemá sestavený modul ZFS (po startu by se nepřipojily pooly), je restart i vypnutí **zablokované** a nabídne se **Zkusit znovu sestavit modul ZFS**; blokuje i běžící aktualizace. Upozorní na běžící kontrolu dat, dopočítávání disku a zálohy. Po restartu se stránka sama znovu načte.
- **Aktualizace → Jádro a ZFS:** tlačítko pro opakované sestavení modulu ZFS a při čekajícím novém jádru tlačítko Restartovat.
- **Ikona systémového disku:** nahoře SYSTEM, dole název NASu.

## 1.10.4 (29.10.2026)
- **Oprava:** po přejmenování NASu (v průvodci nebo v Nastavení → Síť) hlásil další krok „Failed to fetch“ – NAS si vyměnil HTTPS certifikát a prohlížeč pak odmítal požadavky otevřené stránky. Certifikát se už při změně názvu ani sítě nevyměňuje.

## 1.10.3 (29.10.2026)
- **Úložiště:** **simulace poruchy** (Odpojit disk) je jen na testovacím kanálu aktualizací – na stabilním se tlačítko nezobrazuje a NAS odpojení odmítne. Připojit zpět dříve odpojený disk jde vždy.

## 1.10.2 (29.10.2026)
- **Oprava průvodce prvním spuštěním:** psaní do polí po sekundě přestalo fungovat – na pozadí se otevíral skrytý přihlašovací formulář a bral si kurzor (kontrola aktivity disků běžela i v průvodci).

## 1.10.1 (29.10.2026)
- **Průvodce prvním spuštěním:** kurzor je rovnou v prvním nevyplněném poli (u účtu správce v hesle), Enter přejde na další pole a v posledním potvrdí krok.

## 1.10.0 (29.10.2026)
- **Průvodce prvním spuštěním:** na čerstvě nainstalovaném NASu se místo přihlášení otevře průvodce – jazyk, účet správce (vlastní jméno a heslo, žádné náhodné heslo v souboru), název NASu, úložiště (vytvoření poolu s doporučeným rozložením nebo import poolu z předchozí instalace), první sdílená složka s uživatelem a automatickými snapshoty a shrnutí s adresami pro připojení a doporučeními (pevná IP adresa, záloha). Při přeinstalaci jde rovnou obnovit zálohu nastavení. První účet jde založit jen z domácí sítě. Stávajících NASů se to netýká.
- **Instalace:** konfigurační soubory NASu vždy patří správci systému.

## 1.9.0 (29.10.2026)
- **Bezpečnost – web už neběží s plnými právy:** webová správa běží pod vlastním uživatelem bez práv měnit systém; operace, které plná práva potřebují, provádí malý pomocný program jen z pevného seznamu a každý parametr ověří (např. nejde smazat systémový disk, sdílet kořen systému nebo spustit cizí příkaz). Tajné klíče (HTTPS, zálohy) jsou mimo dosah webu.
- **Historie akcí (nová stránka):** kdo, kdy a odkud co změnil – přihlášení (i neúspěšná), pooly, disky, složky, sdílení, uživatelé, snapshoty, zálohy, síť, aktualizace; hledání, filtr odmítnutých akcí, export do CSV.
- **Kanál aktualizací:** stabilní (ověřené verze) / testovací (nové verze hned) – volba v Aktualizace.
- **Hlídání jádra a ZFS:** po každé instalaci balíčků (i automatických bezpečnostních) se ověří, že nové jádro má sestavený modul ZFS; když chybí, NAS ho zkusí sestavit, a jinak varuje „NErestartuj“ (pooly by se po restartu nepřipojily). Před aktualizací se doinstalují hlavičky jádra.
- **Oprava:** záloha nastavení teď opravdu obsahuje hesla pro sdílení (dříve se ukládala prázdná databáze) a obnova je spolehlivě vrátí.

## 1.8.0 (29.10.2026)
- **Import poolu:** Úložiště → *Importovat pool* – připojí pool z disků po přeinstalaci, z jiného NASu nebo USB disk se zálohou (i pod jiným názvem). Objeví se upozornění „Nalezen pool k importu“ a disky takového poolu jsou chráněné proti nechtěnému vymazání.
- **Odpojit pool:** bezpečné odpojení (přenos disků, odpojení USB disku se zálohou); data zůstanou.
- **Centrum upozornění (zvoneček v liště):** chyby disků a dat, změny stavu poolů, zaplnění 80/90/95 %, výsledky kontrol dat a záloh. Přebírá i události hlášené ZFS.
- **Průběh kontroly dat a dopočítávání:** kontrola dat (scrub) a dopočítávání disku (resilver) ukazují procenta a zbývající čas; zobrazuje se i automatická měsíční kontrola.
- **Zálohování (nová stránka):** úlohy na jiný pool v NASu (USB disk), na jiný NAS se ZFS přes SSH (verze a přírůstky) nebo přes rsync na libovolný server; plán denně / týdně / ručně, počet verzí, test spojení, záznam průběhu, upozornění při chybě.
- **Uživatelé (nová stránka):** víc účtů pro sdílení, zakázání účtu, hesla; u sdílené složky volba *všichni uživatelé* nebo *jen vybraní* s právem jen čtení / čtení i zápis.
- **Záloha nastavení:** obsahuje i uživatele, zálohovací úlohy a klíč pro zálohy.

## 1.7.6 (29.10.2026)
- **Obnovit ze zálohy (Nastavení → Záloha nastavení):** nahraješ stažený soubor, uvidíš, co obsahuje (z jakého NASu, kdy, pooly, sdílení), a vybereš, co obnovit: účet správce, názvy poolů a jazyk, sdílené složky, plány snapshotů, heslo pro sdílení. Síť ze zálohy se jen předvyplní do formuláře Síť (uložíš ji ručně, s 90sekundovou pojistkou).

## 1.7.5 (29.10.2026)
- **Úložiště a disky:** rámeček systémového disku je nadepsaný jen „SYSTEM“ (česky i anglicky).

## 1.7.4 (29.10.2026)
- **Záloha nastavení (Nastavení):** stažení konfigurace NASu do počítače (`.tar.gz` – účet správce, názvy poolů, sdílené složky, plány snapshotů, síť, heslo pro sdílení a přehled poolů a složek). Data v poolech v záloze nejsou.

## 1.7.3 (28.10.2026)
- **Úložiště:** u rámečku Systém je jen „Holbox NAS“.

## 1.7.2 (28.10.2026)
- **Přehled:** systémový disk je v řádku Disky úplně vpravo, datové disky zleva od Pozice 1.

## 1.7.1 (28.10.2026)
- **Barevné rámečky šuplíků podle stavu disku (Přehled i Úložiště):** **zelený** = v poolu, OK; **červený (pulzuje)** = jakákoli chyba (odpojený, degradovaný, vadný, chyby čtení, zápisu nebo kontrolního součtu); **žlutý** = volný disk mimo pool; šedý = systém. Při práci se rámeček rozzáří svou barvou.

## 1.7.0 (28.10.2026)
- **Pracující disk je výraznější:** kromě blikající LED se rozzáří i rámeček šuplíku (Přehled i Úložiště a disky).
- **Stav OK:** stav „V pořádku“ je přejmenovaný na **OK** (česky i anglicky), v horní liště „Vše OK“.

## 1.6.9 (28.10.2026)
- **Přejmenování:** File Station se jmenuje **File Browser** (menu i nadpis).

## 1.6.8 (28.10.2026)
- **Přehled:** u karty Disky je odstraněný popisek o blikání LED.

## 1.6.7 (28.10.2026)
- **Obnovení stránky:** po **každé** dokončené aktualizaci (i když se aktualizoval jen Debian) se stránka automaticky obnoví.

## 1.6.6 (28.10.2026)
- **Obnovení po aktualizaci:** stránka se po aktualizaci **automaticky obnoví** a načte novou verzi (dřív se to kvůli chybě v porovnání verzí nestalo). Novou verzi web pozná i v jiném okně (kontrola každých 20 s).

## 1.6.5 (28.10.2026)
- **Verze:** je vidět vedle loga v horní liště a na přihlašovací stránce (štítek **HOME · v1.6.5**).

## 1.6.4 (28.10.2026)
- **Aktualizace:** přechodový balíček se už nepočítá mezi aktualizace systému Debian (dřív se s každou verzí Holbox NAS zbytečně nabízela i „aktualizace Debianu“) a s novými verzemi se už nevydává.

## 1.6.3 (28.10.2026)
- **Přehled:** karta **SYSTEM** je nadepsaná velkými písmeny.

## 1.6.2 (28.10.2026)
- **Přehled:** názvy karet jsou v obou jazycích sjednocené na **System, CPU, RAM, LAN**.

## 1.6.1 (28.10.2026)
- **Přehled:** řádek s disky (blikající LED) je přesunutý nahoru, hned pod nadpis.

## 1.6.0 (28.10.2026)
- **Nastavení → Síť (LAN):** aktuální stav (rozhraní, MAC, rychlost linky, režim, IP adresa, brána, DNS), změna názvu počítače, **DHCP nebo pevná IP adresa** (adresa/maska, brána), DNS 1–2.
- **Pojistka proti zamknutí:** po změně adresy je 90 s na potvrzení z nové adresy, jinak se NAS sám vrátí k původnímu nastavení (lišta s odpočtem, tlačítka Potvrdit / Vrátit). NAS také zkontroluje, zda adresu nepoužívá jiné zařízení.
- **Změna názvu:** po změně názvu se upraví i název ve Windows síti a HTTPS certifikát; certifikát se obnoví i po potvrzení nové IP adresy.

## 1.5.0 (28.10.2026)
- **Angličtina a čeština:** přepínač EN / CZ vedle přepínače světlého a tmavého režimu i na přihlašovací stránce. Nová instalace začíná anglicky, zvolený jazyk si pamatuje NAS (platí i v jiném prohlížeči). Přeložené je celé rozhraní včetně nápověd a hlášek serveru, s anglickým formátem data a čísel.
- **Blikající LED aktivity disků:** nová karta Disky v Přehledu a LED u šuplíků v Úložišti blikají při čtení a zápisu (měřeno každou sekundu pro každý disk, v bublině po najetí myší aktuální rychlost).

## 1.4.2 (28.10.2026)
- **Přehled – karta Disky:** přenos stejně jako u sítě – **čtení a zápis zvlášť**, velký aktuální údaj, vlastní graf a maximum za 5 minut.

## 1.4.1 (28.10.2026)
- **Přehled – karta Síť:** přehledněji – **Download a Upload zvlášť**, každý s velkým aktuálním údajem, vlastním grafem (s vlastním měřítkem) a maximem za posledních 5 minut.

## 1.4.0 (28.10.2026)
- **Holbox NAS (edice Home):** nový instalační balíček; stávající instalace na něj přejdou automaticky aktualizací. Data, pooly a nastavení zůstávají.

## 1.3.1 (28.10.2026)
- **Nová verze stránky:** po aktualizaci se v prohlížeči vždy načte nová verze stránky (už není potřeba Ctrl+F5).

## 1.3.0 (28.10.2026)
- **File Station – výběr více položek:** **výběr více složek a souborů** zaškrtnutím (v seznamu i v dlaždicích, „vybrat vše“) a **„Stáhnout vybrané – ZIP“** – vše v jednom ZIPu.
- **Celá složka:** tlačítko pro celou aktuální složku je přejmenované na „Celá složka (ZIP)“.

## 1.2.0 (28.10.2026)
- **File Station – stažení celé složky jako ZIP:** tlačítko nahoře pro aktuální složku a „ZIP“ u každé podsložky. ZIP se tvoří průběžně – nic se neukládá na disk NASu, funguje i pro velké složky (ZIP64) a fotky či videa se zbytečně nekomprimují.

## 1.1.0 (28.10.2026)
- **Nová File Station:** procházení souborů v poolech (jen pro čtení) – seznam i dlaždice s miniaturami fotek, řazení, hledání ve složce, drobečková navigace.
- **Náhledy:** obrázky, videa, hudba, PDF a text přímo ve webu, listování šipkami, stažení souboru.

## 1.0.3 (28.10.2026)
- **Stránka Aktualizace:** širší okna, adresa aktualizačního serveru se nezalamuje.

## 1.0.2 (28.10.2026)
- **Přehlednější průběh aktualizace:** výpis je bez řádků „Načítá se databáze … %“.

## 1.0.1 (28.10.2026)
- **Ověření aktualizace:** test aktualizace přes aktualizační server (bez funkčních změn).

## 1.0.0 (28.10.2026)
- **První verze Holbox NAS:** správa domácího NASu v prohlížeči, nainstalovaná jako balíček z aktualizačního serveru. Uměla:
  - **Přehled a Úložiště a disky:** rámečky podle poolů, simulace poruchy, výměna a uvolnění disku a průvodce vytvořením poolu s doporučeným typem RAIDu.
  - **Využití místa:** rozpad obsazeného místa a jeho vývoj v čase.
  - **Složky a Sdílené složky:** sdílení přes SMB i NFS, ve Windows s Předchozími verzemi.
  - **Snapshoty:** ruční i automatické, s obnovou souborů.
  - **Pooly:** Pool 1 a Pool 2 jdou přejmenovat.
  - **Aktualizace:** nové verze přímo ze stránky Aktualizace.
