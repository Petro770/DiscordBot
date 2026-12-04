# DiscordBot

Jos Instagram vaatii kirjautumisen tavallisen julkaisun (`/p/`) hakuun, botti voi lähettää sen julkisen esikatselukuvan. Esikatselu ei sisällä täysikokoista alkuperäistä kuvaa, karusellin muita kuvia tai videota. Jos esikatselua ei ole saatavilla, botti kertoo kirjautumisvaatimuksesta.

DiscordBot on Pythonilla tehty Discord-botti, joka käsittelee kuvia ja medialinkkejä yksityisviesteissä ja määritetyllä palvelinkanavalla. Botti lataa mediaa YouTubesta, Instagramista, X:stä, TikTokista, Twitchistä ja SoundCloudista, pakkaa tarvittaessa videoita ja lähettää tuloksen Discordiin. Botti lähettää SoundCloud-kappaleen MP4-videona, jossa kansikuva näkyy koko ajan ja kappaleen nimi sekä artisti ensimmäiset viisi sekuntia. Jos videota ei saada tehtyä tai se ylittää Discordin kokorajan, botti käyttää MP3-tiedostoa. Kuvia voi myös tulostaa Windowsissa emoji-reaktiolla.

### Temun jakolinkit ja kirjautuminen

Discordissa Temun tuote- ja jakolinkit toimivat maininnalla tai reaktiolla. Botti näyttää
julkisen tuotekuvan isona sekä tuotteen nimen ja kuvauksen, jos ne löytyvät saman tuotteen
julkiselta sivulta. **Avaa Temun jakokortti** näyttää alkuperäisen kortin täysikokoisena.
Kortista yksiselitteisesti luettu eurohinta ja tähtiarvio merkitään jakokortin tiedoiksi.
Tarkista tämänhetkinen hinta tuotesivulta. Jos saatavilla on pelkkä kortti, se toimii pääkuvana.
Jos kumpaakaan kuvaa ei saada, alkuperäinen viesti säilyy. `SISÄLTÖ POIS` näyttää pelkän kuvan.
Discord-esikatselun voi kytkeä pois asetuksella `ENABLE_TEMU=false`.

Kortin tekstintunnistus toimii paikallisesti. Botti käyttää PATHista löytyvää Tesseractia
englannin kielidatalla tai Windowsissa järjestelmän OCR-kieltä Windows PowerShellin kautta.
Jakokortin voi avata myös silloin, kun tekstintunnistus puuttuu tai luvut ovat epäselviä.

Jos haluat tarkistaa kirjautumista vaativan tuotteen omalla koneella, paina hallintapaneelissa
**Avaa Temu selaimessa**, liitä tuote- tai jakolinkki ja kirjaudu selaimessa itse.
Tyhjä linkkikenttä avaa Temun etusivun. Playwright avaa näkyvän Chromiumin.
Windowsissa asennettu Edge käy myös, jos Playwrightin Chromium puuttuu.
Puuttuvan Chromiumin voi asentaa botin virtuaaliympäristöön seuraavalla komennolla.

```powershell
.\.venv\Scripts\python.exe -m playwright install chromium
```

Selain käyttää seuraavalla avauksella samaa käyttäjäkohtaista profiilia
(Windowsissa `%LOCALAPPDATA%\DiscordBot\temu-browser`). Discord-esikatselu
käyttää omaa evästeetöntä HTTP-yhteyttä myös selaimen ollessa auki.

## Lähdekoodikooste paikalliselle AI:lle

Kokoa ensin työn aiheeseen sopivat tiedostot yhdeksi UTF-8-tekstitiedostoksi.

```powershell
python -m tools.export_ai_context ollama -o .ai-context/ollama.txt
python -m tools.export_ai_context gui -o .ai-context/gui.txt
python -m tools.export_ai_context media --include tests/test_soundcloud_beats.py -o .ai-context/media.txt
```

Profiili `all` kokoaa Python- ja PowerShell-lähdekoodin sekä projektin
keskeiset ohjeet. `--with-tests` lisää testit ja toistettava `--include`
lisää yksittäisiä Gitissä seurattuja tiedostoja. Koosteessa näkyy jokaisen
tiedoston polku. Paikalliset `.env`-tiedostot, keskustelulokit ja
käyttäjätiedot jätetään pois vakioprofiileista. Käytä uutta tulostiedoston
nimeä, kun teet uuden koosteen.

## Versiot ja muutokset

Käyttäjälle näkyvät muutokset löytyvät [changelog.json](changelog.json)-tiedostosta.
Botti käyttää samaa tiedostoa Discordin päivitysilmoituksissa. Haarojen ja
julkaisujen tarkistuslista on [AGENTS.md](AGENTS.md)-tiedostossa.

## Asennus ja käynnistys

Tarvitset Python 3.10:n tai uudemman sekä Discord-sovelluksen, jolle on luotu botti.

1. Luo projektikansiossa virtuaaliympäristö ja asenna riippuvuudet. Komennot ovat Windowsin PowerShellille.

   ```powershell
   .\install.ps1
   ```

2. Ota Discord Developer Portalissa botin **Message Content Intent** käyttöön. Jos käytät bottia palvelimella, kutsu se palvelimelle ja anna sille kohdekanavalla oikeudet nähdä kanava, lukea viestihistoriaa, lähettää viestejä ja liitteitä sekä lisätä reaktioita. `POISTA` tarvitsee palvelinkanavalla myös **Manage Messages** -oikeuden.

3. Kopioi [example.env](example.env) nimellä `.env` komennolla `Copy-Item example.env .env` (jos sinulla ei vielä ole `.env`-tiedostoa). Täytä botin token ja tarvittaessa kohdekanavan tunniste. Tokenin voi antaa myös ympäristömuuttujana. Pidä token ja paikallinen `.env` yksityisinä. Mallitiedosto sisältää kaikki projektin käyttämät ympäristöasetukset ja niiden oletusarvot. Botti tarkistaa kohdekanavan käynnistyessään ja käyttää sitä myös `JAA`-komennon kohteena.

   ```dotenv
   DISCORD_TOKEN=oma_botin_token
   TARGET_CHANNEL_ID=123456789012345678
   ```

4. Käynnistä PySide6:n Qt Widgets -hallintaikkuna tai komentorivibotti.

   ```powershell
   .\launch.ps1
   .\launch.ps1 -Mode Main
   ```

   `.\launch.ps1 -CheckOnly` tarkistaa molempien käynnistystapojen Python-riippuvuudet ja moduulien latautumisen ilman Discord-yhteyttä. Skriptit käyttävät projektin omaa `.venv`-ympäristöä tavallisilla käyttäjäoikeuksilla.

   Jos PowerShell estää skriptin suorituskäytännön vuoksi, voit käynnistää sen erillisessä PowerShell-prosessissa komennolla `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1`. Vaihda tiedoston nimeksi `.\launch.ps1` käynnistystä varten.

Qt Widgets käyttää PySide6:ta. Kun vaihdat aiemmasta PyQt5-versiosta
versioon 1.3.0, asenna ensin PySide6 nykyiseen virtuaaliympäristöön, jotta
hallintapaneelin päivitystarkistus hyväksyy haaran. Python 3.10–3.13:

```powershell
.\.venv\Scripts\python.exe -m pip install "PySide6>=6.8.3,<6.9"
```

Python 3.14: käytä samassa komennossa pakettimääritystä `PySide6>=6.10.1,<6.12`.

FFmpeg alustetaan vasta medialatauksessa. Jos Windows estää
`static_ffmpeg`-paketin kirjoituksen `Program Files` -hakemistoon, käynnistä
projekti sen omasta `.venv`-ympäristöstä yllä olevilla skripteillä tai lisää
samaan hakemistoon asennetut `ffmpeg.exe` ja `ffprobe.exe` bottikoneen
PATHiin. FFmpeg-virhe keskeyttää kyseisen latauksen ja antaa selkeän
virheilmoituksen.

Päivityksen jälkeen vanha hallintapaneeli suljetaan ja uusi avataan.
Ikkunan rastista sulkeminen piilottaa paneelin ilmoitusalueelle. Valitse
ilmoitusalueen valikosta **Poistu**, kun haluat lopettaa sovelluksen.

## Asetusten tarkastelu

Pääikkunan ylävalikon **Asetukset…** näyttää käytössä olevat asetukset ja
niiden lähteet. Hae asetuksen nimellä tai kopioi tiedot vianetsintää varten.
**Esimerkki / oletus** näyttää projektin `example.env`-arvon, kun sellainen
on määritetty. **Muokkaa .env…** avaa paikallisen tiedoston erilliseen
muokkaimeen. Jos tiedosto puuttuu, pohjana käytetään `example.env`-tiedostoa.
Tallenna muutokset ja käynnistä sovellus uudelleen. Asetustaulukossa
tokenista näkyy pelkkä tila, ja Ollama-osoitteista
näytetään protokolla, palvelin ja portti. Käynnistyksen jälkeen muuttuneet
`.env`-rivit, joihin käyttöympäristö ei aseta omaa arvoa, merkitään
uudelleenkäynnistystä vaativiksi.

## Päivittäminen hallintapaneelista

Ikkunan alareunan tilapalkissa näkyvät nykyinen Git-haara ja botin versio.
Valikkorivin **Sulje** pysäyttää botin ja sulkee hallintapaneelin. Ikkunan
X-painike siirtää paneelin ilmoitusalueelle.

Avaa hallintapaneeli ja paina **Tarkista versio…**. Paneeli hakee
`origin`-etävaraston haarat ja näyttää nykyisen haaran sekä commitin. Haarakorteissa
näkyvät viimeisimmän commitin otsikko, tekijä, päivämäärä ja tunniste.
Valitse yksi kortti ja paina **Päivitä ja käynnistä uudelleen**. Paneeli pysäyttää botin, päivittää
Git-työkopion ja avaa itsensä uudelleen samalla Python-ympäristöllä.
Botti käynnistyy uudelleen, jos se oli käynnissä ennen päivitystä.
Uusi prosessi lukee projektin `.env`-tiedoston uudelleen. Käynnistysympäristössä
annetut muuttujat ovat edelleen etusijalla. Jos päivityksen aloittaa
vanha GUI, uusi prosessi antaa tiedostossa oleville arvoille etusijan sillä
käynnistyskerralla. Jos poistit asetuksia tiedostosta ennen tällaista
siirtymää, sulje paneeli kokonaan ja avaa se uudelleen normaalisti.

Toiminto tarvitsee Gitin ja Gitillä kloonatun projektin. Päivitys odottaa,
että medialataus on päättynyt. Paikalliset muutokset ja etähaarasta
poikkeavat paikalliset commitit pitää käsitellä Gitillä ennen päivitystä.
Windowsissa päivitys vaatii käytössä olevan Python-ympäristön `pythonw.exe`-tiedoston.
Hallintapaneeli tarkistaa valitun haaran Python-riippuvuudet ennen työkopion
vaihtoa. Jos niitä puuttuu, asenna kohdehaaran `requirements.txt`-tiedoston
riippuvuudet nykyiseen virtuaaliympäristöön ja yritä uudelleen.

## Käyttö Discordissa

Lähetä botille tuettu medialinkki tai kuva yksityisviestinä tai määritetyllä palvelinkanavalla. Kirjoita `OHJE`, niin saat komentolistan Discordissa.

| Komento | Toiminto |
| --- | --- |
| `POISTA <linkki>` | Poistaa alkuperäisen viestin onnistuneen käsittelyn jälkeen, jos botilla on siihen oikeus. |
| `JAA <linkki>` | Lähettää yksityisviestissä käsitellyn tuloksen myös kohdekanavalle. |
| `SISÄLTÖ POIS` / `SISÄLTÖ PÄÄLLÄ` | Piilottaa tai näyttää tiedoston mukana lähetettävät metatiedot. |
| `UNOHDAMINUT` | Käynnistää yksityisviestissä käyttäjäasetusten ja botin lähettämien yksityisviestien poiston. |

## Ollama-vastaukset

Lisää `ENABLE_OLLAMA=true` tiedostoon `.env` ja käynnistä botti uudelleen.
Kokeile Discordissa esimerkiksi `@Botti Miksi taivas on sininen?`.
Botti vastaa suoraan viestiin yksityisviesteissä ja sallituilla palvelinkanavilla.
Oletuksena sallittu kanava on `TARGET_CHANNEL_ID`. Voit antaa useita
kanavatunnisteita pilkulla eroteltuina asetuksessa `OLLAMA_CHANNEL_IDS`.
Sallittu yläkanava sallii myös sen ketjut ja foorumipostaukset.
Tyhjä `OLLAMA_CHANNEL_IDS=` sallii vain yksityisviestit. Jos rivi puuttuu,
käytetään `TARGET_CHANNEL_ID`-asetusta. Käynnistä botti uudelleen muutosten jälkeen.
Käynnistysloki näyttää käytössä olevan kanavalistan ja sen lähteen. Maininnoista
loki kertoo, hyväksyttiinkö viesti, mitä palvelimia ja malleja kokeiltiin ja
saatiinko vastaus lähetettyä Discordiin.

`OLLAMA_HOSTS` sisältää palvelinten osoitteet kokeilujärjestyksessä.
Oletusosoitteet ovat `192.168.1.11`, `192.168.1.12` ja `192.168.1.13`
portissa `11434`. Botti hakee asennetut mallit kultakin palvelimelta,
kun `OLLAMA_MODELS` on tyhjä tai sisältää vain huutomerkillä merkittyjä
poissulkuja. Esimerkiksi `OLLAMA_MODELS=!qwen3:4b,!toinen-malli:latest`
ohittaa nämä mallit kaikilla palvelimilla. Käytä tarkkoja mallinimiä
tageineen sellaisina kuin Ollama ilmoittaa ne.

Ilman huutomerkkiä annetut nimet muodostavat kokeilulistan. Jos sama nimi
on sekä kokeilulistalla että poissuljettu, poissulku voittaa. Botti käyttää
ensimmäistä onnistunutta vastausta. Seuraava tekstivuoro samassa kanavassa,
ketjussa tai yksityisviestikeskustelussa yrittää ensin viimeksi toiminutta
palvelinta ja mallia. Epäonnistuessa botti kokeilee varamalleja jäljellä
olevan aikarajan puitteissa. Kuvamallit ohitetaan tekstipyynnöissä, kun
Ollama ilmoittaa mallille kuvatukea. Lokista näkee vastanneen parin.

Botti lähettää Ollamalle ohjeet, mainintaviestin tekstin ja
tunnistettujen henkilöiden näyttönimet ja roolit. Se tunnistaa kirjoittajan,
enintään 12 Discordin ilmoittamaa mainintaa ja samassa kanavassa vastatun
viestin kirjoittajan. Maininnat välitetään mallille viitteinä, jotka botti
muuntaa vastauksessa Discord-maininnoiksi ilman pingiä. Mukaan voi tulla lyhyitä katkelmia aiemmista Ollama-vuoroista
samassa keskustelussa. Kun muistissa on aiempi AI-vuoro, malli saa
erillisen tiedon keskustelun jatkumisesta. Botti siivoaa jatkovastauksen
alusta erillisen lyhyen tervehdyksen, jos sen jälkeen on vastaustekstiä.

Kokeile esimerkiksi `@Botti sano @Käyttäjä että aloitetaan kahdeksalta`
tai vastaa henkilön viestiin tekstillä `@Botti kerro hänelle että aloitetaan
kahdeksalta`.
Vapaat Ollama-palvelimet käsittelevät kysymyksiä rinnakkain, enintään yksi
kysymys palvelinta kohti. Saman Discord-ketjun, yksityisviestikeskustelun tai vastausketjun
vuorot käsitellään peräkkäin. Jatka tavallisella palvelinkanavalla
keskustelua vastaamalla ketjun viestiin ja mainitsemalla botti. Itsenäinen maininta jatkaa kanavan viimeisintä AI-keskustelua, jos
sen edellinen onnistunut vuoro oli samalta kirjoittajalta alle kymmenen minuuttia sitten.
Muut itsenäiset maininnat aloittavat uuden keskustelun. Erillinen Discord-vastaus
seuraa aina kohdeviestinsä ketjua. Botti voi pitää
käsittelypaikkojen lisäksi enintään 20 viestiä jonossa tai odottamassa omaa
vastausvuoroaan. Täyden jonon merkkinä botti reagoi uuteen viestiin 🚫.
Kokonaisaika alkaa viestin päästessä käsittelyyn. Botin koneen pitää päästä
Ollama-palvelimiin lähiverkosta. Yhteyden voi tarkistaa botin koneelta
esimerkiksi PowerShellissä komennolla
`Invoke-RestMethod http://192.168.1.11:11434/api/tags`.
Jos Ollama kuuntelee vain paikallisia yhteyksiä, määritä palvelimella
`OLLAMA_HOST` kuuntelemaan lähiverkon osoitetta.

Botti hakee oletuksena enintään 12 taustaviestiä Discord-ketjusta,
yksityisviestikeskustelusta tai tavallisen kanavan viestin vastausketjusta.
Itsenäinen kanavamaininta saa taustaa saman kanavan edeltävistä viesteistä.
Muistissa olevat AI-vuorot välitetään mallille käyttäjän ja avustajan
viesteinä. Muisti säilyttää näyttönimet ja poistaa samojen vuorojen
kaksoiskappaleet Discord-taustasta. Botin päivitysilmoitukset ja Ollaman
vakiovirheviestit suodatetaan taustasta. Taustatekstin enimmäismäärä on
1 200 merkkiä, ja nykyinen pyyntö annetaan mallille syötteen lopussa. Aseta `OLLAMA_RECENT_MESSAGES=0`,
jos haluat käyttää vain botin omia AI-vuoroja. Asetuksen vaihteluväli on 0–30.
Haku käyttää botin viestihistorian lukuoikeutta.

Qwen3:n tekstichat pyytää Ollamaa vastaamaan ilman erillistä
päättelyvaihetta. Jos vastaus alkaa pitkällä, lähes sellaisenaan
toistetulla aiemmalla botin vastauksella, botti hylkää sen ja käyttää
nykyistä mallien varajärjestystä.

Mallin lisäämät vastausotsikot, sellaisenaan toistunut pitkä vastauskappale
ja irrallinen tyylipohjan esimerkkirivi siivotaan ennen lähetystä ja muistamista.

### AI-keskustelujen seuranta

Hallintapaneelin **AI-keskustelut…**-ikkunassa näkyvät aktiiviset ja
viimeisimmät pyynnöt, malliyritykset, aikakatkaisut ja Discord-lähetys.
Valitse keskustelu ja pyyntö nähdäksesi aikajanan. **Kopioi vianetsintätiedot**
kopioi valitun pyynnön tapahtumat ilman viestitekstejä. Kopioon sisältyy
tieto keskustelun jatkumisesta ja tervehdyskorjauksesta sekä Ollaman
ilmoittamat mallin lataus-, syötteen käsittely- ja generointiajat, kun
palvelin palauttaa ne. Kopiossa voi näkyä tunnisteita ja palvelinosoitteita.
**Kopioi vianetsintätiedot ja viestitekstit…** lisää nykyisen mallisyötteen,
muistihistorian ja vastaustekstit. Painike on käytettävissä, kun valitulla
pyynnöllä on tekstijäljitys. Tarkista tekstit ja tunnisteet ennen jakamista.
Tekstijäljitys näyttää
mallin syötteen, raakavastaukset ja lähetetyn tekstin, kun
`OLLAMA_TRACE_ENABLED=true`. Näkymä kerää tapahtumia paneelin käynnistyksestä.

### Ollaman jäljitysloki

Aseta `OLLAMA_TRACE_ENABLED=true` tiedostoon `.env` ja käynnistä botti
uudelleen. Toista ongelma ja etsi `core/ollama_trace.jsonl`-tiedostosta
saman `message_id`-tunnisteen rivit. Niissä näkyvät tägäys, mallille annettu
tekstisyöte ja istuntomuisti, mallivalinta, raaka vastausteksti, jäsennetty
vastaus ja Discordiin lähetetty teksti. Kuvadataa ei tallenneta.
Jäljitys kattaa Ollama-vastaukset sallituissa kanavissa ja yksityisviesteissä.

Tiedosto kiertää noin 2 Mt:n välein ja säilyttää kaksi edellistä tiedostoa.
Vaihda asetus takaisin arvoon `false` ja käynnistä botti uudelleen, kun
testi on valmis. Vanhat tiedostot voi poistaa käsin. Tarkista ja peitä
yksityiset viestit, nimet ja tunnisteet ennen jäljitysrivien jakamista.

### Kuvien tulkinta

Liitä kuva samaan viestiin botin maininnan kanssa, esimerkiksi
`@Botti mitä tässä kuvassa näkyy?`. Pelkkä maininta ja kuvaliite pyytää
lyhyen kuvauksen. Botti käyttää ensimmäistä sopivaa JPEG-, PNG- tai
WebP-liitettä, jonka koko on enintään 8 Mt.

Ollama-palvelimella pitää olla asennettuna malli, joka ilmoittaa
`vision`-tuen `/api/show`-vastauksessa. Jos käytät `OLLAMA_MODELS`-kokeilulistaa,
pidä listassa vähintään yksi kuvamalli. Botti ohittaa tekstimallit
kuvapyynnöissä. Kuvavuoro ei vaihda keskustelun tekstimallia. Kuvadata lähetetään mallille vain tämän pyynnön yhteydessä.
Keskustelumuistiin voi jäädä katkelma botin tekstivastauksesta.

### Mallien prioriteetti

`OLLAMA_CHAT_PRIORITY` ja `OLLAMA_VISION_PRIORITY` ovat erilliset, pilkulla
erotetut listat tarkoista mallinimistä. Botti kokeilee käynnissä olevan
tekstikeskustelun palvelin–malliparia ensin. Uuden keskustelun ensimmäinen
valinta on saman kanavan viimeksi onnistunut tekstimalli samalla palvelimella. Sen jälkeen se kokeilee
prioriteettilistan ensimmäistä mallia sallituilla palvelimilla ennen
listan seuraavaa mallia. Jos lista on tyhjä tai yksikään sen malleista
ei vastaa, tavallinen mallihaku jatkuu jäljellä olevan aikarajan puitteissa.

`OLLAMA_MODELS`-kokeilulista, `!malli`-poissulut ja kuvatukirajaus pätevät
myös prioriteettilistoihin. Prioriteettilistan oma `!malli` sulkee mallin pois
kyseisen pyyntötyypin kaikista yrityksistä, myös automaattihausta. Asetusten muutokset tulevat voimaan botin
uudelleenkäynnistyksessä.

### Ollaman aikarajat

Aseta aikarajat `.env`-tiedostossa sekunteina ja käynnistä botti uudelleen.

| Asetus | Oletus | Vaikutus |
| --- | ---: | --- |
| `OLLAMA_CONNECT_TIMEOUT_SECONDS` | 3 | Yhteyden avaaminen chat-pyynnössä. |
| `OLLAMA_DISCOVERY_TIMEOUT_SECONDS` | 5 | Yhden palvelimen mallilistan haku yhteyden avauksineen. Käytössä automaattisessa mallihaussa. |
| `OLLAMA_MODEL_TIMEOUT_SECONDS` | 40 | Yksi chat-pyyntö yhteyden avauksesta valmiiseen vastaukseen. |
| `OLLAMA_TOTAL_TIMEOUT_SECONDS` | 120 | Koko Ollama-kierros, mallilistojen haut ja varayritykset mukaan lukien. |

Mallin aikarajan ylittyessä botti kokeilee seuraavaa vaihtoehtoa, jos
kokonaisaikaa on jäljellä. Jos haluat antaa kolmelle malliyritykselle
kullekin 120 sekuntia, aseta esimerkiksi
`OLLAMA_MODEL_TIMEOUT_SECONDS=120` ja `OLLAMA_TOTAL_TIMEOUT_SECONDS=400`.

### Botin persoona ja ohjeet

[instructions/discord-assistant.md](instructions/discord-assistant.md) sisältää puhetyylin ja ohjeet botin
Discord-toiminnoista. Kokeile esimerkiksi `@Botti mitä osaat?` tai
`@Botti miten laitan repostausvaroitukset yksityisviesteihin?`.
Botti saa lisäksi tiedon käytössä olevista medialatauspalveluista,
kuvatulostuksesta ja liiteindeksoinnista.

Ollama voi muotoilla keskusteluun sopivan lyhyen tyyliohjeen samalla,
kun se vastaa. Botti säilyttää kanavaa tai yksityisviestikeskustelua kohti
uusimman tyyliohjeen ja lyhyet katkelmat kahdeksasta viimeisestä onnistuneesta
AI-vuorosta. Botti lähettää katkelmat Ollamalle erillisinä käyttäjän ja
avustajan viesteinä, jotta malli voi jatkaa keskustelua. Muisti tyhjenee, kun botti
käynnistetään uudelleen.

Kirjoita Discordissa `/ai-tyyli`, niin botti näyttää kanavalla juuri tämän
keskustelun aktiiviset tyyliohjeet. Komento lukee ne suoraan botin muistista.

Jos haluat omat ohjeet, kopioi oletusohje UTF-8-tiedostoksi, muokkaa
sitä ja aseta `OLLAMA_INSTRUCTIONS_FILE=instructions/local.md` tiedostoon
`.env`. Suhteellinen polku alkaa projektikansiosta. Käynnistä botti uudelleen
ladataksesi muutokset. Git ohittaa tiedoston `instructions/local.md`.
Kirjoita Discordissa esimerkkien `@Botti`-maininnan tilalle oman bottisi maininta.

## Leikepöydän medialataukset

SoundCloud-kappaleet ladataan oletuksena MP4-videoiksi animoidulla aaltomuodolla. Videon muodostus käyttää samaa toteutusta kuin Discord-botti. Poista GUI:n **SoundCloud leikepöydälle MP4-videona** -valinta, kun haluat MP3-tiedoston. Valinta muistetaan seuraavalla käynnistyksellä.

Valitse GUI:ssa **Seuraa leikepöydän medialinkkejä** ja kopioi yksittäinen YouTube-, Instagram-, X-, TikTok-, Twitch- tai SoundCloud-medialinkki. Lataus toimii taustalla yksi linkki kerrallaan. Yli 150 MB:n videot yritetään pakata, ja valmis tiedosto saa olla enintään 150 MB.

Valmis tiedosto korvaa leikepöydän sisällön automaattisesti. Kun saat ilmoituksen, liitä tiedosto Discordiin painamalla **Ctrl+V**. Tiedostot tallentuvat paikalliseen `clipboard_downloads/`-kansioon.

## Valinnaiset asetukset

Ominaisuuksia voi säätää `.env`-tiedostossa. `ENABLE_SOUNDCLOUD=false` poistaa SoundCloud-lataukset käytöstä. `ENABLE_SOUNDCLOUD_VIDEO=false` käyttää SoundCloudissa aina MP3-tiedostoa. `ENABLE_IMAGE_PRINTING=false` poistaa tulostuksen käytöstä. Tulostus käyttää Windowsin tulostinajuria, ja tulostimen nimi määritetään `config.py`-tiedostossa. `ENABLE_VIDEO_COMPRESS=false` poistaa videopakkauksen käytöstä, ja `VIDEO_COMPRESS_TARGET_MB` määrittää pakkauksen tavoitekoon megatavuina.

Botin tunnus, käyttäjäasetukset, viestiseuranta ja lokit tallentuvat paikallisesti. `.gitignore` rajaa ne versionhallinnan ulkopuolelle.

## Indeksoitujen kuvien AI-kuvaukset

Hallintapaneelin **AI-keskustelut…**-ikkunassa **Kuvatulkinta** näyttää
taustatyön vaiheet, malliyritykset ja tallennuksen. **Liitteet**-välilehdeltä
voi avata valitun AI-pyynnön liitteet. Botin käsittelemästä kuvasta näytetään
myös pienoiskuva, kun kuvan lataus onnistuu.

Aseta `ENABLE_ATTACHMENT_IMAGE_INTERPRETATION=true` tiedostoon `.env` ja
käynnistä botti uudelleen. Botti käy läpi sekä entuudestaan indeksoituja että
uusia kuvia indeksointiin määritetyiltä kanavilta. Se hakee alkuperäisen kuvan
Discordista ja lähettää esikäsitellyn version sille `OLLAMA_HOSTS`-asetuksen
palvelimelle, jolla on kuvia tukeva paikallinen malli. Mallin valintaan vaikuttavat `OLLAMA_MODELS`
ja `OLLAMA_VISION_PRIORITY`. Discordin AI-keskusteluista vastaavan
`ENABLE_OLLAMA`-asetuksen voi määrittää erikseen.

Taustatyö käsittelee kerrallaan yhden staattisen JPEG-, PNG- tai WebP-kuvan.
Jos alkuperäinen liite on yli 8 Mt tai kuvan pisin sivu ylittää 1 536 pikseliä,
botti sovittaa kuvan enintään 1 536 × 1 536 pikseliin kuvasuhteen säilyttäen
ja pakkaa sen JPEG-muotoon ennen mallipyyntöä. Suomenkielinen kuvaus, mallin nimi ja
tulkinta-aika tallentuvat tiedoston `Channels/attachments.sqlite3` tauluun
`image_interpretations`. Tulkinta tallentuu kerran kutakin SHA-256-tiivistettä
kohti, joten täsmälleen samat kuvat jakavat kuvauksen. Kuvaukset jäävät
tietokantaan. Tilapäisen virheen jälkeen kuva voidaan tulkita uudella
kierroksella, jos lähdeviesti ja liite ovat edelleen saatavilla.

Kun Ollama-vastaukset ovat käytössä, voit kysyä indeksoidulla kanavalla
`@Botti minkälaisia kuvia @Henkilö on lähettänyt?`. Käytä Discord-mainintaa
henkilön valintaan. Botti hakee satunnaisen valmiin kuvauksen saman kanavan
liitteistä, vastaa omalla persoonallaan ja keskustelun sävyllä sekä linkittää
alkuperäiseen viestiin. Saman tiedoston kopiot osallistuvat arvontaan yhtenä kuvana.
Botti muistaa kanavan ja lähettäjän edellisen Discordiin lähetetyn kuvan myös
uudelleenkäynnistyksen jälkeen. Se kokeilee ensin muita sopivia kuvia. Yhden osuman voi
saada uudelleen. Jos viestissä on useita liitteitä, vastauksessa on myös linkki valittuun kuvaan.
Jos tekstimalli ei vastaa, botti näyttää tallennetun kuvauksen ja linkin.

Aseta `ENABLE_OLLAMA_INTENT_ROUTING=true` tiedostoon `.env` ja käynnistä botti
uudelleen, jos haluat tunnistaa myös vapaamuotoisia kuvahistoriapyyntöjä,
kuten `@Botti missä on @Henkilö meemit?`. Botti käyttää viestin henkilömainintaa
lähettäjän valintaan ja etsii tulkin hakusanoja kyseisen henkilön valmiista
kuvauksista ja tiedostonimistä tällä kanavalla. Jos saatavilla olevaa suoraa osumaa
ei löydy muista kuvista, Ollama arvioi enintään kahdeksan muun kuvauksen sopivuuden
kysymykseen. Tarvittaessa botti tarkistaa vielä edellisen kuvan.
Meemihaussa esimerkiksi vitsiä tai kuvatekstiä kuvaavat liitteet pääsevät ensin
arvioitaviksi. Näin jo tallennettu kuvaus voi löytyä ilman sanaa `meemi`.
Botti tarkistaa alkuperäisen viestin ja liitteen ennen kuvauksen käyttöä.
Jos aiheosumaa ei löydy, vastaus kertoo, kuinka monta kuvausta tarkistettiin.
AI-keskustelut-näkymä näyttää lähettäjän kuvattujen liitteiden, eri kuvien ja
hakusanaosumien määrät sekä sen, miten linkitetty kuva löytyi ja toistuiko edellinen kuva.

Muoto `@Botti onko @Henkilö postannut tänne meemejä?` ja vastaavat suorat muodot toimivat
ilman erillistä tulkintakutsua. Vapaamuotoiseen tulkintaan voi käyttää myös
kuvamallia tekstisyötteellä. Tulkin aikarajaa voi säätää asetuksella
`OLLAMA_INTENT_TIMEOUT_SECONDS` (oletus 30 sekuntia).
Jos tulkinta epäonnistuu, viesti jatkuu tavallisena Ollama-keskusteluna.

## Kanavan liitteiden indeksointi

Botti indeksoi uudet liitteet oletuksena `TARGET_CHANNEL_ID`-kanavalta.
Voit valita muita kanavia asettamalla `ATTACHMENT_INDEX_CHANNEL_IDS`-muuttujaan
kanavien tunnisteet pilkuilla erotettuina. Tyhjä arvo poistaa indeksoinnin käytöstä.
Kun käyttäjän uuden viestin liitteelle löytyy aiempi osuma samalta kanavalta,
botti varoittaa oletuksena vastaamalla kanavalla liitteen sisältävään viestiin.
Voit valita varoitustavan erikseen mahdollisille kuvakopioille ja täsmällisille
liitekopioille botin yksityisviestissä tai sen kohdekanavalla.

| Komento | Varoituksen tyyppi |
| --- | --- |
| `KUVAKOPIOVAROITUS KANAVA` / `DM` / `POIS` | Mahdollinen kuvakopio |
| `REPOSTAUSVAROITUS KANAVA` / `DM` / `POIS` | Täsmällinen liitekopio |

`KANAVA` on oletus, `DM` lähettää varoituksen yksityisviestinä ja `POIS` kytkee
varoituksen pois. Asetukset tallentuvat käyttäjäkohtaisesti. Jos yksityisviestin
lähetys epäonnistuu, julkista varoitusta ei lähetetä. Liitteet indeksoidaan
kaikilla asetuksilla. Jos varoitustavalle ei ole vielä tallennettua valintaa,
kanavavaroituksessa näkyvät valintapainikkeet. Vain varoituksen saanut käyttäjä
voi valita seuraavien varoitusten tavan. Painikkeet ovat käytössä 10 minuuttia,
ja valinta näkyy uudelleen seuraavassa varoituksessa, jos asetusta ei tallennettu.
Discordissa ohjeen saa komennolla `OHJE ASETUKSET`.

Varoitus näyttää
samankaltaisuuspisteet. Mahdolliselle kuvakopiolle näytetään myös pHash-etäisyys
ja värikartan keskimääräinen ero.
Täsmälliselle kopiolle viestissä näkyvät lähettäjän oma määrä, kanavan
kokonaismäärä ja linkki ensimmäiseen indeksoituun osumaan. Lisäksi varoitus
näyttää lähettäjän sijoituksen kaikilta indeksoiduilta kanavilta sekä sijoituksen
saman SHA-256-sisällön uudelleenlähettäjien joukossa. Sijoituksiin lasketaan
kanavakohtaiset uudelleenlähetykset, joiden lähettäjä on tiedossa.
Kuvakopiosta
huomautetaan, kun yhdistetty
samankaltaisuuspiste on oletuksena vähintään 90 %. Pisteessä pHashin paino on
70 % ja värikartan 30 %. Automaattisen varoituksen rajan voi vaihtaa
`.env`-asetuksella `REPOST_WARNING_THRESHOLD=92.5` (0–100). Käynnistä botti
uudelleen asetuksen muuttamisen jälkeen. Täsmälliset SHA-256-osumat eivät riipu
samankaltaisuusrajasta. `/duplikaatit`-haun kuvavertailun raja on 90 %.

Botti käy määritettyjen kanavien viestihistoriaa läpi taustalla heti
käynnistyttyään. Se käsittelee vanhimmat viestit ensin, enintään 1 000 viestiä
kanavaa kohti kierroksella. Eteneminen tallentuu kanavittain SQLiteen, joten
indeksointi jatkuu tallennetusta kohdasta myös uudelleenkäynnistyksen jälkeen.
Kun historia on ajan tasalla, botti tarkistaa sen minuutin välein ja löytää
myös käyttökatkon aikana lähetettyjä liitteitä. Taustatarkistus käsittelee
vähintään minuutin ikäisiä viestejä. Botti tarvitsee kanavan katselu- ja
viestihistorian lukuoikeuden. Botti laskee tiivisteen onnistuneen latauksen
tavuista ja kirjaa lokiin, jos Discordin ilmoittama koko poikkeaa ladatusta.

- `/indeksoi` pyytää taustatarkistusta tai kertoo, että nykyistä kanavaa
  käsitellään parhaillaan. Komento vaatii **Manage Messages** -oikeuden ja
  viestihistorian lukuoikeuden.
- `/duplikaatit tiedosto:<liite>` etsii nykyisen kanavan indeksistä ja näyttää
  käyttäjälle linkit enintään kymmeneen viestiin. Täsmälliset SHA-256-osumat
  näytetään ensin ja visuaaliset pHash- ja värikarttaosumat mahdollisina kopioina.
  Animoiduille kuville ja muille tiedostoille käytetään SHA-256:ta.

- `/repostaajat` listaa nykyisen kanavan viisi eniten tarkkoja liitekopioita
  lähettänyttä käyttäjää. Yksi viesti lasketaan kerran ja bottitilit ohitetaan.
  Kullekin käyttäjälle näytetään enintään kaksi ensimmäisen osuman linkkiä ja
  kyseiseen viestiin liittyvien uudelleenlähetysten määrä.
  Vanhojen indeksirivien tekijät haetaan tarvittaessa viesteistä Discordissa.
  Haku käyttää tallennettuja tiivisteitä, joten liitteitä ei ladata uudelleen.

Varmista, että botin Discord-asennuksella on `applications.commands`-oikeus.
Liitteet ladataan väliaikaisesti sormenjälkien laskemista varten.
`Channels/attachments.sqlite3` sisältää indeksin ja historiaskannauksen etenemisen.

## Botin ajastamattomien kanavaviestien siivous

Botin seurattujen viestien oletussäilytys on 30 päivää, kun
`MESSAGE_RETENTION_DAYS` puuttuu tai on tyhjä. Voit asettaa esimerkiksi
`MESSAGE_RETENTION_DAYS=365`, jos haluat säilyttää vuoden oletuksen.

Taustasiivous etsii botin omia viestejä, joilta puuttuu JSONissa poistoaika.
Oletuksena käytetään `TARGET_CHANNEL_ID`-kanavaa. Esikatselu kirjaa lokiin
ehdokkaiden määrän ja erääntyneiden viestien tunnisteet.

```dotenv
UNTRACKED_BOT_MESSAGE_CLEANUP_MODE=preview
UNTRACKED_BOT_MESSAGE_RETENTION_HOURS=24
# UNTRACKED_BOT_MESSAGE_CHANNEL_ID=123456789012345678
```

Vaihda tila arvoon `delete` ja käynnistä botti uudelleen, kun haluat ottaa
poiston käyttöön. `off` poistaa ajastamattomien viestien haun käytöstä.
Poistoaika lasketaan Discordin lähetysajasta. Jo yli vuorokauden ikäiset
ehdokkaat erääntyvät heti, ja aiemmin asetetut poistoajat säilyvät.
Botilla pitää olla kanavalla viestihistorian lukuoikeus.

## GUI:n SoundCloud-videoasetukset

Avaa hallintapaneelista **SoundCloud-videon asetukset…**. Ikkunasta voi säätää
FPS-tavoitetta (1–60), neliövideon resoluutiota (320–1920 px), äänen bittinopeutta
(48–320 kbit/s), CRF-laatua, enkoodausnopeutta, taajuuskaistojen määrää (1–30),
otsikon näyttöaikaa, viivan paksuutta (1–12 px), aaltomuodon taustan peittävyyttä, aaltojen korkeutta ja
aikaikkunaa sekä renderöinnin aikarajaa ja automaattista pakkausta.

**Tallenna** ottaa asetukset käyttöön seuraavassa leikepöytälatauksessa ja säilyttää
ne myös uudelleenkäynnistyksessä. **Peruuta** hylkää muutokset; **Palauta oletukset**
palauttaa alkuperäiset arvot lomakkeeseen, jonka jälkeen ne voi tallentaa.
Asetukset koskevat GUI:n leikepöytälatauksia. Äänen laatua rajoittaa myös lähde.
Jos video ylittää 150 MB:n rajan, automaattinen pakkaus voi laskea resoluutiota ja
bittinopeuksia. Ilman automaattista pakkausta kokorajan ylittävä lataus epäonnistuu.

Aaltomuodon piirto käyttää reunojen pehmennystä, näytteiden välistä interpolointia
ja FPS:n mukaan säätyvää suodatusta välkkymisen vähentämiseksi. Uusien asetusten
FPS-oletus on 30. Jos olet tallentanut aiemmin 15 FPS:n asetuksen, vaihda se
asetusikkunasta 30:een tai 60:een saadaksesi sulavamman liikkeen.

Jokaisen aaltokäyrän harjan alla on kaistan omasta väristä tummennettu varjo.
Se häipyy alaspäin läpinäkyväksi kaistan peruslinjalla, jolloin päällekkäiset
kaistat näyttävät vuorenrinteiltä. Hiljaisissa kohdissa viiva himmenee ja rinne
madaltuu. Hillitty väripaletti poimitaan kansikuvasta, bassoa sävytetään punertavaksi ja korkeita taajuuksia viileämmiksi.

Aaltomuotoalue kattaa koko videon leveyden. Viivat häipyvät läpinäkyviksi ulomman 10 %:n matkalla kummassakin reunassa. Taustapaneeli on oletuksena pois käytöstä; sen voi kytkeä päälle SoundCloud-videon asetuksista ja säätää peittävyyttä.

Viivan paksuus määritetään 640 px:n peruskoossa ja skaalautuu videon mukana.
Kaistamäärä tukee myös yli kahdeksaa bändiä: analyysi ei käytä kaiutinkanavien
asettelua. Suuri kaistamäärä kasvattaa analyysin muistinkäyttöä ja renderöintiaikaa.

Kaistojen pystysijoittelu huomioi aaltojen enimmäiskorkeuden ja viivan paksuuden,
jotta myös basson huiput mahtuvat piirtoalueelle 30 bändillä. Viivojen peittävyyttä
on nostettu noin 30 % ja voimakkuusvaste käyttää neliöjuurikäyrää, jolloin myös
hiljaisempi ääni erottuu selvemmin; voimakkaimmat kohdat ovat täysin peittäviä.

## Leikepöytälatausten äänimerkit

GUI toistaa omat lyhyet WAV-äänimerkit, kun leikepöydältä käynnistetty lataus
alkaa, valmistuu tai epäonnistuu. Ne toimivat myös ikkunan ollessa piilossa.
Virhemerkki kuuluu myös silloin, kun taustaprosessia ei voida käynnistää tai se
kaatuu. Valmismerkki kuuluu vasta, kun tiedosto on tarkistettu ja siirretty
leikepöydälle (tai tallennettu, jos seuranta on sillä välin poistettu käytöstä).

Äänet voi poistaa käytöstä hallintapaneelin **Leikepöytälatausten äänimerkit**
-valinnasta. Valinta säilyy käyttökertojen välillä. Äänet ovat projektin omia,
eivät käyttöjärjestelmän ilmoitusääniä. Ne löytyvät `static/sounds/`-kansiosta:
`started.wav`, `finished.wav` ja `error.wav`. Voit vaihtaa ne omiin saman nimisiin
PCM WAV -tiedostoihin ja käynnistää GUI:n uudelleen. Äänien toisto ei pysäytä GUI:ta.

## GUI:n latauksen tilannekuva

Hallintapaneeli näyttää leikepöytälatauksen nykyisen työvaiheen, kokonaisajan,
vaiheen keston ja ajan viimeisestä tilapäivityksestä. Päättyneiden vaiheiden
kestot säilyvät näkyvissä seuraavan latauksen alkuun asti. SoundCloudin lataus
raportoi nopeuden, prosentit ja aika-arvion silloin, kun ne ovat saatavilla.
Videon muodostuksessa näkyvät valmistuneet ruudut, ruutujen käsittelynopeus ja
vaiheen etenemisprosentti. Prosentti koskee nykyistä vaihetta, ei koko latausta.
Vaiheet ilman mitattavaa prosenttia näyttävät liikkuvan odotuspalkin. Muiden
palvelujen verkkolataus näyttää vaihe- ja aikatiedot ilman tarkkaa prosenttia.

Tilapäivitykset kulkevat taustaprosessista GUI:hin vain `--progress`-valitsimella;
botin tavallinen toiminta ei tulosta niitä. Viimeisin päivitys -aika auttaa
havaitsemaan pitkän odotuksen, mutta ei yksin tarkoita prosessin jumittumista.

Aaltomuotojen piirto käyttää nyt renderöinnin sisäistä kuvapalavälimuistia:
kukin aikajakso piirretään kerran ja seuraavat ruudut kootaan vierittämällä
valmiita viivoja. Kunkin bändin muistissa säilytetään korkeintaan kolme
1024 pikselin kuvapalaa sekä nykyinen vieritysnäkymä; koko kappaletta tai
kaikkia videoruutuja ei varastoida kuviksi. Osapikselivieritys, reunahäivytys,
voimakkuuteen perustuva peittävyys ja kansikuvan värit säilyvät.

Renderöinnin **jumittumisraja** (oletuksena 300 s) mittaa aikaa viimeisestä
FFmpegille syötetystä ruudusta. Edistyvä renderöinti saa kestää tätä pidempään.
Sama raja suojaa myös viimeistelyä ruutujen syöttämisen jälkeen. Kokorajan
lisäpakkauksen kummallakin kierroksella on edelleen asetuksen mukainen aikaraja.

### Ollama-keskustelun jatkaminen

Onnistunut kuvahaku tallentaa kuvakuvauksen, lähdeviitteen ja vastauksen lyhytkestoiseen istuntomuistiin. Botin vastaukseen vastaaminen palauttaa istunnon. Aiempi palvelin ja malli ovat ensisijaisia, sitten sama malli muilla palvelimilla. Multimodaalinen malli voi jatkaa tekstillä. AI-monitori näyttää istuntotunnisteen ja reititystapahtumat. Muisti ei säily prosessin uudelleenkäynnistyksessä.

Malliprofiilit: enintään 2B käyttää kevennettyä keskustelusyötettä ja kahta muistivuoroa, enintään 4B neljää muistivuoroa. Tuntemattomat mallikoot ja JSON-tehtävät säilyttävät täydet ohjeet. Asetukset: `OLLAMA_ADAPTIVE_PROMPT`, `OLLAMA_ALLOW_VISION_TEXT`, `OLLAMA_REJECT_PROMPT_ECHO`, `OLLAMA_KEEP_ALIVE`. Viitatun viestin kuva voidaan lähettää kuvamallille. Todellinen syötekoko näkyy model_attempt-lokissa.

`OLLAMA_USE_IMAGE_DESCRIPTIONS=true` käyttää saman kanavan täsmällisen kuvaliitteen indeksoitua AI-kuvausta keskustelussa. Puuttuva kuvaus ohjaa kuvamallille. Kuvaus on arvio, ei varmennettu tieto.

`OLLAMA_IMAGE_RECHECK=true` tarkistaa alkuperäisen kuvan tarkkuutta vaativissa kysymyksissä tai tekstimallin ilmoittaessa epävarmuudesta. Molemmat mallikutsut jakavat kokonaisaikarajan. Tarkistus ei muuta alkuperäistä kuvausta.

Kuvahaku tukee myös henkilömaininnattomia kanavahakuja, esimerkiksi `etsi muumi kuva`, kun intent-reititys ja kanavan indeksointi ovat käytössä. Keskikokoisen mallin taustaviestit rajataan viiteen.
