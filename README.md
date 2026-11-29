# Házená.TV pro Enigma2

Neoficiální plugin pro sledování přenosů z [hazena.tv](https://www.hazena.tv/) na přijímačích s Enigma2.

## Funkce

- Samostatné nabídky **Živě**, **Archiv** a **Plánované**.
- Přihlášení vlastním účtem a uložení údajů v přijímači.
- Načítání všech stránek katalogu, výběr zápasu a přehrávání HLS.
- Tmavé prostředí, barevné značky tlačítek a informace o soutěži.
- EXIT i STOP v přehrávači vrátí seznam zápasů.
- INFO otevře dobrovolný příspěvek na vývoj s QR Platbou 50 Kč.

## Kompatibilita

Otestováno na přijímači hlásícím **Octagon SFX6008 IP**, **OpenATV 7.6.0**, **Python 3.13**. Kód vyžaduje Python 3.7 nebo novější. OpenATV 6.4 s Pythonem 2 není podporováno. Ostatní přijímače ani image nejsou ověřené.

Plugin používá komponenty Enigma2 dostupné v image. Na přijímači nevyžaduje instalaci dalších balíčků Pythonu. Grafika QR Platby je přiložená jako PNG.

## Instalace

1. Stáhněte instalační ZIP z Releases, případně jej sestavte níže uvedeným příkazem.
2. ZIP rozbalte na počítači.
3. Složku `HazenaTV` nahrajte přes SFTP/FTP do `/usr/lib/enigma2/python/Plugins/Extensions/`.
4. Ověřte, že existují soubory `HazenaTV/plugin.py`, `HazenaTV/__init__.py` a `HazenaTV/coffee-qr.png`.
5. V době, kdy nenahráváte, restartujte GUI / Enigma2.
6. V nabídce Rozšíření otevřete **Házená.TV** a při prvním spuštění zadejte svůj účet.

Při aktualizaci přepište složku pluginu a restartujte GUI. Uložený účet zůstává v nastavení přijímače.

## Ovládání

| Tlačítko | Akce |
| --- | --- |
| Zelená | Živé přenosy; výchozí nabídka |
| Žlutá | Archiv |
| Modrá | Plánované přenosy |
| Červená | Nastavení účtu |
| Nahoru / dolů | Výběr zápasu |
| Vlevo / vpravo | Posun o stránku |
| OK | Přehrát vybraný zápas |
| MENU | Znovu načíst aktuální nabídku |
| INFO v seznamu | Dobrovolný příspěvek na vývoj |
| EXIT / STOP v přehrávači | Ukončit přenos a vrátit seznam |
| EXIT v seznamu | Zavřít plugin |
| OK / EXIT na obrazovce příspěvku | Zpět |

Seznam se obnovuje při otevření a přepnutí kategorie nebo tlačítkem MENU; neaktualizuje se automaticky na pozadí.

## Účet a soukromí

Účet musí mít oprávnění sledovat vybraný přenos. Přihlašovací údaje se ukládají pomocí nastavení Enigma2 do `/etc/enigma2/settings`, bez šifrování. Mohou být součástí zálohy přijímače. Nepřikládejte tento soubor ani hesla, tokeny či celé adresy streamů do Issues.

Tento repozitář neobsahuje přihlašovací údaje ani přístup k přijímači. SSH není funkcí pluginu.

## Podpora vývoje

INFO v seznamu zobrazí dobrovolný příspěvek **50 Kč** na účet **670100-2205899258/6210**, zpráva **Příspěvek na plugin Házená.TV**. Platbu uživatel potvrzuje ve vlastní bankovní aplikaci. Podpora neodemyká další funkce pluginu.

QR používá [standard QR Platba / SPAYD](https://qr-platba.cz/pro-vyvojare/specifikace-formatu/). Byly ověřeny kontrolní součty účtu a IBAN i nezávislé dekódování obrázku a snímku obrazovky přijímače.

## Sestavení a kontroly

Na počítači s Pythonem 3.9 nebo novějším:

```sh
python scripts/build.py
```

Příkaz zkontroluje syntaxi Pythonu a XML obrazovek a vytvoří `dist/HazenaTV-Octagon-v0.8.0.zip`. Stačí standardní knihovna Pythonu. Tyto kontroly nespouštějí Enigma2 ani nenahrazují test přehrávání na přijímači.

Stejné kontroly běží v GitHub Actions. U tagů `v*` se vytvoří **draft Release** s instalačním ZIPem; publikaci dokončí správce repozitáře na GitHubu.

## Ověření a omezení

Na přijímači byly postupně ověřeny přihlášení, katalog, archiv, živý obraz Zlín–Dunajská Streda, aktivní AAC stopa, posun v záznamu, ovládání EXIT/STOP, barevné kategorie a obrazovka QR. U archivu uživatel potvrdil obraz i zvuk na televizi.

Plugin používá interní API služby Live Arena Sports. Změna API může vyžadovat aktualizaci. Podporuje HLS/MP4 dostupné přes standardní přehrávač Enigma2; DASH a DRM nejsou podporovány. Dvoufázové přihlášení není implementováno. Video URL se získává před přehráváním a za běhu se automaticky neobnovuje. Položka v katalogu nezaručuje existenci videa či přístup účtu. Ověření HTTPS certifikátů zůstává zapnuté; přijímač musí mít správný čas a CA certifikáty.

Při hlášení chyby uveďte model, verzi image, verzi pluginu, kroky a text chyby po odstranění citlivých údajů.

## Licence

Licence zatím nebyla zvolena. Před veřejným šířením rozhodne vlastník projektu o licenčních podmínkách. Nejde o oficiální plugin ani projekt provozovatele hazena.tv.

## Soukromý projekt a veřejné vydání

Tento projekt ponechte v soukromém repozitáři. Pro veřejný instalátor bez `.py` spusťte pod **CPythonem 3.13**:

```sh
python scripts/build_bytecode.py
```

Výsledek obsahuje pouze `.pyc` a obrázek QR. Zkompilovaný Python lze analyzovat a rekonstruovat; není to ochrana před zpětnou analýzou. Přiložený workflow sestavuje zdrojový ZIP v tomto soukromém repozitáři. Pro veřejné vydání použijte výhradně bytecode ZIP a veřejný projekt.
