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
- [ ] Aja koko testisarja ennen yhdistämistä.

## Pienten mallien optimointi
- [x] Mallin nimessä ilmoitetun koon perusteella valittava profiili.
- [x] Kysymyksen toiston hylkäys, kuvamallien tekstikäyttö ja keep_alive.
- [x] Suoraan viitatun viestin kuvaliite.
- [ ] Indeksikuvauksen hyödyntäminen ja tallennus jatkokysymyksiin.
- [ ] Profiilien mittaus ja koko testisarjan ajo.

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
