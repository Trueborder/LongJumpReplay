# Rozhodčí a karta Projekce

- Karta **Projekce** je v postranním panelu hned za kartou **Výkon**. Při otevření zobrazí poslední pokus. Nový ruční nebo automatický záznam ji aktualizuje. Po dodání rozhodného snímku z asistence se použije tento snímek. Nový požadavek má přednost před dokončujícím se starším výpočtem.
- Náhled čte původní snímky z uloženého pokusu, používá potvrzenou geometrii nebo vyhledá prkno lokálně pro náhled. Výpočet běží mimo vlákno Tk a maximálně jeden současně. Při zavřené kartě se projekce nepočítá. Pro jednoznačné automatické doporučení Platný se v režimu Živě načítá pouze malý původní náhled.
- Verdikty z karty i z celoobrazovkového porovnání se ukládají k pokusu, indexu a času právě zobrazeného snímku. Auto Detect nadále jen doporučuje. Potvrzení platného pokusu z Live lze provést jedním klikem. Pokud je nastaveno zadání délky nebo větru, následuje stávající formulář.
- Při kontrole shora je přímo dostupný verdikt, editor kalibrace je pod tlačítkem **Upravit** a **Esc** se vrací k replayi. Ovladače v hlavním okně mají dva řádky a hlavička odlišuje posuzovaný a příští pokus.
- Filtr **Ke kontrole** zobrazuje počet odložených pokusů. Odložený záznam je chráněný proti automatickému vypršení i promazání cache při dosažení limitu. Při opětovném otevření se používá uložený snímek kontroly. Po změně verdiktu běží nová běžná retenční lhůta.
- Průvodce soutěží nabízí stávající volbu automatického návratu po verdiktu. U odpovídající uložené kalibrace lze potvrdit dříve uložené body jedním tlačítkem. Nové a rozpracované body stále procházejí náhledem.

## Ověření

V českém Tk okně se na dvou výřezech z kamery karta při aktivním Auto Detect postupně přepnula z přešlapu na platný pokus. Oba verdikty se uložily s totožným snímkem a časem, jaké byly zobrazené na kartě. Přešlap byl zapsaný z karty a platný pokus jedním klikem v Live. Samostatné okno se neotevřelo.

Druhý průchod uložil přešlap tlačítkem přímo v celoobrazovkovém porovnání, zavřel jej a automaticky vrátil zobrazení do Live. Prošlo 324 testů včetně dvou ručně zachycených pokusů, filtru odložených pokusů a návratu ke stejnému snímku. Prošel také syntetický start okna s kartou Projekce a Freeze a samočinný test záznamu, exportu a ukončení. Instalátor a fyzická kamera nebyly součástí ověření.
