# Työlista

## Satunnaisen kuvan toistuminen

Haara `feature/attachment-image-interpretation`.

- [x] Toista ongelma aineistolla, jossa sama kuva esiintyy useassa viestissä.
- [x] Arvo kuvasisällön perusteella ja kokeile toista sopivaa kuvaa ennen edellisen näyttämistä uudelleen.
- [x] Varmista peräkkäisillä ja samanaikaisilla kyselyillä, että kopiot, poistunut lähdeviesti, yhden kuvan tulos ja epäonnistunut vastaus käsitellään oikein. Tarkistettu SQLite-testikannalla Discord- ja Ollama-vastaukset simuloiden.

Versio 1.5.0 · 30.11.2026. Julkaisun kaikki 77 automaattitestiä läpäisivät.
Kuvahaun osuvuutta arvioidaan palvelimen omalla aineistolla, kun indeksi on kasvanut.

## Ollama-keskustelujen jatkuvuus

Haara `fix/ollama-conversation-continuity`.

- [x] Kuvahaun onnistuneen vastauksen tallennus yhteiseen istuntoon.
- [x] Kuvakuvaus ja lähdeviite muistissa.
- [x] Aiemman mallin ja palvelimen suosiminen sekä varapalvelin.
- [x] Multimodaalisen mallin tekstijatko ja lokitus.
- [x] Istuntotunniste AI-monitorissa.
- [ ] Varmista historiaduplikaatit, jonotus, varapalvelimet ja kuvahaun jatko automaattitesteillä.
- [x] Aja koko testisarja ennen yhdistämistä.

## Pienten mallien optimointi
- [x] Mallin nimessä ilmoitetun koon perusteella valittava profiili.
- [x] Kysymyksen toiston hylkäys, kuvamallien tekstikäyttö ja keep_alive.
- [x] Suoraan viitatun viestin kuvaliite.
- [ ] Indeksikuvauksen hyödyntäminen ja tallennus jatkokysymyksiin.
- [ ] Profiilien mittaus oikeilla Ollama-malleilla.

## Kuvakontekstin palautus
- [x] Täsmällinen SQLite-kuvaushaku ja käyttöoikeustarkistus.
- [x] Kuvaus tekstimallille ja keskustelumuistiin.
- [x] Kuvamallin automaattinen uudelleentarkistus tarkkuutta vaativissa kysymyksissä.
- [ ] Uuden kuvauksen tallennus ja käyttäjäkorjaukset.
- [ ] Testien ajo.

- [x] Kuvan uudelleentarkistus kysymyksen tai mallin epävarmuuden perusteella (ensimmäinen toteutus).
- [ ] Integraatiotestit ja käytännön tarkkuuden mittaus.

## Kuvahaku keskustelun keskellä
- [x] Kanavakohtainen kuvahaku ilman henkilömainintaa.
- [x] Lyhyempien identtisten vastausten hylkäys.
- [x] Keskikokoisten mallien taustaviestien rajaus.
- [ ] Yhdyssanat ja taivutusmuodot, integraatiotestit.

## SoundCloudin aaltokäyrien varjostus

Haara `feature/soundcloud-wave-shading`.

- [x] Piirrä jokaisen taajuuskaistan harjan alle varjo, joka häipyy alaspäin läpinäkyväksi.
- [x] Tarkista esikatseluruutu ja testiraidasta pakatun MP4-videon ruutu.
- [x] Testaa, että varjon peittävyys laskee harjalta peruslinjalle. Kaikki 77 testiä läpäisivät.

## Instagram-kuvajulkaisun esikatselu

Haara `fix/instagram-post-preview`.

- [x] Toista kirjautumisvirhe `/p/`-linkillä ja varmista, ettei kyselymerkkijono vaikuta tunnistukseen.
- [x] Kerro kirjautumisvaatimuksesta oikein ja käytä julkista esikatselua varalla vain `/p/`-linkeille.
- [x] Varmista julkinen esikatselu, turvalliset CDN-rajat sekä virhepolut testeillä.


## Temun tuotekuvan esikatselu

Haara `feature/temu-product-previews`.

- [x] Varmista Temun jakolinkin julkinen uudelleenohjaus ja tuotekuvan todellinen koko.
- [x] Tunnista tuote- ja jakolinkit ja näytä kuva Discordissa isona esikatseluna.
- [x] Varmista reaktio- ja mainintapolut, turvalliset uudelleenohjaukset ja kuvan puuttuminen.
- [x] Säilytä jakokortti ja lue siitä yksiselitteinen hinta ja arvio. Tarkista julkisen tuotesivun nimi ja kuvaus, jos ne ovat saatavilla.
- [x] Avaa hallintapaneelista näkyvä selain erillisellä paikallisella Temu-profiililla käsin kirjautumista ja tuotelinkin tarkistamista varten.
- [x] Testaa kortin lukujen tulkinta, puuttuvien tietojen käsittely, paikallinen selainpainike ja evästeetön Discord-esikatselu kontrolloiduilla vastauksilla.
- [ ] Tarkista esimerkkituotteen nimi ja kuvaus omalla Temu-tilillä sekä istunnon säilyminen sulkemalla ja avaamalla selain uudelleen.
